from odoo import models


class AccountPaymentOrder(models.Model):
    _inherit = "account.payment.order"

    def draft2open(self):
        # Antes de generar el fichero del banco, otra vez: una factura pudo
        # volver a esperar visto bueno (la cambiaron) después de meterla.
        self.payment_line_ids._bill_review_check_order()
        return super().draft2open()
