from odoo import api, fields, models

# docs/asistente-ia-proveedores.md, sprint 6: la zona de una obra es la ciudad
# de su «Dirección de entrega» (donde se hace la obra). Si no tiene una propia,
# la del cliente, y se dice.
SOURCES = [("obra", "Dirección de la obra"), ("cliente", "Dirección del cliente")]


class SaleOrder(models.Model):
    _inherit = "sale.order"

    assistant_city = fields.Char(
        string="Ciudad de la obra", compute="_compute_assistant_city", store=True
    )
    assistant_province = fields.Char(
        string="Provincia de la obra", compute="_compute_assistant_city", store=True
    )
    assistant_city_source = fields.Selection(
        SOURCES,
        string="Ciudad sacada de",
        compute="_compute_assistant_city",
        store=True,
    )

    @api.depends(
        "partner_id.city",
        "partner_id.state_id",
        "partner_shipping_id.city",
        "partner_shipping_id.state_id",
    )
    def _compute_assistant_city(self):
        for order in self:
            site = order.partner_shipping_id
            own = site and site != order.partner_id and site.city
            where = site if own else order.partner_id
            order.assistant_city = (where.city or "").strip() or False
            order.assistant_province = where.state_id.name or False
            source = ("obra" if own else "cliente") if order.assistant_city else False
            order.assistant_city_source = source


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    assistant_city = fields.Char(related="order_id.assistant_city", string="Ciudad")
    assistant_province = fields.Char(
        related="order_id.assistant_province", string="Provincia"
    )


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    assistant_city = fields.Char(
        related="construction_line_id.order_id.assistant_city", string="Ciudad"
    )
    assistant_province = fields.Char(
        related="construction_line_id.order_id.assistant_province", string="Provincia"
    )


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    assistant_city = fields.Char(
        related="construction_line_id.order_id.assistant_city", string="Ciudad"
    )
    assistant_province = fields.Char(
        related="construction_line_id.order_id.assistant_province", string="Provincia"
    )
