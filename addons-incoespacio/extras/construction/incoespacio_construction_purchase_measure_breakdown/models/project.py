from odoo import _, api, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare


class Project(models.Model):
    _inherit = "project.project"

    @api.model
    def measure_app_lines(self, project_id):
        """Además: el desglose actual de cada partida."""
        data = super().measure_app_lines(project_id)
        PLine = self.env["purchase.order.line"]
        for group in data["groups"]:
            for row in group["lines"]:
                pline = PLine.browse(row["id"])
                row["items"] = [item._as_row() for item in pline.measure_item_ids]
        return data

    def _measure_app_pline(self, key):
        """La línea de compra, solo si es de esta obra."""
        pline = self.env["purchase.order.line"].browse(int(key))
        if pline.order_id.project_id != self:
            raise AccessError(_("Esa partida no es de esta obra."))
        return pline

    @api.model
    def measure_app_save_breakdown(self, project_id, breakdown):
        """Guardado automático mientras se mide: solo el desglose, sin medir ni
        enviar nada al proveedor (eso es «Enviar»). Devuelve el id de cada
        fila nueva por su clave en el móvil, para no crearla dos veces."""
        project = self.browse(project_id)
        project._measure_app_check()
        ids = {}
        for key, rows in breakdown.items():
            items = project._measure_app_pline(key)._measure_breakdown_set(rows)
            ids.update(
                {
                    row["key"]: item.id
                    for row, item in zip(rows, items)
                    if row.get("key")
                }
            )
        return ids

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
            items = project._measure_app_pline(key)._measure_breakdown_set(rows)
            if rows:
                values[key] = sum(items.mapped("qty"))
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
