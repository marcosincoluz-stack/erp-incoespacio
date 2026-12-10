from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare, format_date

from .purchase_match import _net_price

_STATES = [
    ("matched", "Enlazada a su compra"),
    ("ambiguous", "Cuadra con varias compras"),
    ("unmatched", "No cuadra con nada medido"),
    ("no_purchase", "Proveedor sin compras"),
]


class AccountMove(models.Model):
    _inherit = "account.move"

    bill_purchase_state = fields.Selection(
        _STATES, string="Compra", copy=False, readonly=True, tracking=True
    )
    bill_purchase_id = fields.Many2one(
        "purchase.order",
        string="Compra de la factura",
        copy=False,
        domain="[('id', 'in', bill_purchase_candidate_ids)]",
    )
    bill_valuation_id = fields.Many2one(
        "construction.purchase.valuation",
        string="Relación valorada",
        copy=False,
        readonly=True,
    )
    bill_purchase_candidate_ids = fields.Many2many(
        "purchase.order", string="Compras posibles", copy=False, readonly=True
    )
    bill_auto_approved = fields.Boolean("Aprobada sola", copy=False, readonly=True)
    bill_match_mode = fields.Selection(
        [
            ("lines", "Por líneas"),
            ("valuation", "Por el importe de la relación valorada"),
        ],
        string="Cómo cuadra",
        copy=False,
        readonly=True,
    )

    # -- Cuándo se busca -----------------------------------------------------

    def _apply_ai_extracted_data(self, data, force=False):
        result = super()._apply_ai_extracted_data(data, force=force)
        if result is not False and self.move_type == "in_invoice":
            self._bill_purchase_match(data)
        return result

    def write(self, vals):
        res = super().write(vals)
        # Facturación elige la compra cuando cuadra con varias.
        if vals.get("bill_purchase_id") and not self.env.context.get("bill_check_skip"):
            for move in self:
                move._bill_purchase_link(move.bill_purchase_id)
                move._bill_check_run()
        return res

    def action_bill_purchase_match(self):
        for move in self.filtered(lambda m: m.move_type == "in_invoice"):
            move._bill_purchase_match()
        return True

    def _bill_purchase_match(self, data=None):
        self.ensure_one()
        if self.state != "draft":
            return
        purchase, valuation, candidates, state = self._bill_find_purchase(data)
        self.with_context(bill_check_skip=True).write(
            {
                "bill_purchase_state": state,
                "bill_valuation_id": valuation.id,
                "bill_purchase_candidate_ids": [(6, 0, candidates.ids)],
                "bill_purchase_id": purchase.id,
            }
        )
        if purchase:
            self._bill_purchase_link(purchase)
        self._bill_check_run()

    def _bill_purchase_link(self, purchase):
        """La obra y la partida salen de la compra, no se adivinan.

        Si las líneas casan una a una, se enlazan. Si no (factura de una sola
        línea) pero el importe es el de la relación valorada, cuadra por la
        relación sin tocar las líneas: enlazarlas falsearía lo facturado
        (1 ud frente a 150 m²)."""
        self.ensure_one()
        self._bill_guess_valuation(purchase)
        fit = self._bill_fit(purchase)
        mode = "lines"
        if not fit:
            if self._bill_valuation_fits(self.bill_valuation_id):
                mode = "valuation"
            else:
                fit = self._bill_fit(purchase, strict=False)
        quiet = self.with_context(bill_check_skip=True)
        vals = {
            "project_id": purchase.project_id.id,
            "bill_purchase_state": "matched",
            "bill_match_mode": mode,
        }
        if "ocr_obra_state" in self._fields:
            vals["ocr_obra_state"] = "confirmed"
        quiet.write(vals)
        if mode == "valuation":
            self.invoice_line_ids.filtered("purchase_line_id").with_context(
                bill_check_skip=True
            ).write({"purchase_line_id": False})
        for line, pline in fit.items():
            line.with_context(bill_check_skip=True).write(
                {
                    "purchase_line_id": pline.id,
                    "construction_line_id": pline.construction_line_id.id,
                }
            )

    def _bill_guess_valuation(self, purchase):
        """Sin referencia RV: la única relación enviada de la compra con ese importe."""
        if self.bill_valuation_id.purchase_id != purchase:
            sent = (
                self.env["construction.purchase.valuation"]
                .search([("purchase_id", "=", purchase.id), ("state", "=", "sent")])
                .filtered(self._bill_valuation_fits)
            )
            quiet = self.with_context(bill_check_skip=True)
            quiet.bill_valuation_id = len(sent) == 1 and sent

    # -- Comprobaciones y aprobación ------------------------------------------

    def _bill_first_in_obra(self):
        # Con compra, ser la primera factura de la obra es lo esperado.
        return not self.bill_purchase_id and super()._bill_first_in_obra()

    def _bill_check_reasons(self):
        reasons = super()._bill_check_reasons()
        if self.move_type != "in_invoice":
            return reasons
        if self.bill_purchase_state == "unmatched":
            reasons.append(
                _(
                    "No hay nada medido sin facturar a este proveedor que cuadre con esta factura."
                )
            )
        elif self.bill_purchase_state == "ambiguous":
            reasons.append(
                _(
                    "Cuadra con varias compras (%s): elige la buena en «Compra de la factura»."
                )
                % ", ".join(self.bill_purchase_candidate_ids.mapped("name"))
            )
        if not self.bill_purchase_id:
            return reasons
        reasons += self._bill_valuation_reasons()
        if self.bill_match_mode == "valuation":
            return reasons
        for line in self.invoice_line_ids.filtered(
            lambda l: l.display_type == "product"
        ):
            pline = line.purchase_line_id
            label = (line.name or "")[:50]
            if not pline:
                reasons.append(
                    _("«%s» no está en la compra: fuera de contrato.") % label
                )
                continue
            net = _net_price(line)
            if not self._bill_close_enough(net, pline.price_unit):
                reasons.append(
                    _("«%s»: precio %.2f, pactado %.2f.")
                    % (label, net, pline.price_unit)
                )
            # Lo publicado antes más esta factura (aún en borrador).
            billed = pline._qty_billed() + sum(
                mine.quantity
                for mine in self.invoice_line_ids
                if mine.purchase_line_id == pline and self.state == "draft"
            )
            if float_compare(billed, pline.qty_received, precision_digits=4) > 0:
                reasons.append(
                    _("«%s»: facturado a origen %s, medido %s.")
                    % (label, billed, pline.qty_received)
                )
        return reasons

    def _bill_valuation_reasons(self):
        valuation = self.bill_valuation_id
        if not valuation:
            return []
        reasons = []
        if not self._bill_valuation_fits(valuation):
            reasons.append(
                _("Factura %.2f sin IVA y la relación valorada %s es de %.2f.")
                % (self.amount_untaxed, valuation.name, valuation.amount_total)
            )
        # El copia y pega con referencia: otra factura (publicada o en borrador)
        # ya cobra esta relación.
        other = self.search(
            [
                ("bill_valuation_id", "=", valuation.id),
                ("state", "!=", "cancel"),
                ("bill_review_state", "!=", "rejected"),  # esa no se paga
                ("id", "!=", self._origin.id or 0),
            ],
            limit=1,
        )
        if other:
            reasons.append(
                _("La relación valorada %s ya la cobra %s.")
                % (valuation.name, self._bill_other_label(other))
            )
        return reasons

    def _bill_dependants(self):  # también las que cobran la misma relación
        rvs = self.bill_valuation_id.ids
        same = self.search([("state", "=", "draft"), ("bill_valuation_id", "in", rvs)])
        return super()._bill_dependants() | (same - self)

    def _bill_check_run(self):
        res = super()._bill_check_run()
        if not self.env.context.get("bill_check_skip"):
            # Lo que se aprobó solo y ahora tiene un aviso (otra factura cobra
            # la misma relación, cambió algo…) vuelve a esperar al jefe de obra.
            revoked = self.filtered(
                lambda m: (
                    m.bill_auto_approved
                    and m.bill_review_state == "approved"
                    and m.bill_check_reasons
                )
            )
            for move in revoked:
                move._bill_review_set(
                    "pending",
                    _("Aprobación automática retirada: %s")
                    % move.bill_check_reasons.splitlines()[0],
                    user=self.env["res.users"],
                )
            self._bill_auto_approve()
        return res

    def _bill_review_set(self, state, note=False, user=None):
        res = super()._bill_review_set(state, note=note, user=user)
        # sudo: el visto bueno lo puede dar el jefe de obra, que solo lee.
        self.sudo().with_context(bill_check_skip=True, bill_review_skip=True).write(
            {"bill_auto_approved": False}
        )
        return res

    @api.constrains("construction_not_job", "bill_purchase_id")
    def _check_not_job_with_purchase(self):
        for move in self:
            if move.construction_not_job and move.bill_purchase_id:
                raise ValidationError(
                    _(
                        "%s está enlazada a la compra %s de una obra: "
                        "no puede marcarse «no es de obra»."
                    )
                    % (move.ref or move.name, move.bill_purchase_id.name)
                )

    def _bill_auto_approve(self):
        """Si cuadra con lo medido, el visto bueno ya lo dio el jefe de obra al
        medir: se aprueba sola, a su nombre."""
        approved = super()._bill_auto_approve()
        for move in self.filtered(
            lambda m: (
                m.move_type == "in_invoice"
                and m.bill_review_state == "pending"
                and m.bill_purchase_id
                and not m.bill_check_reasons
            )
        ):
            plines = (
                move.invoice_line_ids.purchase_line_id
                or move.bill_valuation_id.line_ids.purchase_line_id
            )
            measures = plines.measure_ids
            last = measures.sorted(lambda m: (m.date, m.id))[-1:]
            note = _("Cuadra con lo medido el %s") % format_date(self.env, last.date)
            if move.bill_match_mode == "valuation":
                note = _("Cuadra con el importe medido el %s") % format_date(
                    self.env, last.date
                )
            if move.bill_valuation_id:
                note += _(" (relación valorada %s)") % move.bill_valuation_id.name
            move._bill_review_set("approved", note, user=last.user_id)
            move.sudo().with_context(bill_check_skip=True, bill_review_skip=True).write(
                {"bill_auto_approved": True}
            )
            approved |= move
        return approved

    def action_post(self):
        res = super().action_post()
        for move in self.filtered("bill_valuation_id"):
            # Cuadra o el jefe la dio por buena (sudo: facturación no edita RV).
            rv = move.bill_valuation_id
            if move.bill_review_state == "approved" or move._bill_valuation_fits(rv):
                rv.sudo().state = "invoiced"
        return res
