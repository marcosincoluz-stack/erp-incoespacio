from odoo import api, fields, models


class BillReviewWizard(models.TransientModel):
    _name = "bill.review.wizard"
    _description = "Visto bueno de facturas de proveedor"

    action = fields.Selection(
        [
            ("approve", "Reconocer"),
            ("reject", "Rechazar"),
            ("force", "Pagar sin visto bueno"),
        ],
        required=True,
        readonly=True,
    )
    move_ids = fields.Many2many("account.move", string="Facturas", readonly=True)
    note = fields.Text(string="Motivo")
    note_required = fields.Boolean(compute="_compute_note_required")

    @api.depends("action", "move_ids.bill_repeat_count")
    def _compute_note_required(self):
        for wizard in self:
            wizard.note_required = wizard.action != "approve" or any(
                wizard.move_ids.mapped("bill_repeat_count")
            )

    def action_confirm(self):
        self.ensure_one()
        self.move_ids._bill_review_apply(self.action, self.note)
        return {"type": "ir.actions.act_window_close"}
