from odoo import _, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare, float_round


class ConstructionShareMixin(models.AbstractModel):
    _name = "construction.share.mixin"
    _description = "Parte de un cliente en la obra"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    partner_id = fields.Many2one(
        "res.partner",
        string="Cliente",
        required=True,
        context={"res_partner_search_mode": "customer"},
    )
    percent = fields.Float(string="%", digits=(5, 2), required=True)

    def _check_share_set(self, principal):
        """Reparto válido: sin repetidos, con el cliente principal y sumando 100."""
        if not self:
            return
        if len(self.partner_id) != len(self):
            raise ValidationError(
                _("Un cliente no puede aparecer dos veces en el reparto.")
            )
        if principal and principal not in self.partner_id:
            raise ValidationError(
                _("El cliente principal (%s) tiene que estar en el reparto.")
                % principal.display_name
            )
        if any(share.percent <= 0 for share in self):
            raise ValidationError(
                _("Cada cliente del reparto necesita un % mayor que 0.")
            )
        total = sum(self.mapped("percent"))
        if float_compare(total, 100.0, precision_digits=2):
            raise ValidationError(
                _("Los %% del reparto suman %s y tienen que sumar 100.")
                % round(total, 2)
            )

    def _split_equally(self):
        """Mismo % para todos; el último se queda el resto para sumar 100."""
        if not self:
            return
        each = float_round(100.0 / len(self), precision_digits=2)
        for share in self[:-1]:
            share.percent = each
        self[-1].percent = float_round(
            100.0 - each * (len(self) - 1), precision_digits=2
        )


class ConstructionClientShare(models.Model):
    _name = "construction.client.share"
    _inherit = "construction.share.mixin"
    _description = "Reparto del presupuesto entre clientes"

    order_id = fields.Many2one(
        "sale.order", required=True, ondelete="cascade", index=True
    )
    currency_id = fields.Many2one(related="order_id.currency_id")

    def _report_amounts(self, base, tax):
        """Su parte de unos importes del PDF de presupuesto, redondeada."""
        self.ensure_one()
        rnd = self.currency_id.round
        rate = self.percent / 100.0
        share_base, share_tax = rnd(base * rate), rnd(tax * rate)
        return {"base": share_base, "tax": share_tax, "total": share_base + share_tax}

    def action_print_pdf(self):
        self.ensure_one()
        return (
            self.env.ref("sale.action_report_saleorder")
            .with_context(report_share_id=self.id)
            .report_action(self.order_id)
        )


class ConstructionCertificationShare(models.Model):
    _name = "construction.certification.share"
    _inherit = "construction.share.mixin"
    _description = "Reparto de una certificación entre clientes"

    certification_id = fields.Many2one(
        "construction.certification", required=True, ondelete="cascade", index=True
    )
    currency_id = fields.Many2one(related="certification_id.currency_id")
    invoice_id = fields.Many2one(
        "account.move", string="Factura", readonly=True, copy=False
    )
    amount_untaxed = fields.Monetary(string="Base", compute="_compute_amounts")
    amount_retention = fields.Monetary(string="Retención", compute="_compute_amounts")
    amount_tax = fields.Monetary(string="IVA", compute="_compute_amounts")
    amount_total = fields.Monetary(
        string="Total a percibir", compute="_compute_amounts"
    )

    def _compute_amounts(self):
        for share in self:
            part = share.certification_id._split_by_share().get(share, {})
            share.amount_untaxed = part.get("untaxed", 0.0)
            share.amount_retention = part.get("retention", 0.0)
            share.amount_tax = part.get("tax", 0.0)
            share.amount_total = part.get("total", 0.0)

    def action_print_pdf(self):
        self.ensure_one()
        return (
            self.env.ref(
                "incoespacio_construction_certification.action_report_construction_certification"
            )
            .with_context(report_share_id=self.id)
            .report_action(self.certification_id)
        )
