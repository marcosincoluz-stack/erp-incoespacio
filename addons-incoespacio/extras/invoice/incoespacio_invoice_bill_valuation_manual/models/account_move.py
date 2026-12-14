from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountMove(models.Model):
    _inherit = "account.move"

    bill_valuation_id = fields.Many2one(
        readonly=False,
        tracking=True,
        domain="[('purchase_id', '=', bill_purchase_id), ('state', '!=', 'draft')]",
    )

    def write(self, vals):
        if "bill_purchase_id" in vals and "bill_valuation_id" not in vals:
            # Otra compra: la relación de la anterior ya no vale. Al enlazar se
            # vuelve a buscar la de la compra nueva por el importe.
            vals = dict(vals, bill_valuation_id=False)
        res = super().write(vals)
        if (
            "bill_valuation_id" in vals
            and "bill_purchase_id" not in vals
            and not self.env.context.get("bill_check_skip")
        ):
            # Facturación ha corregido la que citaba el proveedor.
            manual = self.with_context(bill_valuation_manual=True)
            for move in manual.filtered("bill_purchase_id"):
                move._bill_purchase_link(move.bill_purchase_id)
            self._bill_check_run()
        return res

    def _bill_guess_valuation(self, purchase):
        # La que eligió facturación no se toca, aunque la deje vacía.
        if self.env.context.get("bill_valuation_manual"):
            return None
        return super()._bill_guess_valuation(purchase)

    @api.constrains("bill_valuation_id", "bill_purchase_id")
    def _check_valuation_of_purchase(self):
        for move in self.filtered("bill_valuation_id"):
            if move.bill_valuation_id.purchase_id != move.bill_purchase_id:
                raise ValidationError(
                    _("La relación valorada %s no es de la compra %s.")
                    % (move.bill_valuation_id.name, move.bill_purchase_id.name or "—")
                )
