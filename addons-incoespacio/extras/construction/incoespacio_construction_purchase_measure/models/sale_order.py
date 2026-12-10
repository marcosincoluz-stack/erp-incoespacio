from odoo import _, models
from odoo.exceptions import AccessError

MEASURER = "incoespacio_construction_purchase_measure.group_purchase_measurer"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def action_create_supply_purchases(self):
        """El jefe de obra no compra en general, pero sí las compras de su obra.
        sudo: se crean a su nombre solo en la obra de la que es responsable, y
        salen ya confirmadas porque luego él no puede confirmarlas."""
        user = self.env.user
        if user.has_group("purchase.group_purchase_user") or not user.has_group(
            MEASURER
        ):
            return super().action_create_supply_purchases()
        self.ensure_one()
        if self.project_id.user_id != user:
            raise AccessError(
                _("Solo el responsable de la obra %s puede crear sus compras.")
                % self.project_id.display_name
            )
        action = super(SaleOrder, self.sudo()).action_create_supply_purchases()
        drafts = self.sudo()._supply_purchases().filtered(lambda p: p.state == "draft")
        drafts.button_confirm()
        return action
