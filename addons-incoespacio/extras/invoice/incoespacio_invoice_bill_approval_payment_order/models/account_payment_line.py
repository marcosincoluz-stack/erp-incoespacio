from odoo import api, models
from odoo.exceptions import UserError


class AccountPaymentLine(models.Model):
    _inherit = "account.payment.line"

    @api.model_create_multi
    def create(self, vals_list):
        # Cualquier camino que mete una factura en una remesa acaba aquí: el
        # botón de la factura, el asistente de la remesa o a mano.
        lines = super().create(vals_list)
        lines._bill_review_check_order()
        return lines

    def _bill_review_check_order(self):
        blocked = self.move_line_id.move_id._bill_payment_blocked()
        if blocked:
            raise UserError(blocked._bill_payment_block_message())
