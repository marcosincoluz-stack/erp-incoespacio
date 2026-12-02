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
