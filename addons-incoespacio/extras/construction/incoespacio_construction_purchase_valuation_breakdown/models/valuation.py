from odoo import _, api, fields, models
from odoo.tools import float_is_zero

from odoo.addons.incoespacio_construction_purchase_measure_breakdown.models.measure_item import (
    DIMS,
    _num,
)


class PurchaseValuation(models.Model):
    _inherit = "construction.purchase.valuation"

    def _add_measure(self, measure):
        """Además del total, el desglose de lo medido y el de lo ya enviado,
        para que el proveedor vea qué línea ha avanzado."""
        res = super()._add_measure(measure)
        pline = measure.purchase_line_id
        line = self.line_ids.filtered(lambda l: l.purchase_line_id == pline)
        sent = line.search(
            [
                ("purchase_line_id", "=", pline.id),
                ("valuation_id.state", "!=", "draft"),
            ],
            order="id desc",
            limit=1,
        )
        line.write(
            {
                "breakdown": measure.breakdown or False,
                "breakdown_previous": sent.breakdown or False,
            }
        )
        return res


class PurchaseValuationLine(models.Model):
    _inherit = "construction.purchase.valuation.line"

    breakdown = fields.Json(string="Desglose a origen", readonly=True)
    breakdown_previous = fields.Json(string="Desglose enviado antes", readonly=True)
    breakdown_text = fields.Text(string="Desglose", compute="_compute_breakdown_text")

    def _breakdown_rows(self):
        """Las líneas del desglose que han cambiado en este periodo, con lo
        de antes, a origen y la diferencia. Las quitadas restan."""
        self.ensure_one()
        if not self.breakdown:
            return []
        before = {str(r["id"]): r for r in self.breakdown_previous or []}
        rows = []
        for row in self.breakdown:
            prev = before.pop(str(row["id"]), {})
            rows.append(self._period(row, prev.get("qty") or 0.0, row["qty"]))
        for prev in before.values():
            rows.append(self._period(prev, prev["qty"], 0.0, removed=True))
        rows = [r for r in rows if not float_is_zero(r["period"], 4)]
        # Lo anterior se envió sin desglose (o con otro): la diferencia, aparte,
        # para que las líneas sumen lo de este periodo.
        gap = self.qty_period - sum(r["period"] for r in rows)
        if not float_is_zero(gap, 4):
            rows.append(
                {
                    "label": _("Ajuste con lo enviado antes"),
                    "dims": dict.fromkeys(DIMS, ""),
                    "percent": "",
                    "previous": None,
                    "origin": None,
                    "period": gap,
                    "note": "",
                }
            )
        return rows

    @api.model
    def _period(self, row, previous, origin, removed=False):
        label = " · ".join(filter(None, [row.get("zone"), row.get("name")])) or "-"
        return {
            "label": label + (" (quitada)" if removed else ""),
            "dims": {key: _num(row[key]) if row.get(key) else "" for key in DIMS},
            "percent": _num(row.get("percent") or 0),
            "previous": previous,
            "origin": origin,
            "period": origin - previous,
            "note": row.get("note") or "",
        }

    @api.model
    def _num(self, value):
        """Para el PDF: 13.5 → «13,5»; vacío si no hay cifra."""
        return "" if value is None else _num(value)

    @api.depends("breakdown", "breakdown_previous")
    def _compute_breakdown_text(self):
        for line in self:
            line.breakdown_text = (
                "\n".join(
                    "%s: %s%s"
                    % (
                        r["label"],
                        _num(r["period"]),
                        " (%s)" % r["note"] if r["note"] else "",
                    )
                    for r in line._breakdown_rows()
                )
                or False
            )
