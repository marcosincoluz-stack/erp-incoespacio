from odoo import api, fields, models
from odoo.tools import float_compare


class ConstructionPurchaseMeasure(models.Model):
    _inherit = "construction.purchase.measure"

    breakdown = fields.Json(string="Desglose medido", readonly=True)
    breakdown_text = fields.Text(string="Desglose", compute="_compute_breakdown_text")

    @api.model_create_multi
    def create(self, vals_list):
        # La medición no se cambia luego: el desglose se fotografía al crearla,
        # solo si cuadra con lo medido (desde el escritorio puede no cuadrar).
        for vals in vals_list:
            if vals.get("breakdown"):
                continue
            line = self.env["purchase.order.line"].browse(vals["purchase_line_id"])
            items = line.measure_item_ids
            total = sum(items.mapped("qty"))
            if items and not float_compare(total, vals.get("qty_origin", 0.0), 4):
                vals["breakdown"] = [item._as_row() for item in items]
        return super().create(vals_list)

    @api.depends("breakdown")
    def _compute_breakdown_text(self):
        Item = self.env["construction.purchase.measure.item"]
        for measure in self:
            rows = measure.breakdown or []
            measure.breakdown_text = "\n".join(Item._row_text(r) for r in rows) or False
