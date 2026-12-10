from odoo import api, models


class AccountPaymentLineCreate(models.TransientModel):
    _inherit = "account.payment.line.create"

    # Mismas dependencias que el original: un depends propio las sustituiría.
    @api.depends(
        "date_type",
        "move_date",
        "due_date",
        "journal_ids",
        "invoice",
        "target_move",
        "allow_blocked",
        "payment_mode",
        "partner_ids",
    )
    def _compute_move_line_domain(self):
        # El asistente «Crear líneas de pago» no propone lo que no se puede
        # pagar: facturas que esperan visto bueno o rechazadas.
        res = super()._compute_move_line_domain()
        for wizard in self:
            wizard.move_line_domain = list(wizard.move_line_domain or []) + [
                ("move_id.bill_review_state", "not in", ("pending", "rejected"))
            ]
        return res
