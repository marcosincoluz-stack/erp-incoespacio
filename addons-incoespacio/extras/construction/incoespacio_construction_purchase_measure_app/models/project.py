from odoo import _, api, models
from odoo.exceptions import AccessError

from odoo.addons.incoespacio_construction_purchase_measure.models.alert_type import (
    _period_start,
)


class Project(models.Model):
    _inherit = "project.project"

    @api.model
    def measure_app_projects(self):
        """Las obras del jefe con algo contratado sin terminar: primero lo
        que falta por medir, luego lo sin empezar y al final lo ya medido."""
        projects = self.search(
            [("user_id", "=", self.env.uid), ("measure_open", "=", True)]
        )
        lines = projects._measure_open_lines()
        rows = []
        for project in projects:
            mine = lines.filtered(lambda l, p=project: l.order_id.project_id == p)
            if project.measure_pending_count:
                state = "pending"
            elif not mine.filtered("measure_last_date"):
                state = "new"
            else:
                state = "done"
            rows.append(
                {
                    "id": project.id,
                    "name": project.name,
                    "suppliers": project.measure_supplier_count,
                    "pending": project.measure_pending_count,
                    "state": state,
                }
            )
        order = {"pending": 0, "new": 1, "done": 2}
        return sorted(rows, key=lambda r: (order[r["state"]], r["name"]))

    def _measure_app_check(self):
        """Solo el responsable de la obra (o compras) mide en ella."""
        self.ensure_one()
        if self.user_id != self.env.user and not self.env.user.has_group(
            "purchase.group_purchase_user"
        ):
            raise AccessError(_("Solo el responsable de la obra puede medirla."))

    @api.model
    def measure_app_lines(self, project_id):
        """Las partidas por medir, en un bloque por proveedor y en el orden
        del presupuesto."""
        project = self.browse(project_id)
        project._measure_app_check()
        start = _period_start(self.env["assistant.alert"]._madrid_today())
        # Las terminadas este periodo siguen, al final, para poder corregir
        # un «Terminada» puesto por error.
        finished = project._measure_finished_lines(start)
        plines = (project._measure_open_lines() | finished).sorted(
            lambda l: (l.partner_id.name or "", l in finished, l.sequence, l.id)
        )
        groups = {}
        for pline in plines:
            group = groups.setdefault(
                pline.partner_id.id,
                {
                    "id": pline.partner_id.id,
                    "name": pline.partner_id.name,
                    "email": pline.partner_id.email or "",
                    "site_email": pline.order_id.valuation_email or "",
                    "lines": [],
                },
            )
            group["lines"].append(
                {
                    "id": pline.id,
                    "chapter": pline.supply_chapter or "",
                    "name": (pline.name or "").splitlines()[0],
                    "uom": pline.product_uom.name,
                    "contracted": pline.product_qty,
                    "previous": pline.qty_received,
                    "invoiced": pline._qty_billed(),
                    "price": pline.price_unit,
                    "done": bool(
                        pline.measure_last_date and pline.measure_last_date >= start
                    ),
                    "finished": pline in finished,
                }
            )
        for group in groups.values():
            group["done"] = all(line["done"] for line in group["lines"])
            group["done_count"] = sum(line["done"] for line in group["lines"])
        return {"name": project.name, "groups": list(groups.values())}

    @api.model
    def measure_app_set_email(self, project_id, partner_id, email):
        """El proveedor pide en obra otro correo: vale para sus compras de
        esta obra (la ficha no se toca). Vacío, vuelve al de la ficha."""
        project = self.browse(project_id)
        project._measure_app_check()
        orders = project._measure_open_lines().order_id.filtered(
            lambda o: o.partner_id.id == partner_id
        )
        # sudo justificado: el jefe de obra solo lee las compras; cambia el
        # correo de las de su obra, ya comprobada.
        orders.sudo()._set_valuation_email(email)
        return orders[:1].valuation_email or ""

    @api.model
    def measure_app_save(self, project_id, values, note=False, photo=False, name=False):
        """Guarda lo medido ({línea de compra: a origen}) por el mismo camino
        que el asistente: mismas reglas, foto y envío de relaciones."""
        project = self.browse(project_id)
        project._measure_app_check()
        Wizard = self.env["construction.purchase.measure.wizard"]
        wizard = Wizard._for_project(project, finished=True)
        wizard.write({"note": note, "photo": photo, "photo_name": name})
        for line in wizard.line_ids:
            qty = values.get(str(line.purchase_line_id.id))
            if qty is not None:
                line.qty_origin = float(qty)
        message, kind = wizard._save_and_report()
        return {"message": message, "kind": kind}
