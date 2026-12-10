from odoo import _, fields, models
from odoo.exceptions import UserError


class BillCheckDuplicateWizard(models.TransientModel):
    _name = "bill.check.duplicate.wizard"
    _description = "Confirmar que una factura no es repetida"

    move_id = fields.Many2one("account.move", required=True, readonly=True)
    duplicate_of_id = fields.Many2one(
        related="move_id.bill_duplicate_of_id", string="Parece repetida de"
    )
    note = fields.Text(string="Por qué no es repetida", required=True)

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group("incoespacio_security.group_invoice_validator"):
            raise UserError(_("Solo facturación puede confirmar que no es repetida."))
        move = self.move_id
        move.with_context(bill_check_skip=True).write(
            {"bill_duplicate_ok": True, "bill_duplicate_note": self.note}
        )
        move._bill_check_run()
        move.message_post(
            body=_("No es repetida de %s: %s")
            % (self.duplicate_of_id.ref or self.duplicate_of_id.name, self.note),
            subtype_xmlid="mail.mt_note",
        )
        return {"type": "ir.actions.act_window_close"}
