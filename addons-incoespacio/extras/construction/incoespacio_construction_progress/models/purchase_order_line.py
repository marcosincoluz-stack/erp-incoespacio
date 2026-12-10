from odoo import api, fields, models
from odoo.tools import float_round

_PCT = (16, 0)


def _pct(part, whole):
    """% entero, redondeado como en Medir hoy (Math.round, mitad hacia arriba)."""
    return float_round(part / whole * 100, precision_digits=0) if whole else 0.0


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    progress_measured_pct = fields.Float(
        string="Medido", compute="_compute_progress", digits=_PCT
    )
    progress_invoiced_pct = fields.Float(
        string="Facturado", compute="_compute_progress", digits=_PCT
    )
    progress_cert_pct = fields.Float(
        string="Certificado",
        compute="_compute_progress",
        digits=_PCT,
        help="Lo certificado al cliente de la partida (última certificación "
        "aprobada), sobre lo presupuestado.",
    )
    progress_qty_invoiced = fields.Float(
        string="Cant. facturada",
        compute="_compute_progress",
        digits="Product Unit of Measure",
    )
    amount_measured = fields.Monetary(
        string="Medido €", compute="_compute_progress", currency_field="currency_id"
    )
    progress_alert = fields.Selection(
        [
            ("over_invoiced", "Facturado más de lo medido"),
            ("uncertified", "Medido sin certificar al cliente"),
        ],
        string="Aviso",
        compute="_compute_progress",
    )

    @api.depends("qty_received", "qty_invoiced", "product_qty", "price_unit")
    def _compute_progress(self):
        cert_qty = self.construction_line_id.order_id._progress_cert_qty()
        for line in self:
            contracted = line.product_qty
            # Solo lo publicado: un borrador o una rechazada no es facturado.
            invoiced = line._qty_billed() if line.id else 0.0
            sol = line.construction_line_id
            line.progress_qty_invoiced = invoiced
            line.amount_measured = line.qty_received * line.price_unit
            line.progress_measured_pct = _pct(line.qty_received, contracted)
            line.progress_invoiced_pct = _pct(invoiced, contracted)
            line.progress_cert_pct = _pct(
                cert_qty.get(sol.id, 0.0), sol.product_uom_qty
            )
            if invoiced > line.qty_received + 1e-6:
                line.progress_alert = "over_invoiced"
            elif line.progress_measured_pct > line.progress_cert_pct + 0.5:
                line.progress_alert = "uncertified"
            else:
                line.progress_alert = False
