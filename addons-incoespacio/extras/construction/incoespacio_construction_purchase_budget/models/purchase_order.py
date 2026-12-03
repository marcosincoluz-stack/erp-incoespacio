from odoo import _, api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    supply_partidas = fields.Char(
        string="Partidas",
        compute="_compute_supply_partidas",
        help="Las partidas del presupuesto que se contratan en esta compra.",
    )

    @api.depends("order_line.name", "order_line.construction_line_id")
    def _compute_supply_partidas(self):
        for order in self:
            names = [
                (line.name or "").splitlines()[0][:60]
                for line in order.order_line
                if line.construction_line_id
            ]
            text = "; ".join(names[:3])
            if len(names) > 3:
                text += _(" y %s más") % (len(names) - 3)
            order.supply_partidas = text
