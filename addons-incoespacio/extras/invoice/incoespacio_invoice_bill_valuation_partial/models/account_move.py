from odoo import _, models

from odoo.addons.incoespacio_invoice_bill_purchase_match.models.purchase_match import (
    _AMOUNT_PARAM,
    _AMOUNT_TOLERANCE,
)


class AccountMove(models.Model):
    _inherit = "account.move"

    def _bill_valuation_others(self, valuation):
        """Las otras facturas que cobran la relación (publicadas o en borrador)."""
        return self.search(
            [
                ("bill_valuation_id", "=", valuation.id),
                ("state", "!=", "cancel"),
                ("bill_review_state", "!=", "rejected"),
                ("id", "!=", self._origin.id or 0),
            ]
        )

    def _bill_valuation_completes(self, valuation):
        """Esta factura cobra justo lo que faltaba de la relación."""
        others = valuation and self._bill_valuation_others(valuation)
        return bool(others) and self._bill_amount_close(
            self.amount_untaxed + sum(others.mapped("amount_untaxed")),
            valuation.amount_total,
        )

    def _bill_valuation_fits(self, valuation):
        return super()._bill_valuation_fits(
            valuation
        ) or self._bill_valuation_completes(valuation)

    def _bill_valuation_reasons(self):
        reasons = super()._bill_valuation_reasons()
        valuation = self.bill_valuation_id
        if valuation and self._bill_valuation_completes(valuation):
            # La otra factura cobró solo una parte: esta es el resto.
            taken = (
                _("La relación valorada %s ya la cobra %s.") % (valuation.name, "")
            )[:-2]
            reasons = [r for r in reasons if not r.startswith(taken)]
        return reasons

    def _bill_repeated_lines(self):
        lines = super()._bill_repeated_lines()
        valuation = self.bill_valuation_id
        if valuation and self._bill_valuation_completes(valuation):
            # Las dos mitades llevan la misma línea: no es un copia y pega.
            others = self._bill_valuation_others(valuation)
            lines = lines.filtered(
                lambda l: l.bill_repeat_line_id.move_id not in others
            )
        return lines

    def action_post(self):
        res = super().action_post()
        # Una factura a cuenta aprobada por el jefe no da la relación por cobrada:
        # solo cuando lo publicado llega a su importe.
        margin = self._bill_param(_AMOUNT_PARAM, _AMOUNT_TOLERANCE)
        for valuation in self.bill_valuation_id.filtered(
            lambda v: v.state == "invoiced"
        ):
            posted = self.search(
                [
                    ("bill_valuation_id", "=", valuation.id),
                    ("state", "=", "posted"),
                    ("bill_review_state", "!=", "rejected"),
                ]
            )
            if sum(posted.mapped("amount_untaxed")) < valuation.amount_total - margin:
                valuation.sudo().state = "sent"
        return res
