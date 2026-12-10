import hashlib
import json

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import formatLang

VALIDATOR = "incoespacio_security.group_invoice_validator"
# Pagar sin visto bueno: solo el responsable de contabilidad.
FORCER = "account.group_account_manager"
REVIEWER = "incoespacio_invoice_bill_approval.group_bill_reviewer"
BLOCKING = ("pending", "rejected")
_STATES = [
    ("pending", "Pendiente"),
    ("approved", "Aprobada"),
    ("rejected", "Rechazada"),
    ("forced", "Sin visto bueno"),
]
_DONE = {"approve": "approved", "reject": "rejected", "force": "forced"}
# Si cambia algo de esto después del visto bueno, hay que volver a darlo.
_WATCHED = {
    "partner_id",
    "ref",
    "project_id",
    "invoice_line_ids",
    "line_ids",
    "partner_bank_id",
    "construction_not_job",
}


class AccountMove(models.Model):
    _inherit = "account.move"

    bill_review_state = fields.Selection(
        _STATES, string="Visto bueno", copy=False, tracking=True, index=True
    )
    bill_review_uid = fields.Many2one(
        "res.users", string="Visto bueno de", copy=False, readonly=True
    )
    bill_review_date = fields.Datetime(
        string="Fecha del visto bueno", copy=False, readonly=True
    )
    bill_review_note = fields.Text(string="Nota", copy=False, readonly=True)
    bill_review_signature = fields.Char(copy=False, readonly=True)
    bill_reviewer_id = fields.Many2one(
        "res.users",
        string="Lo revisa",
        compute="_compute_bill_reviewer",
        help="El jefe de la obra. Vacío: facturación (facturas que no son de obra).",
    )
    bill_can_review = fields.Boolean(compute="_compute_bill_reviewer")
    bill_review_no_owner = fields.Boolean(
        string="Obra sin responsable", compute="_compute_bill_reviewer"
    )
    bill_not_job_uid = fields.Many2one(
        "res.users",
        string="Marcada «no es de obra» por",
        copy=False,
        readonly=True,
    )

    @api.depends("project_id.user_id", "construction_not_job")
    @api.depends_context("uid")
    def _compute_bill_reviewer(self):
        validator = self.env.user.has_group(VALIDATOR)
        for move in self:
            reviewer = move._bill_reviewer()
            # Factura de obra sin jefe asignado: nadie la reconoce (facturación
            # solo puede pagarla sin visto bueno, con motivo).
            no_owner = move._bill_is_obra() and not reviewer
            move.bill_reviewer_id = reviewer
            move.bill_review_no_owner = no_owner
            move.bill_can_review = (
                reviewer == self.env.user if reviewer else (validator and not no_owner)
            )

    def _bill_is_obra(self):
        return bool(self.project_id) and not self.construction_not_job

    def _bill_reviewer(self):
        """Quien sabe si el trabajo es real: el jefe de la obra."""
        self.ensure_one()
        if self._bill_is_obra():
            return self.project_id.user_id
        return self.env["res.users"]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("construction_not_job"):
                vals["bill_not_job_uid"] = self.env.uid
        moves = super().create(vals_list)
        fresh = moves.filtered(lambda m: not m.bill_review_state)
        fresh.filtered(lambda m: m.move_type == "in_invoice").with_context(
            bill_review_skip=True
        ).write({"bill_review_state": "pending"})
        # Un abono baja lo que se paga: no necesita visto bueno.
        fresh.filtered(lambda m: m.move_type == "in_refund").with_context(
            bill_review_skip=True
        ).write({"bill_review_state": "approved"})
        return moves

    def write(self, vals):
        if vals.get("construction_not_job"):
            # Quien la saca de obra no puede ser quien la apruebe.
            vals = dict(vals, bill_not_job_uid=self.env.uid)
        res = super().write(vals)
        if not self.env.context.get("bill_review_skip") and vals.keys() & _WATCHED:
            stale = self.filtered(
                lambda m: (
                    m.bill_review_state in ("approved", "forced")
                    and m.bill_review_signature
                    and m.bill_review_signature != m._bill_review_fingerprint()
                )
            )
            stale._bill_review_set(
                "pending",
                _("Visto bueno anulado: la factura cambió después de aprobarla."),
                user=self.env["res.users"],
            )
        return res

    def _bill_review_fingerprint(self):
        """Huella de lo que se aprobó: proveedor, número, total, obra, «no es de
        obra», cuenta bancaria de destino y líneas."""
        self.ensure_one()
        lines = [
            (line.name or "", round(line.quantity, 4), round(line.price_unit, 4))
            for line in self.invoice_line_ids.filtered(
                lambda l: l.display_type == "product"
            ).sorted("id")
        ]
        raw = json.dumps(
            [
                self.commercial_partner_id.id,
                self.ref or "",
                round(self.amount_total, 2),
                self.project_id.id,
                bool(self.construction_not_job),
                self.partner_bank_id.id,
                lines,
            ]
        )
        return hashlib.sha1(raw.encode()).hexdigest()

    def _bill_review_set(self, state, note=False, user=None):
        user = self.env.user if user is None else user
        # sudo justificado: el jefe de obra solo puede leer la factura; los
        # permisos ya se han comprobado en _bill_review_check.
        for move in self.sudo():
            move.with_context(bill_review_skip=True).write(
                {
                    "bill_review_state": state,
                    "bill_review_uid": user.id or False,
                    "bill_review_date": fields.Datetime.now(),
                    "bill_review_note": note or False,
                    "bill_review_signature": move._bill_review_fingerprint()
                    if state in ("approved", "forced")
                    else False,
                }
            )
            label = dict(_STATES)[state]
            who = user.name if user else _("el ERP")
            body = Markup("<b>%s</b> (%s)") % (label, who)
            if note:
                body += Markup("<br/>%s") % note
            move.message_post(
                body=body,
                subtype_xmlid="mail.mt_note",
                author_id=(user or self.env.user).partner_id.id,
            )
        self.env["assistant.alert"]._recheck_later(self)

    def _bill_review_apply(self, action, note=False):
        """Reconocer, rechazar o pagar sin visto bueno (desde el asistente)."""
        for move in self:
            move._bill_review_check(action, note)
        self._bill_review_set(_DONE[action], note)
        return True

    def _bill_review_check(self, action, note):
        self.ensure_one()
        if self.move_type != "in_invoice":
            raise UserError(_("Solo las facturas de proveedor llevan visto bueno."))
        name = self.ref or self.name
        if action == "force":
            if not self.env.user.has_group(FORCER):
                raise UserError(
                    _(
                        "Solo el responsable de contabilidad puede pagar sin visto bueno."
                    )
                )
        elif not (self.bill_can_review or self.env.user.has_group(VALIDATOR)):
            raise UserError(
                _("%s la revisa %s, el jefe de su obra.")
                % (name, self.bill_reviewer_id.name)
            )
        if action == "approve" and self.bill_review_no_owner:
            raise UserError(
                _(
                    "La obra de %s no tiene responsable: asígnalo en el proyecto. "
                    "Si es urgente, el responsable de contabilidad puede pagarla sin visto bueno."
                )
                % name
            )
        if (
            action == "approve"
            and self.construction_not_job
            and self.bill_not_job_uid == self.env.user
        ):
            raise UserError(
                _(
                    "%s la marcaste tú como «no es de obra»: la aprueba otra persona de facturación."
                )
                % name
            )
        if action == "approve" and not self.bill_can_review:
            raise UserError(
                _(
                    "%s la tiene que reconocer %s, el jefe de su obra. "
                    "Si es urgente, usa «Pagar sin visto bueno»."
                )
                % (name, self.bill_reviewer_id.name)
            )
        if action == "reject" and self.payment_state not in ("not_paid", False):
            raise UserError(_("%s ya está pagada: no se puede rechazar.") % name)
        if not note and (action != "approve" or self.bill_repeat_count):
            raise UserError(
                _("Escribe el motivo: %s tiene líneas ya facturadas.") % name
                if action == "approve"
                else _("Escribe el motivo.")
            )

    def _bill_auto_approve(self):
        """Gancho: otro módulo aprueba aquí lo que cuadra con lo medido."""
        return self.env["account.move"]

    def _bill_payment_block_message(self):
        rows = []
        for move in self:
            amount = formatLang(
                self.env, move.amount_total, currency_obj=move.currency_id
            )
            if move.bill_review_state == "rejected":
                why = _("rechazada por %s: %s") % (
                    move.bill_review_uid.name or "",
                    move.bill_review_note or "",
                )
            elif move.bill_review_no_owner:
                why = _("su obra no tiene responsable que dé el visto bueno")
            else:
                why = _("espera el visto bueno de %s") % (
                    move.bill_reviewer_id.name or _("facturación")
                )
            rows.append(
                "· %s (%s, %s): %s"
                % (move.ref or move.name, move.partner_id.name or "", amount, why)
            )
        return _(
            "No se puede pagar sin el visto bueno de quien estuvo en la obra:\n%s\n\n"
            "Si es urgente, facturación puede usar «Pagar sin visto bueno» "
            "explicando el motivo."
        ) % "\n".join(rows)

    def _bill_payment_blocked(self):
        return self.filtered(
            lambda m: m.move_type == "in_invoice" and m.bill_review_state in BLOCKING
        )

    def get_formview_id(self, access_uid=None):
        # Al abrir una factura desde un aviso, el jefe de obra sin contabilidad
        # ve su ficha ligera: la de contabilidad no la puede leer.
        user = self.env["res.users"].browse(access_uid) if access_uid else self.env.user
        if (
            user.has_group(REVIEWER)
            and not user.has_group("account.group_account_readonly")
            and not user.has_group("account.group_account_invoice")
        ):
            return self.env.ref(
                "incoespacio_invoice_bill_approval.view_bill_review_form"
            ).id
        return super().get_formview_id(access_uid=access_uid)

    def action_register_payment(self):
        blocked = self._bill_payment_blocked()
        if blocked:
            raise UserError(blocked._bill_payment_block_message())
        return super().action_register_payment()

    def action_bill_review(self):
        """Abre el asistente: reconocer, rechazar o pagar sin visto bueno."""
        action = self.env.context.get("bill_review_action", "approve")
        return {
            "name": dict(
                approve=_("Reconocer"),
                reject=_("Rechazar"),
                force=_("Pagar sin visto bueno"),
            )[action],
            "type": "ir.actions.act_window",
            "res_model": "bill.review.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_action": action,
                "default_move_ids": [(6, 0, self.ids)],
            },
        }
