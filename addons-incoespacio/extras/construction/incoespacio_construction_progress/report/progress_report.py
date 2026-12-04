from odoo import fields, models, tools


class ConstructionProgressReport(models.Model):
    """Lo medido a proveedores, lo que han facturado (a coste) y lo
    certificado al cliente (a venta), por fecha: la evolución de una obra."""

    _name = "construction.progress.report"
    _description = "Evolución de obra"
    _auto = False
    _order = "date"
    # Para que Odoo guarde lo pendiente de estas tablas antes de leer la vista.
    _depends = {
        "construction.purchase.measure": ["date", "qty_period", "project_id"],
        "purchase.order.line": ["price_unit"],
        "account.move": ["state", "move_type", "invoice_date", "project_id"],
        "account.move.line": ["price_subtotal", "display_type", "move_id"],
        "construction.certification": ["state", "date", "amount_period_untaxed"],
        "sale.order": ["project_id"],
    }

    date = fields.Date(string="Fecha", readonly=True)
    order_id = fields.Many2one("sale.order", string="Presupuesto", readonly=True)
    project_id = fields.Many2one("project.project", string="Obra", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Proveedor", readonly=True)
    kind = fields.Selection(
        [
            ("measured", "Medido a proveedores"),
            ("invoiced", "Facturado por proveedores"),
            ("certified", "Certificado al cliente"),
        ],
        string="Concepto",
        readonly=True,
    )
    amount = fields.Float(string="Importe", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            """
            CREATE OR REPLACE VIEW %s AS (
            SELECT row_number() OVER (ORDER BY t.date, t.kind) AS id, t.*
              FROM (
                SELECT m.date, so.id AS order_id, m.project_id, m.partner_id,
                       'measured' AS kind, m.qty_period * pol.price_unit AS amount
                  FROM construction_purchase_measure m
                  JOIN purchase_order_line pol ON pol.id = m.purchase_line_id
                  JOIN sale_order so ON so.project_id = m.project_id
                UNION ALL
                SELECT am.invoice_date, so.id, am.project_id,
                       am.commercial_partner_id, 'invoiced',
                       CASE WHEN am.move_type = 'in_refund'
                            THEN -aml.price_subtotal ELSE aml.price_subtotal END
                  FROM account_move_line aml
                  JOIN account_move am ON am.id = aml.move_id
                  JOIN sale_order so ON so.project_id = am.project_id
                 WHERE am.state = 'posted'
                   AND am.move_type IN ('in_invoice', 'in_refund')
                   AND aml.display_type = 'product'
                UNION ALL
                SELECT c.date, c.order_id, c.project_id, NULL, 'certified',
                       c.amount_period_untaxed
                  FROM construction_certification c
                 WHERE c.state IN ('confirmed', 'invoiced')
              ) t
            )
            """
            % self._table
        )
