from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare

PURCHASER = "purchase.group_purchase_user"


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    measure_ids = fields.One2many(
        "construction.purchase.measure", "purchase_line_id", string="Mediciones"
    )
    # La columna que edita el jefe de obra en «Mediciones de proveedores».
    measure_qty_origin = fields.Float(
        string="Medido a origen",
        digits="Product Unit of Measure",
        compute="_compute_measure_qty_origin",
        inverse="_inverse_measure_qty_origin",
    )
    measure_last_date = fields.Date(
        string="Última medición", compute="_compute_measure_last", store=True
    )

    def write(self, vals):
        # Apuntar lo medido no cambia la línea: crea una medición. Así no pasa
        # por los ganchos de la compra, que el jefe de obra no puede leer.
        if set(vals) == {"measure_qty_origin"}:
            self.check_access_rights("write")
            self.check_access_rule("write")
            self._measure_record(vals["measure_qty_origin"])
            return True
        # Quien solo mide no cambia la compra: es el contrato.
        if not self.env.su and not self.env.user.has_group(PURCHASER):
            if self.env.user.has_group(
                "incoespacio_construction_purchase_measure.group_purchase_measurer"
            ):
                raise AccessError(
                    _("Solo puedes apuntar lo medido, no cambiar la compra.")
                )
        return super().write(vals)

    @api.depends("qty_received")
    def _compute_measure_qty_origin(self):
        for line in self:
            line.measure_qty_origin = line.qty_received

    def _inverse_measure_qty_origin(self):
        for line in self:
            line._measure_record(line.measure_qty_origin)

    def _measure_record(self, qty_origin):
        Measure = self.env["construction.purchase.measure"]
        for line in self:
            if float_compare(qty_origin, line.qty_received, 6):
                Measure.create({"purchase_line_id": line.id, "qty_origin": qty_origin})

    def _qty_billed(self):
        """Lo que el proveedor ya ha facturado de esta partida: solo facturas
        publicadas. Un borrador o una rechazada todavía no cuentan (el
        qty_invoiced de Odoo sí los suma). sudo: el jefe de obra no lee
        contabilidad y aquí solo se suma una cantidad."""
        self.ensure_one()
        qty = 0.0
        for aml in self.sudo().invoice_lines:
            if aml.parent_state == "posted":
                sign = -1 if aml.move_id.move_type == "in_refund" else 1
                qty += sign * aml.product_uom_id._compute_quantity(
                    aml.quantity, self.product_uom
                )
        return qty

    @api.depends("measure_ids.date")
    def _compute_measure_last(self):
        for line in self:
            line.measure_last_date = max(line.measure_ids.mapped("date"), default=False)

    def action_open_measures(self):
        self.ensure_one()
        return {
            "name": self.name,
            "type": "ir.actions.act_window",
            "res_model": "construction.purchase.measure",
            "view_mode": "tree,form",
            "domain": [("purchase_line_id", "=", self.id)],
            "context": {"default_purchase_line_id": self.id},
            "target": "new",
        }


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        """Quien solo mide ve la compra, pero no sus botones (enviar, crear
        factura, cancelar, bloquear): no puede usarlos. Se marca con groups
        antes de la caché de vistas, que es la misma para todos los grupos."""
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == "form":
            for button in arch.xpath("//header/button"):
                if button.get("groups", "base.group_user") == "base.group_user":
                    button.set("groups", PURCHASER)
        return arch, view
