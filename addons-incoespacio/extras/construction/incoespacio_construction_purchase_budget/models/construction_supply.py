from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ConstructionSupply(models.Model):
    """Qué proveedor hace una partida (o parte de ella), cuánto y a qué precio.

    Una partida puede tener varios: dos pintores que se reparten los m², o el
    pintor y la tienda que pone la pintura. Al crear las compras, cada reparto
    es una línea de la compra de su proveedor.
    """

    _name = "construction.supply"
    _description = "Proveedor de una partida de obra"
    _order = "sale_line_id, id"

    sale_line_id = fields.Many2one(
        "sale.order.line",
        string="Partida",
        required=True,
        ondelete="cascade",
        index=True,
        domain="[('display_type', '=', False)]",
    )
    order_id = fields.Many2one(related="sale_line_id.order_id", store=True)
    partner_id = fields.Many2one("res.partner", string="Proveedor", required=True)
    product_qty = fields.Float(
        string="Cantidad", digits="Product Unit of Measure", required=True
    )
    product_uom = fields.Many2one("uom.uom", string="Unidad")
    price_agreed = fields.Float(
        string="Precio pactado", digits="Product Price", required=True
    )
    currency_id = fields.Many2one(related="sale_line_id.currency_id")
    amount = fields.Monetary(string="Importe", compute="_compute_amount", store=True)
    purchase_line_id = fields.Many2one(
        "purchase.order.line", string="Línea de compra", readonly=True, copy=False
    )
    purchase_id = fields.Many2one(
        related="purchase_line_id.order_id", string="Compra", store=True
    )

    @api.depends("product_qty", "price_agreed")
    def _compute_amount(self):
        for supply in self:
            supply.amount = supply.product_qty * supply.price_agreed

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        line = self.env["sale.order.line"].browse(vals.get("sale_line_id"))
        if line:
            # Por defecto, lo que queda de la partida al coste objetivo.
            done = sum(
                s.product_qty
                for s in line.supply_ids
                if s.product_uom == line.product_uom
            )
            vals.setdefault("product_qty", max(line.qty_planned - done, 0.0))
            vals.setdefault("product_uom", line.product_uom.id)
            vals.setdefault("price_agreed", line.price_planned)
        return vals

    @api.model
    def _work_product(self, uom):
        """Producto de servicio «Trabajo de obra» en la unidad de la partida:
        Odoo no deja comprar m² con un producto en unidades."""
        base = self.env.ref(
            "incoespacio_construction_purchase_budget.product_obra_work"
        )
        if not uom or uom.category_id == base.uom_id.category_id:
            return base
        code = "OBRA-COMPRA-%s" % uom.id
        product = self.env["product.product"].search(
            [("default_code", "=", code)], limit=1
        )
        # sudo justificado: quien crea las compras no tiene por qué poder crear
        # productos, y este es un producto técnico, uno por unidad de medida.
        return product or base.sudo().copy(
            {
                "name": "%s (%s)" % (base.name, uom.name),
                "default_code": code,
                "uom_id": uom.id,
                "uom_po_id": uom.id,
            }
        ).with_env(self.env)

    def _purchase_line_vals(self, order, product=None):
        self.ensure_one()
        product = product or self._work_product(self.product_uom)
        line = self.sale_line_id
        code = getattr(line, "bc3_code", False)
        name = (line.name or "").strip()
        return {
            "order_id": order.id,
            "product_id": product.id,
            # El nombre de la partida BC3 ya suele llevar su código delante.
            "name": "[%s] %s" % (code, name) if code and code not in name else name,
            "product_qty": self.product_qty,
            "product_uom": (self.product_uom or product.uom_po_id).id,
            "price_unit": self.price_agreed,
            "construction_line_id": line.id,
            # En el orden del presupuesto, bajo su capítulo.
            "sequence": line.sequence,
            "date_planned": fields.Datetime.now(),
        }

    def write(self, vals):
        if self.filtered("purchase_line_id") and vals.keys() - {"purchase_line_id"}:
            raise UserError(
                _(
                    "Esta partida ya está en la compra %s. "
                    "Los cambios se hacen en la compra, que es el contrato."
                )
                % ", ".join(self.mapped("purchase_id.name"))
            )
        res = super().write(vals)
        self.env["assistant.alert"]._recheck_later(self.order_id)
        return res

    @api.model_create_multi
    def create(self, vals_list):
        supplies = super().create(vals_list)
        self.env["assistant.alert"]._recheck_later(supplies.order_id)
        return supplies

    def unlink(self):
        if self.filtered("purchase_line_id"):
            raise UserError(
                _("Ya está en una compra: quítala de la compra, que es el contrato.")
            )
        orders = self.order_id
        res = super().unlink()
        self.env["assistant.alert"]._recheck_later(orders)
        return res
