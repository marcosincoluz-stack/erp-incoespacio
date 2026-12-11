from odoo import _, api, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare

from .measure_item import uom_kind


class Project(models.Model):
    _inherit = "project.project"

    @api.model
    def measure_app_lines(self, project_id):
        """Además: qué medidas pide cada partida y su desglose actual."""
        data = super().measure_app_lines(project_id)
        PLine = self.env["purchase.order.line"]
        for group in data["groups"]:
            for row in group["lines"]:
                pline = PLine.browse(row["id"])
                row["kind"] = uom_kind(pline.product_uom)
                row["items"] = [item._as_row() for item in pline.measure_item_ids]
        return data

    @api.model
    def measure_app_save(
        self, project_id, values, note=False, photo=False, name=False, breakdown=False
    ):
        """breakdown: {línea de compra: [filas]}. El total de una línea con
        desglose lo calcula el servidor, no el móvil."""
        project = self.browse(project_id)
        project._measure_app_check()
        values = dict(values or {})
        PLine = self.env["purchase.order.line"]
        for key, rows in (breakdown or {}).items():
            pline = PLine.browse(int(key))
            if pline.order_id.project_id != project:
                raise AccessError(_("Esa partida no es de esta obra."))
            total = pline._measure_breakdown_set(rows)
            if rows:
                values[key] = total
        changed = [
            key
            for key, qty in values.items()
            if float_compare(
                float(qty), PLine.browse(int(key)).qty_received, precision_digits=6
            )
        ]
        if breakdown and not changed:
            # Solo se han tocado zonas o notas: nada que medir ni enviar.
            return {"message": _("Desglose guardado."), "kind": "success"}
        return super().measure_app_save(project_id, values, note, photo, name)
