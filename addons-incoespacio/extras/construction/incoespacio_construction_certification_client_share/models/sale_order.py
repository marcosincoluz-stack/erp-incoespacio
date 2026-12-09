from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    client_share_ids = fields.One2many(
        "construction.client.share",
        "order_id",
        string="Clientes de la obra",
        copy=True,
    )

    @api.constrains("client_share_ids", "partner_id")
    def _check_client_share_ids(self):
        for order in self:
            order.client_share_ids._check_share_set(order.partner_id)

    @api.onchange("client_share_ids", "partner_id")
    def _onchange_client_share_ids(self):
        """El cliente principal se queda siempre con el % que falta."""
        shares, partner = self.client_share_ids, self.partner_id
        principal = shares.filtered(lambda s: s.partner_id == partner)[:1]
        others = shares - principal
        if not others or not partner:
            return
        rest = round(max(100.0 - sum(others.mapped("percent")), 0.0), 2)
        if principal:
            principal.percent = rest
        else:
            vals = {"partner_id": partner.id, "percent": rest, "sequence": 0}
            self.client_share_ids = [Command.create(vals)]

    def action_split_equally(self):
        for order in self:
            order.client_share_ids._split_equally()

    def _report_shares(self):
        """Una copia del PDF por cliente; [False] sin reparto (PDF de siempre)."""
        self.ensure_one()
        shares = self.client_share_ids
        if len(shares) < 2:
            shares = shares.browse()
        only = self.env.context.get("report_share_id")
        if only:
            shares = shares.filtered(lambda s: s.id == only)
        return shares or [False]

    def action_create_certification(self):
        action = super().action_create_certification()
        cert = self.env["construction.certification"].browse(action.get("res_id"))
        if cert and self.client_share_ids:
            cert.share_ids = [
                Command.create(
                    {
                        "sequence": share.sequence,
                        "partner_id": share.partner_id.id,
                        "percent": share.percent,
                    }
                )
                for share in self.client_share_ids
            ]
        return action

    # -- Devolución de retención por cliente ---------------------------------

    def _retention_pending_by_partner(self):
        """{cliente: retención retenida - devuelta}, según el reparto de cada certificación."""
        self.ensure_one()
        pending = {}
        for cert in self.certification_ids.filtered(lambda c: c.state == "invoiced"):
            if cert._is_shared():
                for share in cert.share_ids:
                    partner = share.partner_id
                    pending[partner] = (
                        pending.get(partner, 0.0) + share.amount_retention
                    )
            else:
                pending[self.partner_id] = (
                    pending.get(self.partner_id, 0.0) + cert.amount_retention
                )
        for inv in self.retention_return_invoice_ids.filtered(
            lambda m: m.state != "cancel"
        ):
            partner = inv.partner_id
            pending[partner] = pending.get(partner, 0.0) - inv.amount_untaxed
        rnd = self.currency_id.round
        return {p: rnd(amount) for p, amount in pending.items() if rnd(amount) > 0}

    def action_return_retention(self):
        self.ensure_one()
        if not any(c._is_shared() for c in self.certification_ids):
            return super().action_return_retention()
        if self.certification_ids.filtered(lambda c: c.state in ("draft", "confirmed")):
            raise UserError(
                _(
                    "Solo se puede devolver la retención cuando todas las "
                    "certificaciones están facturadas o canceladas."
                )
            )
        pending = self._retention_pending_by_partner()
        if not pending:
            raise UserError(_("No hay retención pendiente de devolver."))
        account = self.env[
            "construction.certification"
        ]._get_or_create_retention_account(self.company_id)
        analytic = self.project_id and getattr(self.project_id, "account_id", False)
        Move = self.env["account.move"].with_context(default_move_type="out_invoice")
        moves = Move.browse()
        for partner, amount in pending.items():
            line_vals = {
                "name": _("Devolución retención de garantía - %s") % self.name,
                "quantity": 1,
                "price_unit": amount,
                "account_id": account.id,
                "tax_ids": [(6, 0, [])],
            }
            if analytic:
                line_vals["analytic_distribution"] = {str(analytic.id): 100}
            moves |= Move.create(
                {
                    "move_type": "out_invoice",
                    "partner_id": partner.id,
                    "invoice_date": fields.Date.context_today(self),
                    "ref": _("Devolución retención - %s") % self.name,
                    "invoice_origin": self.name,
                    "company_id": self.company_id.id,
                    "currency_id": self.currency_id.id,
                    "retention_order_id": self.id,
                    "invoice_line_ids": [(0, 0, line_vals)],
                }
            )
        self.retention_return_invoice_id = moves[-1:]
        return self.action_view_retention_return()
