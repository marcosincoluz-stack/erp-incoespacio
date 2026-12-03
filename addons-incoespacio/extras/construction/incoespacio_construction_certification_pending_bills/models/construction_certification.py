from odoo import api, fields, models, _


class ConstructionCertification(models.Model):
    _inherit = "construction.certification"

    pending_bill_ids = fields.Many2many(
        "account.move",
        compute="_compute_pending_bills",
        string="Facturas sin certificar",
    )
    pending_bill_count = fields.Integer(compute="_compute_pending_bills")
    pending_bill_amount = fields.Monetary(
        compute="_compute_pending_bills",
        currency_field="currency_id",
        string="Importe sin certificar",
    )
    coverable_bill_count = fields.Integer(compute="_compute_coverable")
    last_confirmed_cert_id = fields.Many2one(
        "construction.certification", compute="_compute_coverable"
    )
    order_fully_certified = fields.Boolean(compute="_compute_coverable")

    def _pending_bill_domain(self):
        self.ensure_one()
        if not self.project_id or not self.date:
            return [("id", "=", False)]
        return [
            ("project_id", "=", self.project_id.id),
            ("company_id", "=", self.company_id.id),
            ("move_type", "in", ("in_invoice", "in_refund")),
            ("state", "=", "posted"),
            ("certification_id", "=", False),
            ("invoice_date", "<=", self.date),
        ]

    @api.depends("project_id", "date", "state")
    def _compute_pending_bills(self):
        Move = self.env["account.move"]
        for cert in self:
            bills = (
                Move.search(cert._pending_bill_domain())
                if cert.project_id and cert.date
                else Move
            )
            amount = sum(
                bill.amount_untaxed
                if bill.move_type == "in_invoice"
                else -bill.amount_untaxed
                for bill in bills
            )
            cert.pending_bill_ids = bills
            cert.pending_bill_count = len(bills)
            cert.pending_bill_amount = amount

    @api.depends("project_id", "date", "state")
    def _compute_coverable(self):
        for cert in self:
            cert.last_confirmed_cert_id = cert._last_confirmed_cert()
            cert.order_fully_certified = cert._order_fully_certified()
            cert.coverable_bill_count = len(cert._coverable_bills())

    def _last_confirmed_cert(self):
        """La última certificación aprobada de la obra, sin contar esta."""
        self.ensure_one()
        return self.search(
            [
                ("order_id", "=", self.order_id.id),
                ("state", "in", ("confirmed", "invoiced")),
                ("id", "!=", self._origin.id or 0),
            ],
            order="number desc",
            limit=1,
        )

    def _order_fully_certified(self):
        last = self._last_confirmed_cert()
        lines = last.line_ids.filtered(lambda l: not l.display_type)
        return bool(lines) and all(l.qty_origin >= l.qty_budget for l in lines)

    def _coverable_bills(self, late=True):
        """Facturas pendientes que ya cubre la última certificación aprobada.

        - Obra certificada entera: las imputadas a partida. No queda nada que
          medir. Con la obra a medias no: una factura a una partida ya
          certificada suele ser una partida mal puesta (lo avisa el asistente).
        - Si late, también las fechadas antes de esa certificación.
        """
        self.ensure_one()
        last = self._last_confirmed_cert()
        if not last:
            return self.env["account.move"]
        full = self._order_fully_certified()

        def covered(bill):
            if late and bill.invoice_date and bill.invoice_date < last.date:
                return True
            lines = bill.invoice_line_ids.filtered(
                lambda l: l.display_type == "product"
            )
            return full and bool(lines) and all(l.construction_line_id for l in lines)

        return self.pending_bill_ids.filtered(covered)

    def _cover(self, bills):
        # sudo: quien certifica (jefe de obra, ventas) solo lee las facturas;
        # aquí solo se apunta en qué certificación quedan cubiertas.
        bills.sudo().write({"certification_id": self.id})

    def _uncover(self):
        bills = (
            self.env["account.move"]
            .sudo()
            .search([("certification_id", "in", self.ids)])
        )
        bills.write({"certification_id": False})

    def action_cover_bills(self, late=True):
        """Pasa a la última certificación aprobada las facturas que ya cubre."""
        for cert in self:
            bills, last = cert._coverable_bills(late), cert._last_confirmed_cert()
            if not bills:
                continue
            last._cover(bills)
            cert.invalidate_recordset()
            last.message_post(
                body=_("Facturas llegadas después de certificar, ya cubiertas: %s")
                % ", ".join(bills.mapped("name"))
            )
        return True

    @api.model_create_multi
    def create(self, vals_list):
        # Al abrir una certificación de una obra ya certificada entera, sus
        # facturas no vuelven a pedir medir. Las tardías las decide el jefe de obra.
        certs = super().create(vals_list)
        certs.filtered(lambda c: c.state == "draft").action_cover_bills(late=False)
        return certs

    def action_confirm(self):
        self.ensure_one()
        bills = self.env["account.move"].sudo().search(self._pending_bill_domain())
        res = super().action_confirm()
        if bills:
            self._cover(bills)
            self.message_post(
                body=_("Facturas de proveedor cubiertas: %s")
                % ", ".join(bills.mapped("name"))
            )
        return res

    def action_draft(self):
        res = super().action_draft()
        self._uncover()
        return res

    def action_cancel(self):
        res = super().action_cancel()
        self._uncover()
        return res

    def action_view_pending_bills(self):
        self.ensure_one()
        return {
            "name": _("Facturas sin certificar"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "tree,form",
            "domain": self._pending_bill_domain(),
        }
