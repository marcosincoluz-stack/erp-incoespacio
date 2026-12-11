from odoo import _, fields, models
from odoo.tools import float_compare, float_is_zero, float_repr

GEOM = ("length", "width", "height")


def _num(value):
    return float_repr(value or 0.0, 2).rstrip("0").rstrip(".").replace(".", ",")


class ConstructionCertification(models.Model):
    _inherit = "construction.certification"

    def action_fill_from_measures(self):
        """Antes que el total: las partidas medidas por zonas traen sus líneas
        (lo que han avanzado desde la certificación anterior)."""
        self.ensure_one()
        if self.state == "draft":
            for line in self._lines_to_fill().filtered(
                lambda l: not l.bc3_cert_measures
            ):
                line._fill_from_breakdown()
        return super().action_fill_from_measures()


class ConstructionCertificationLine(models.Model):
    _inherit = "construction.certification.line"

    measure_items_origin = fields.Json(
        string="Desglose certificado",
        copy=False,
        help="Las líneas medidas en obra, a origen, con las que se rellenó: la "
        "certificación siguiente solo trae lo que han avanzado desde aquí.",
    )

    def _fill_from_breakdown(self):
        self.ensure_one()
        measure = self._supplier_best_measure()
        if not measure.breakdown:
            return False
        current = {str(row["id"]): row for row in measure.breakdown}
        previous = self._previous_items_origin()
        if previous is None and not float_is_zero(self.qty_previous, 4):
            # Lo anterior se certificó sin desglose: no se sabe qué línea iba
            # por dónde. Va el total, y desde aquí ya por líneas.
            self.measure_items_origin = current
            return False
        previous = previous or {}
        rows = [r for r in self._period_rows(current, previous) if r]
        done = sum(r["partial"] for r in rows)
        gap = measure.qty_origin - self.qty_previous - done
        if not float_is_zero(gap, 4):
            rows.append(
                {
                    "comment": _("Ajuste con lo ya certificado"),
                    "units": gap,
                    "partial": gap,
                }
            )
        self.write({"bc3_cert_measures": rows, "measure_items_origin": current})
        return True

    def _previous_items_origin(self):
        """El desglose de la última certificación anterior no cancelada de
        esta partida, o None si se certificó sin él."""
        number = self.certification_id.number or 0
        previous = self.search(
            [
                ("sale_order_line_id", "=", self.sale_order_line_id.id),
                ("certification_id.order_id", "=", self.certification_id.order_id.id),
                ("certification_id.state", "!=", "cancel"),
                ("certification_id.number", "<", number),
                ("id", "!=", self.id),
            ]
        ).sorted(lambda l: (l.certification_id.number, l.id))
        if not previous or not previous[-1].measure_items_origin:
            return None if previous else {}
        return previous[-1].measure_items_origin

    def _period_rows(self, current, previous):
        for key, row in current.items():
            yield self._period_row(row, previous.get(key))
        for key, row in previous.items():
            if key not in current:
                qty = -(row.get("qty") or 0.0)
                yield {
                    "comment": self._comment(row) + _(" (quitada)"),
                    "units": qty,
                    "partial": qty,
                }

    def _period_row(self, row, prev):
        delta = (row.get("qty") or 0.0) - ((prev or {}).get("qty") or 0.0)
        if float_is_zero(delta, 4):
            return None
        pct = row.get("percent") or 0.0
        prev_pct = (prev or {}).get("percent") or 0.0
        comment = self._comment(row)
        if prev and float_compare(prev_pct, pct, 2):
            comment += " (%s %% → %s %%)" % (_num(prev_pct), _num(pct))
        elif not prev and float_compare(pct, 100.0, 2):
            comment += " (%s %%)" % _num(pct)
        same = not prev or all(prev.get(k) == row.get(k) for k in ("units",) + GEOM)
        geom = {k: row[k] for k in GEOM if row.get(k)}
        if geom and same:
            # El % va en N: N × Largo × Ancho × Alto da justo lo avanzado.
            units = (
                (row.get("units") or 1.0) * (pct - (prev_pct if prev else 0.0)) / 100
            )
            return dict(geom, comment=comment, units=units, partial=delta)
        return {"comment": comment, "units": delta, "partial": delta}

    def _comment(self, row):
        return " · ".join(filter(None, [row.get("zone"), row.get("name")])) or "-"
