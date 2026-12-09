from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round


class ConstructionCertification(models.Model):
    _inherit = "construction.certification"

    share_ids = fields.One2many(
        "construction.certification.share",
        "certification_id",
        string="Reparto entre clientes",
        copy=True,
    )
    share_invoice_ids = fields.Many2many(
        "account.move", string="Facturas", compute="_compute_share_invoice_ids"
    )
    share_invoice_count = fields.Integer(compute="_compute_share_invoice_ids")

    @api.depends("invoice_id", "share_ids.invoice_id")
    def _compute_share_invoice_ids(self):
        for cert in self:
            moves = cert.share_ids.invoice_id | cert.invoice_id
            cert.share_invoice_ids = moves
            cert.share_invoice_count = len(moves)

    @api.constrains("share_ids", "order_id")
    def _check_share_ids(self):
        for cert in self:
            cert.share_ids._check_share_set(cert.partner_id)

    def _is_shared(self):
        self.ensure_one()
        return len(self.share_ids) > 1

    # -- Reparto: una sola cuenta para facturas, importes y PDF -------------

    def _split_by_share(self):
        """{parte: {"qty": {línea: cantidad}, "retention", "untaxed", "tax", "total"}}.

        Se reparte la cantidad, no el precio: así lo facturado contra cada línea
        del presupuesto suma qty_period. La última parte se queda el resto.
        """
        self.ensure_one()
        shares = self.share_ids
        if not shares:
            return {}
        prec = self.env["decimal.precision"].precision_get("Product Unit of Measure")
        rnd = self.currency_id.round if self.currency_id else (lambda amount: amount)
        last = shares[-1]
        res = {share: {"qty": {}} for share in shares}
        lines = self.line_ids.filtered(lambda l: not l.display_type and l.qty_period)
        for line in lines:
            left = line.qty_period
            for share in shares:
                qty = left if share == last else line.qty_period * share.percent / 100.0
                qty = float_round(qty, precision_digits=prec)
                res[share]["qty"][line] = qty
                left -= qty
        left = self.amount_retention
        for share in shares:
            ret = rnd(
                left if share == last else self.amount_retention * share.percent / 100.0
            )
            left -= ret
            untaxed = tax = 0.0
            for line, qty in res[share]["qty"].items():
                amount = rnd(qty * line.price_unit)
                untaxed += amount
                if line.tax_ids and amount:
                    taxes = line.tax_ids.compute_all(
                        amount, currency=self.currency_id, partner=share.partner_id
                    )
                    tax += sum(t["amount"] for t in taxes["taxes"])
            res[share].update(
                retention=ret,
                untaxed=rnd(untaxed),
                tax=rnd(tax),
                total=rnd(untaxed - ret + tax),
            )
        return res

    # -- Facturar ----------------------------------------------------------

    def _check_invoiceable(self):
        if self.share_ids.invoice_id:
            raise UserError(_("Esta certificación ya tiene facturas de su reparto."))
        self.share_ids._check_share_set(self.partner_id)
        return super()._check_invoiceable()

    def _share_invoice_vals(self, share, part):
        analytic = self.project_id and getattr(self.project_id, "account_id", False)
        distribution = {str(analytic.id): 100} if analytic else False
        lines = []
        for line, qty in part["qty"].items():
            if not qty:
                continue
            sol = line.sale_order_line_id
            vals = {
                "name": f"[{line.code or ''}] {line.name} (Cert. {self.number}: "
                f"{qty:.2f} {line.product_uom_id.name or ''}, {share.percent:g} %)",
                "quantity": qty,
                "price_unit": line.price_unit,
                "tax_ids": [(6, 0, line.tax_ids.ids)],
                "product_uom_id": line.product_uom_id.id or False,
            }
            if sol.product_id:
                vals["product_id"] = sol.product_id.id
            if sol:
                vals["sale_line_ids"] = [(4, sol.id)]
            if distribution:
                vals["analytic_distribution"] = distribution
            lines.append((0, 0, vals))
        if part["retention"]:
            account = self._get_or_create_retention_account(self.company_id)
            vals = {
                "name": f"Retención de garantía ({self.retention_rate}%) "
                f"s/ base {part['untaxed']:.2f} €",
                "quantity": 1,
                "price_unit": -part["retention"],
                "account_id": account.id,
                "tax_ids": False,
            }
            if distribution:
                vals["analytic_distribution"] = distribution
            lines.append((0, 0, vals))
        return {
            "move_type": "out_invoice",
            "partner_id": share.partner_id.id,
            "invoice_date": self.date,
            "ref": f"Certificación Nº {self.number} - {self.order_id.name} — "
            f"participación {share.percent:g} %",
            "invoice_origin": f"{self.name} ({self.order_id.name})",
            "project_id": self.project_id.id or False,
            "company_id": self.company_id.id,
            "currency_id": self.currency_id.id,
            "certification_share_id": share.id,
            "invoice_line_ids": lines,
        }

    def action_create_invoice(self):
        self.ensure_one()
        if not self._is_shared():
            return super().action_create_invoice()
        self._lock_certification()
        if self.state != "confirmed":
            raise UserError(
                _("Solo se pueden facturar certificaciones en estado 'Aprobada'.")
            )
        self._check_invoiceable()
        split = self._split_by_share()
        Move = self.env["account.move"].with_context(default_move_type="out_invoice")
        moves = Move.browse()
        for share in self.share_ids:
            move = Move.create(self._share_invoice_vals(share, split[share]))
            share.invoice_id = move
            moves |= move
        self.write({"invoice_id": moves[:1].id, "state": "invoiced"})
        return self.action_view_invoice()

    def action_view_invoice(self):
        self.ensure_one()
        if self.share_invoice_count <= 1:
            return super().action_view_invoice()
        return {
            "name": _("Facturas"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "tree,form",
            "domain": [("id", "in", self.share_invoice_ids.ids)],
        }

    def _check_share_invoices_cancelled(self, message):
        live = self.share_ids.invoice_id.filtered(lambda m: m.state != "cancel")
        if live:
            raise UserError(message)

    def action_draft(self):
        self._check_share_invoices_cancelled(
            _("No puede volver a borrador: hay facturas del reparto sin cancelar.")
        )
        return super().action_draft()

    def action_cancel(self):
        self._check_share_invoices_cancelled(
            _("No puede cancelar: hay facturas del reparto sin cancelar.")
        )
        return super().action_cancel()

    # -- PDF ---------------------------------------------------------------

    def _report_shares(self):
        """Una copia del PDF por cliente; [False] sin reparto (PDF de siempre)."""
        self.ensure_one()
        shares = self.share_ids if self._is_shared() else self.share_ids.browse()
        only = self.env.context.get("report_share_id")
        if only:
            shares = shares.filtered(lambda s: s.id == only)
        return shares or [False]
