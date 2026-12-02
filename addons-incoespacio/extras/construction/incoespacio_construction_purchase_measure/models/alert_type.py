from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import _, fields, models

# Día del mes en que se mide con los proveedores.
MEASURE_DAY = 25


def _period_start(today):
    """El último día 25: desde ahí cuenta la medición «de este mes»."""
    start = date(today.year, today.month, MEASURE_DAY)
    return start if today >= start else start - relativedelta(months=1)


class AssistantAlertType(models.Model):
    _inherit = "assistant.alert.type"

    def _collect_purchase_unmeasured(self):
        """Compras de obra sin medir desde el último 25, al jefe de la obra.
        Solo a partir del día 25 y hasta que se mide; lo terminado no avisa."""
        self.ensure_one()
        today = self.env["assistant.alert"]._madrid_today()
        start = _period_start(today)
        domain = [
            ("order_id.state", "in", ("purchase", "done")),
            ("order_id.project_id", "!=", False),
            ("display_type", "=", False),
            "|",
            ("measure_last_date", "=", False),
            ("measure_last_date", "<", start),
        ]
        if self.since_date:
            domain.append(("order_id.date_approve", ">=", self.since_date))
        lines = self.env["purchase.order.line"].search(domain)
        lines = lines.filtered(lambda l: l.qty_received < l.product_qty)
        rows = []
        for order in lines.order_id:
            pending = lines.filtered(lambda l, o=order: l.order_id == o)
            text = _("%s · %s · %s partidas sin medir desde el %s") % (
                order.project_id.display_name,
                order.partner_id.name,
                len(pending),
                fields.Date.to_string(start),
            )
            rows.append((order, order.project_id.user_id, text, start))
        return rows
