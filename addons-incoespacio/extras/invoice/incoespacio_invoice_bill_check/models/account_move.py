import json
import re
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, format_date

from odoo.addons.incoespacio_invoice_ocr_product.models.account_move import (
    _TOTAL_GAP,
    _expected,
    _score,
    _words,
)

_IN = ("in_invoice", "in_refund")
# Se compara con lo facturado en los últimos 18 meses.
_DAYS_BACK = 548
_HISTORY = 500
_MIN_SCORE = 0.9
_MAX_LINES_LISTED = 5
_RECURRENT = 2
_CHECK_FIELDS = {"partner_id", "ref", "invoice_date", "project_id", "invoice_line_ids"}


def _norm_ref(ref):
    """«F-0012/26» y «F12/26» son el mismo número de factura."""
    raw = re.sub(r"[^A-Z0-9]", "", (ref or "").upper())
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", raw)


def _label(move):
    return move.ref or (move.name if move.name != "/" else _("borrador %s") % move.id)


class AccountMove(models.Model):
    _inherit = "account.move"

    bill_check_reasons = fields.Text(
        string="Motivos para revisar", copy=False, readonly=True
    )
    bill_check_summary = fields.Char(
        string="Motivo", compute="_compute_bill_check_summary"
    )
    bill_receptor_note = fields.Char(copy=False, readonly=True)
    bill_duplicate_of_id = fields.Many2one(
        "account.move", string="Parece repetida de", copy=False, readonly=True
    )
    bill_duplicate_ok = fields.Boolean(
        string="No es duplicada", copy=False, readonly=True, tracking=True
    )
    bill_duplicate_note = fields.Text(
        string="Por qué no es duplicada", copy=False, readonly=True
    )
    bill_duplicate_blocked = fields.Boolean(
        string="Bloqueada por duplicada",
        compute="_compute_bill_duplicate_blocked",
        store=True,
    )
    bill_repeat_count = fields.Integer(
        string="Líneas ya facturadas",
        compute="_compute_bill_repeat_count",
        store=True,
    )

    @api.depends("bill_duplicate_of_id", "bill_duplicate_ok")
    def _compute_bill_duplicate_blocked(self):
        for move in self:
            move.bill_duplicate_blocked = bool(
                move.bill_duplicate_of_id and not move.bill_duplicate_ok
            )

    @api.depends(
        "invoice_line_ids.bill_repeat_line_id",
        "invoice_line_ids.bill_repeat_recurrent",
    )
    def _compute_bill_repeat_count(self):
        for move in self:
            move.bill_repeat_count = len(move._bill_repeated_lines())

    def _bill_repeated_lines(self):
        return self.invoice_line_ids.filtered(
            lambda l: l.bill_repeat_line_id and not l.bill_repeat_recurrent
        )

    @api.depends("bill_check_reasons")
    def _compute_bill_check_summary(self):
        """El primer motivo, para la lista: por qué hay que mirarla."""
        for move in self:
            reasons = (move.bill_check_reasons or "").splitlines()
            extra = _(" (+%s)") % (len(reasons) - 1) if len(reasons) > 1 else ""
            move.bill_check_summary = reasons[0] + extra if reasons else False

    # -- Cuándo se comprueba -------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        if not self.env.context.get("bill_check_skip"):
            moves._bill_check_run()
        return moves

    def write(self, vals):
        skip = self.env.context.get("bill_check_skip")
        if not skip and vals.keys() & {"partner_id", "ref"}:
            # Otro proveedor u otro número: lo confirmado ya no vale.
            vals = dict(vals, bill_duplicate_ok=False, bill_duplicate_note=False)
        res = super().write(vals)
        if not skip and vals.keys() & _CHECK_FIELDS:
            self._bill_check_run()
        return res

    def _apply_ai_extracted_data(self, data, force=False):
        result = super()._apply_ai_extracted_data(data, force=force)
        if result is not False and self.move_type in _IN:
            note = self._bill_receptor_note((data or {}).get("receptor") or {})
            self.with_context(bill_check_skip=True).bill_receptor_note = note
            self._bill_check_run()
        return result

    def action_post(self):
        bills = self.filtered(lambda m: m.move_type in _IN)
        other = bills.filtered("ocr_company_mismatch")
        if other:
            raise UserError(
                _(
                    "No se puede publicar: la factura es de otra empresa.\n%s\n\n"
                    "Bórrala, o pulsa «Forzar procesado de todos modos» si de "
                    "verdad es de esta empresa."
                )
                % "\n".join(
                    "%s: %s" % (_label(m), m.ocr_mismatch_details or "") for m in other
                )
            )
        bills._bill_check_run()
        blocked = bills.filtered("bill_duplicate_blocked")
        if blocked:
            raise UserError(
                _(
                    "No se puede publicar: parece una factura repetida.\n%s\n\n"
                    "Si no lo es, pulsa «No es duplicada» y explica por qué."
                )
                % "\n".join(
                    _("%s parece repetida de %s")
                    % (_label(m), m._bill_duplicate_label())
                    for m in blocked
                )
            )
        return super().action_post()

    # -- Comprobaciones ------------------------------------------------------

    def _bill_check_run(self):
        for move in self.filtered(lambda m: m.move_type in _IN and m.state == "draft"):
            quiet = move.with_context(bill_check_skip=True)
            quiet.bill_duplicate_of_id = move._bill_find_duplicate()
            move._bill_mark_repeated_lines()
            quiet.bill_check_reasons = "\n".join(move._bill_check_reasons()) or False
        return True

    def _bill_pdf_reasons(self):
        """Lo que leyó el OCR del PDF frente a lo que tiene la factura ahora:
        una retención (IRPF, garantía) sin meter no puede aprobarse sola."""
        if not self.ocr_raw_extracted_json:
            return []
        factura = json.loads(self.ocr_raw_extracted_json).get("factura") or {}
        total = _expected(factura.get("total"))
        reasons = []
        if total is not None and abs(self.amount_total - total) > _TOTAL_GAP:
            reasons.append(
                _(
                    "El PDF dice total %.2f y la factura tiene %.2f: revisa impuestos y retenciones."
                )
                % (total, self.amount_total)
            )
        if not self.invoice_date:
            reasons.append(_("Falta la fecha de la factura."))
        return reasons

    def _bill_check_reasons(self):
        """Un motivo por línea. Otros módulos añaden los suyos con super()."""
        self.ensure_one()
        reasons = []
        if self.bill_duplicate_of_id:
            if self.bill_duplicate_ok:
                reasons.append(
                    _("Facturación confirmó que no es repetida de %s: %s")
                    % (_label(self.bill_duplicate_of_id), self.bill_duplicate_note)
                )
            else:
                reasons.append(
                    _("Parece repetida de %s (mismo proveedor y número o mismo PDF).")
                    % self._bill_duplicate_label()
                )
        repeated = self._bill_repeated_lines()
        for line in repeated[:_MAX_LINES_LISTED]:
            reasons.append(
                _("Línea «%s» ya facturada en %s.")
                % (
                    (line.name or "")[:60],
                    self._bill_other_label(line.bill_repeat_move_id),
                )
            )
        if len(repeated) > _MAX_LINES_LISTED:
            reasons.append(
                _("… y %s líneas más ya facturadas.")
                % (len(repeated) - _MAX_LINES_LISTED)
            )
        if self.ocr_iban_status == "mismatch":
            reasons.append(
                _(
                    "La cuenta bancaria de la factura (%s) no es la que tiene el proveedor."
                )
                % (self.ocr_extracted_iban or "")
            )
        if self.bill_receptor_note:
            reasons.append(self.bill_receptor_note)
        reasons += self._bill_pdf_reasons()
        if self._bill_first_in_obra():
            reasons.append(
                _("Primera factura de este proveedor en la obra %s.")
                % self.project_id.display_name
            )
        return reasons

    def _bill_supplier_ids(self):
        """El proveedor y las fichas repetidas con su mismo CIF."""
        self.ensure_one()
        partner = self.commercial_partner_id
        vat = self._clean_vat(partner.vat)
        partners = partner
        if vat:
            partners |= (
                self.env["res.partner"]
                .search([("vat", "ilike", vat[-7:])])
                .filtered(lambda p: self._clean_vat(p.vat) == vat)
            )
        return partners.commercial_partner_id.ids

    def _bill_older_domain(self, prefix=""):
        """Facturas del mismo proveedor que entraron antes que esta: la que
        llega después es la repetida, no las dos."""
        domain = [(prefix + "commercial_partner_id", "in", self._bill_supplier_ids())]
        if self._origin.id:
            domain.append((prefix + "id", "<", self._origin.id))
        return domain

    def _bill_find_duplicate(self):
        self.ensure_one()
        number = _norm_ref(self.ref)
        if number and self.commercial_partner_id:
            older = self.search(
                self._bill_older_domain()
                + [
                    ("move_type", "=", self.move_type),
                    ("state", "!=", "cancel"),
                    ("ref", "!=", False),
                ]
            )
            same = older.filtered(lambda m: _norm_ref(m.ref) == number)[:1]
            if same:
                return same
        # Mismo PDF: la repetida es la que llegó después, no la primera.
        dup = self.duplicate_move_id
        if self.is_duplicate_detected and dup.state != "cancel":
            if not self._origin.id or dup.id < self._origin.id:
                return dup
        if self._origin.id:
            return self.search(
                self._bill_older_domain()
                + [
                    ("duplicate_move_id", "=", self._origin.id),
                    ("state", "!=", "cancel"),
                ],
                limit=1,
            )
        return self.env["account.move"]

    def _bill_duplicate_label(self):
        return self._bill_other_label(self.bill_duplicate_of_id)

    def _bill_other_label(self, other):
        """Cómo nombrar otra factura en un aviso: si tiene el mismo número que
        esta, decir cuándo se subió (el número no la distingue)."""
        if other.ref and _norm_ref(other.ref) == _norm_ref(self.ref):
            return _("otra factura con el mismo número, subida el %s") % format_date(
                self.env, other.create_date
            )
        return _("la factura %s") % _label(other)

    def unlink(self):
        # Las que parecían copia de estas, o repetían sus líneas, dejan de serlo.
        others = self._bill_dependants()
        res = super().unlink()
        others.exists()._bill_check_run()
        return res

    def button_cancel(self):
        res = super().button_cancel()
        self._bill_dependants()._bill_check_run()
        return res

    def _bill_dependants(self):
        if not self.ids:
            return self.browse()
        return self.search(
            [
                ("id", "not in", self.ids),
                ("state", "=", "draft"),
                ("move_type", "in", _IN),
                "|",
                ("bill_duplicate_of_id", "in", self.ids),
                ("invoice_line_ids.bill_repeat_line_id.move_id", "in", self.ids),
            ]
        )

    def _bill_mark_repeated_lines(self):
        """Marca las líneas iguales (concepto, cantidad y precio) a otras ya
        facturadas por el proveedor: el copia y pega de la factura anterior."""
        self.ensure_one()
        lines = self.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        quiet = lines.with_context(bill_check_skip=True)
        quiet.write({"bill_repeat_line_id": False, "bill_repeat_recurrent": False})
        if (
            self.move_type != "in_invoice"
            or not lines
            or not self.commercial_partner_id
        ):
            return
        since = (self.invoice_date or fields.Date.context_today(self)) - timedelta(
            days=_DAYS_BACK
        )
        domain = self._bill_older_domain("move_id.") + [
            ("display_type", "=", "product"),
            ("parent_state", "!=", "cancel"),
            ("move_id.move_type", "=", "in_invoice"),
            ("date", ">=", since),
        ]
        if self.project_id:
            domain.append(("move_id.project_id", "=", self.project_id.id))
        history = self.env["account.move.line"].search(
            domain, order="date desc, id desc", limit=_HISTORY
        )
        words_of = {old.id: _words(old.name) for old in history}
        for line in lines:
            words = _words(line.name)
            if not words or not line.quantity or not line.price_unit:
                continue
            hits = history.filtered(
                lambda old: (
                    float_compare(old.quantity, line.quantity, 2) == 0
                    and float_compare(old.price_unit, line.price_unit, 2) == 0
                    and (
                        words == words_of[old.id]
                        or _score(words, words_of[old.id]) >= _MIN_SCORE
                    )
                )
            )
            if hits:
                posted = hits.filtered(lambda old: old.parent_state == "posted")
                line.with_context(bill_check_skip=True).write(
                    {
                        "bill_repeat_line_id": hits[0].id,
                        "bill_repeat_recurrent": len(posted.move_id) >= _RECURRENT,
                    }
                )

    def _bill_receptor_note(self, receptor):
        """Avisos del receptor que no paran la factura (eso lo hace el
        cortafuegos fiscal con el CIF): sin receptor o con un nombre ajeno."""
        vat = self._clean_vat(receptor.get("cif"))
        name = (receptor.get("nombre") or "").strip()
        if not vat and not name:
            return _("La factura no dice a quién va dirigida.")
        if not self._matches_company(self.company_id, vat, name):
            return _("La factura va dirigida a «%s», que no parece tu empresa.") % (
                name or vat
            )
        return False

    def _bill_first_in_obra(self):
        self.ensure_one()
        if self.move_type != "in_invoice" or not self.project_id:
            return False
        if not self.commercial_partner_id:
            return False
        return not self.search_count(
            [
                ("commercial_partner_id", "in", self._bill_supplier_ids()),
                ("project_id", "=", self.project_id.id),
                ("move_type", "=", "in_invoice"),
                ("state", "!=", "cancel"),
                ("id", "!=", self._origin.id or 0),
            ],
            limit=1,
        )

    def action_bill_not_duplicate(self):
        self.ensure_one()
        return {
            "name": _("No es duplicada"),
            "type": "ir.actions.act_window",
            "res_model": "bill.check.duplicate.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_move_id": self.id},
        }
