from odoo import models
from odoo.exceptions import UserError


def _flat(plan):
    for item in plan:
        if isinstance(item, (list, tuple)):
            yield from _flat(item)
        else:
            yield item


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _reconcile_plan(self, reconciliation_plan):
        # Todo pago acaba conciliando: el botón de pago, las remesas SEPA y
        # el extracto del banco. Se para aquí una sola vez para todos.
        lines = self.browse()
        for group in _flat(reconciliation_plan):
            lines |= group
        lines._bill_review_check_payment()
        return super()._reconcile_plan(reconciliation_plan)

    def _bill_review_check_payment(self):
        blocked = self.filtered(
            lambda l: l.account_type == "liability_payable"
        ).move_id._bill_payment_blocked()
        if not blocked:
            return
        others = (self - blocked.line_ids).move_id
        # Casar la factura con un abono del proveedor no es pagarla.
        if all(move.move_type == "in_refund" for move in others):
            return
        raise UserError(blocked._bill_payment_block_message())
