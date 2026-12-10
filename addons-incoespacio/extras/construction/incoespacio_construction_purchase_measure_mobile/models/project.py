from odoo import fields, models

from odoo.addons.incoespacio_construction_purchase_measure.models.alert_type import (
    _period_start,
)


class Project(models.Model):
    _inherit = "project.project"

    measure_supplier_count = fields.Integer(
        string="Proveedores por medir", compute="_compute_measure_status"
    )
    measure_pending_count = fields.Integer(
        string="Sin medir este mes", compute="_compute_measure_status"
    )
    measure_done_period = fields.Boolean(
        string="Medida este mes",
        compute="_compute_measure_status",
        search="_search_measure_done_period",
    )
    measure_open = fields.Boolean(
        compute="_compute_measure_status", search="_search_measure_open"
    )

    def _measure_open_lines(self):
        """Partidas contratadas y sin terminar de estas obras. sudo: solo se
        cuenta para pintar las tarjetas; lo que se mide pasa por sus permisos."""
        return (
            self.env["purchase.order.line"]
            .sudo()
            .search(
                [
                    ("order_id.project_id", "in", self.ids),
                    ("order_id.state", "in", ("purchase", "done")),
                    ("display_type", "=", False),
                ]
            )
            .filtered(lambda l: l.qty_received < l.product_qty)
        )

    def _measure_finished_lines(self, start=None):
        """Partidas terminadas en este periodo. sudo, como _measure_open_lines:
        solo se pintan; lo que se mide pasa por los permisos del jefe."""
        if start is None:
            start = _period_start(self.env["assistant.alert"]._madrid_today())
        return (
            self.env["purchase.order.line"]
            .sudo()
            .search(
                [
                    ("order_id.project_id", "in", self.ids),
                    ("order_id.state", "in", ("purchase", "done")),
                    ("display_type", "=", False),
                    ("measure_last_date", ">=", start),
                ]
            )
            .filtered(lambda l: l.qty_received >= l.product_qty)
        )

    def _compute_measure_status(self):
        start = _period_start(self.env["assistant.alert"]._madrid_today())
        lines = self._measure_open_lines()
        for project in self:
            mine = lines.filtered(lambda l, p=project: l.order_id.project_id == p)
            # Solo lo ya empezado y no vuelto a medir desde el último 25: un
            # proveedor que aún no ha empezado no deja la obra en amarillo.
            late = mine.filtered(
                lambda l: l.measure_last_date and l.measure_last_date < start
            )
            project.measure_supplier_count = len(mine.order_id)
            project.measure_pending_count = len(late.order_id)
            project.measure_open = bool(mine)
            project.measure_done_period = bool(mine) and not late

    def _search_measure_open(self, operator, value):
        ids = self.search([])._measure_open_lines().order_id.project_id.ids
        wanted = (operator == "=") == bool(value)
        return [("id", "in" if wanted else "not in", ids)]

    def _search_measure_done_period(self, operator, value):
        projects = self.search([("measure_open", "=", True)])
        done = projects.filtered("measure_done_period").ids
        wanted = (operator == "=") == bool(value)
        return [("id", "in" if wanted else "not in", done)]
