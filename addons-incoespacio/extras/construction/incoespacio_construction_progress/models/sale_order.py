from odoo import _, fields, models

CERTIFIED = ("confirmed", "invoiced")


class SaleOrder(models.Model):
    _inherit = "sale.order"

    progress_line_ids = fields.Many2many(
        "purchase.order.line",
        string="Avance",
        compute="_compute_progress_line_ids",
    )

    def _compute_progress_line_ids(self):
        Line = self.env["purchase.order.line"]
        allowed = Line.check_access_rights("read", raise_exception=False)
        for order in self:
            if not allowed or not order.project_id:
                order.progress_line_ids = Line
                continue
            # Con los permisos de quien mira: el jefe, solo sus obras.
            lines = Line.search(
                [
                    ("order_id.project_id", "=", order.project_id.id),
                    ("order_id.state", "in", ("purchase", "done")),
                    ("display_type", "=", False),
                ]
            )
            order.progress_line_ids = lines.sorted(
                lambda l: (l.construction_line_id.sequence, l.sequence, l.id)
            )

    def _progress_cert_qty(self):
        """{partida: a origen de la última certificación aprobada}."""
        qty = {}
        for order in self:
            certs = order.sudo().certification_ids.filtered(
                lambda c: c.state in CERTIFIED
            )
            last = certs.sorted("number")[-1:]
            for cline in last.line_ids.filtered("sale_order_line_id"):
                qty[cline.sale_order_line_id.id] = cline.qty_origin
        return qty

    def action_open_progress_graph(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "incoespacio_construction_progress.action_progress_report"
        )
        action["name"] = _("Evolución de %s") % (
            self.project_id.display_name or self.name
        )
        action["domain"] = [("order_id", "=", self.id)]
        return action
