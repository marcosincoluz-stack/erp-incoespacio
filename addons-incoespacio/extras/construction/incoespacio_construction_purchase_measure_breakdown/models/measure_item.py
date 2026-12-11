from odoo import api, fields, models
from odoo.tools import float_repr

# Clave de la fila (la misma que las mediciones de la certificación) → campo.
DIMS = {
    "units": "dim_units",
    "length": "dim_length",
    "width": "dim_width",
    "height": "dim_height",
}


def _num(value):
    """5.0 → «5», 2.75 → «2,75»."""
    return float_repr(value, 3).rstrip("0").rstrip(".").replace(".", ",")


def uom_kind(uom):
    """Qué medidas pide la unidad. Por el nombre: el BC3 mete los m² en la
    categoría de longitud. Lo que no se reconoce se mide en unidades."""
    name = (uom.name or "").lower().replace(" ", "").replace("²", "2")
    name = name.replace("³", "3")
    if name in ("m2", "m2.", "mt2"):
        return "surface"
    if name in ("m3", "m3.", "mt3"):
        return "volume"
    if name in ("m", "ml", "m.", "mt", "mts"):
        return "length"
    return "units"


class ConstructionPurchaseMeasureItem(models.Model):
    """Una línea del desglose de lo medido en una partida: un tabique, un
    paño, un punto de luz. Es lo medido a origen y se reutiliza cada mes."""

    _name = "construction.purchase.measure.item"
    _description = "Línea del desglose de una medición"
    _order = "purchase_line_id, sequence, id"

    purchase_line_id = fields.Many2one(
        "purchase.order.line",
        string="Partida contratada",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    zone = fields.Char(string="Zona")
    name = fields.Char(string="Línea")
    dim_units = fields.Float(string="Uds")
    dim_length = fields.Float(string="Largo")
    dim_width = fields.Float(string="Ancho")
    dim_height = fields.Float(string="Alto")
    # Las medidas vacías no cuentan (como en Presto): 0 en Float es «vacío».
    percent = fields.Float(string="% hecho", default=100.0)
    qty = fields.Float(
        string="Medido",
        digits="Product Unit of Measure",
        compute="_compute_qty",
        store=True,
    )
    note = fields.Char(string="Nota")

    @api.depends(*DIMS.values(), "percent", "purchase_line_id.product_qty")
    def _compute_qty(self):
        for item in self:
            item.qty = item._qty_for(item.purchase_line_id.product_qty)

    def _qty_for(self, contracted):
        """Uds × Largo × Ancho × Alto × %; sin medidas, el % de lo contratado."""
        nums = [self[field] for field in DIMS.values() if self[field]]
        base = contracted if not nums else 1.0
        for num in nums:
            base *= num
        return base * (self.percent or 0.0) / 100.0

    def _as_row(self):
        return {
            "id": self.id,
            "zone": self.zone or "",
            "name": self.name or "",
            **{key: self[field] or None for key, field in DIMS.items()},
            "percent": self.percent,
            "qty": self.qty,
            "note": self.note or "",
        }

    def _row_text(self, row):
        dims = [_num(row[k]) for k in DIMS if row.get(k)]
        if row.get("percent") != 100:
            dims.append("%s %%" % _num(row.get("percent") or 0))
        label = " · ".join(filter(None, [row.get("zone"), row.get("name")]))
        text = "%s: %s = %s" % (label or "-", " × ".join(dims) or "-", _num(row["qty"]))
        return text + (" (%s)" % row["note"] if row.get("note") else "")


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    measure_item_ids = fields.One2many(
        "construction.purchase.measure.item", "purchase_line_id", string="Desglose"
    )

    def _measure_breakdown_set(self, rows):
        """Deja el desglose como viene del móvil: las filas con id se cambian,
        las nuevas se crean y las que faltan se borran (el id se conserva para
        que la certificación sepa qué ha avanzado cada línea)."""
        self.ensure_one()
        Item = self.env["construction.purchase.measure.item"]
        keep = Item
        for seq, row in enumerate(rows or []):
            vals = {
                "purchase_line_id": self.id,
                "sequence": seq,
                "zone": (row.get("zone") or "").strip(),
                "name": (row.get("name") or "").strip(),
                "note": (row.get("note") or "").strip(),
                "percent": float(row.get("percent") or 0.0),
            }
            vals.update({f: float(row.get(key) or 0.0) for key, f in DIMS.items()})
            item = self.measure_item_ids.filtered(lambda i, r=row: i.id == r.get("id"))
            if item:
                item.write(vals)
            else:
                item = Item.create(vals)
            keep |= item
        (self.measure_item_ids - keep).unlink()
        return sum(keep.mapped("qty"))
