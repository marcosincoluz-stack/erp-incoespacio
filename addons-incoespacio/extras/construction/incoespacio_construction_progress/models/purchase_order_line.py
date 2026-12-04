from odoo import api, fields, models

_PCT = (16, 1)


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

    def _progress_invoiced_qty(self):
        """Lo facturado: por línea enlazada o por relación valorada facturada
        (factura de una línea sin enlazar), lo que sea mayor."""
        self.ensure_one()
        valued = self.env["construction.purchase.valuation.line"].search(
            [
                ("purchase_line_id", "=", self.id),
                ("valuation_id.state", "=", "invoiced"),
            ]
        )
        return max([self.qty_invoiced] + valued.mapped("qty_origin"))

    @api.depends("qty_received", "qty_invoiced", "product_qty", "price_unit")
    def _compute_progress(self):
        cert_qty = self.construction_line_id.order_id._progress_cert_qty()
        for line in self:
            contracted = line.product_qty
            invoiced = line._progress_invoiced_qty() if line.id else 0.0
            sol = line.construction_line_id
            line.progress_qty_invoiced = invoiced
            line.amount_measured = line.qty_received * line.price_unit
            line.progress_measured_pct = (
                line.qty_received / contracted * 100 if contracted else 0.0
            )
            line.progress_invoiced_pct = (
                invoiced / contracted * 100 if contracted else 0.0
            )
            line.progress_cert_pct = (
                cert_qty.get(sol.id, 0.0) / sol.product_uom_qty * 100
                if sol.product_uom_qty
                else 0.0
            )
            if invoiced > line.qty_received + 1e-6:
                line.progress_alert = "over_invoiced"
            elif line.progress_measured_pct > line.progress_cert_pct + 0.5:
                line.progress_alert = "uncertified"
            else:
                line.progress_alert = False
