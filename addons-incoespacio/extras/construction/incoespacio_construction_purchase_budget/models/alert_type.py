from odoo import _, fields, models


class AssistantAlertType(models.Model):
    _inherit = "assistant.alert.type"

    def _collect_partidas_sin_contratar(self):
        """Obras confirmadas con partidas sin proveedor: al jefe de la obra."""
        self.ensure_one()
        domain = [
            ("state", "=", "sale"),
            ("project_id", "!=", False),
            ("order_line.supply_missing", "=", True),
        ]
        # Sin corte saldrían todas las obras de antes de que existiera esto.
        if self.since_date:
            domain.append(("date_order", ">=", self.since_date))
        rows = []
        for order in self.env["sale.order"].search(domain):
            text = _("%s · %s partidas sin proveedor") % (
                order.project_id.display_name,
                order.supply_missing_count,
            )
            rows.append(
                (
                    order,
                    order.project_id.user_id,
                    text,
                    fields.Date.to_date(order.date_order),
                )
            )
        return rows
