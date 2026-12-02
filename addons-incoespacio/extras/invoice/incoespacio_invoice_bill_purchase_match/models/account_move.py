from odoo import _, fields, models
from odoo.tools import float_compare, format_date

_STATES = [
    ("matched", "Enlazada a su compra"),
    ("ambiguous", "Cuadra con varias compras"),
    ("unmatched", "No cuadra con nada medido"),
    ("no_purchase", "Proveedor sin compras"),
]


class AccountMove(models.Model):
    _inherit = "account.move"

    bill_purchase_state = fields.Selection(
        _STATES, string="Compra", copy=False, readonly=True, tracking=True
    )
    bill_purchase_id = fields.Many2one(
        "purchase.order",
        string="Compra de la factura",
        copy=False,
        domain="[('id', 'in', bill_purchase_candidate_ids)]",
    )
    bill_valuation_id = fields.Many2one(
        "construction.purchase.valuation",
        string="Relación valorada",
        copy=False,
        readonly=True,
    )
    bill_purchase_candidate_ids = fields.Many2many(
        "purchase.order", string="Compras posibles", copy=False, readonly=True
    )

    # -- Cuándo se busca -----------------------------------------------------

    def _apply_ai_extracted_data(self, data, force=False):
        result = super()._apply_ai_extracted_data(data, force=force)
        if result is not False and self.move_type == "in_invoice":
            self._bill_purchase_match(data)
        return result

    def write(self, vals):
        res = super().write(vals)
        # Facturación elige la compra cuando cuadra con varias.
        if vals.get("bill_purchase_id") and not self.env.context.get("bill_check_skip"):
            for move in self:
                move._bill_purchase_link(move.bill_purchase_id)
                move._bill_check_run()
        return res

    def action_bill_purchase_match(self):
        for move in self.filtered(lambda m: m.move_type == "in_invoice"):
            move._bill_purchase_match()
        return True

    def _bill_purchase_match(self, data=None):
        self.ensure_one()
        if self.state != "draft":
            return
        purchase, valuation, candidates, state = self._bill_find_purchase(data)
        self.with_context(bill_check_skip=True).write(
            {
                "bill_purchase_state": state,
                "bill_valuation_id": valuation.id,
                "bill_purchase_candidate_ids": [(6, 0, candidates.ids)],
                "bill_purchase_id": purchase.id,
            }
        )
        if purchase:
            self._bill_purchase_link(purchase)
        self._bill_check_run()

    def _bill_purchase_link(self, purchase):
        """La obra y la partida salen de la compra, no se adivinan."""
        self.ensure_one()
        fit = self._bill_fit(purchase, strict=False)
        quiet = self.with_context(bill_check_skip=True)
        vals = {"project_id": purchase.project_id.id, "bill_purchase_state": "matched"}
        if "ocr_obra_state" in self._fields:
            vals["ocr_obra_state"] = "confirmed"
        quiet.write(vals)
        for line, pline in fit.items():
            line.with_context(bill_check_skip=True).write(
                {
                    "purchase_line_id": pline.id,
                    "construction_line_id": pline.construction_line_id.id,
                }
            )

    # -- Comprobaciones y aprobación ------------------------------------------

    def _bill_first_in_obra(self):
        # Con compra, ser la primera factura de la obra es lo esperado.
        return not self.bill_purchase_id and super()._bill_first_in_obra()

    def _bill_check_reasons(self):
        reasons = super()._bill_check_reasons()
        if self.move_type != "in_invoice":
            return reasons
        if self.bill_purchase_state == "unmatched":
            reasons.append(
                _(
                    "No hay nada medido sin facturar a este proveedor que cuadre con esta factura."
                )
            )
        elif self.bill_purchase_state == "ambiguous":
            reasons.append(
                _(
                    "Cuadra con varias compras (%s): elige la buena en «Compra de la factura»."
                )
                % ", ".join(self.bill_purchase_candidate_ids.mapped("name"))
            )
        if not self.bill_purchase_id:
            return reasons
        for line in self.invoice_line_ids.filtered(
            lambda l: l.display_type == "product"
        ):
            pline = line.purchase_line_id
            label = (line.name or "")[:50]
            if not pline:
                reasons.append(
                    _("«%s» no está en la compra: fuera de contrato.") % label
                )
                continue
            if float_compare(line.price_unit, pline.price_unit, precision_digits=2):
                reasons.append(
                    _("«%s»: precio %s, pactado %s.")
                    % (label, line.price_unit, pline.price_unit)
                )
            if (
                float_compare(
                    pline.qty_invoiced, pline.qty_received, precision_digits=4
                )
                > 0
            ):
                reasons.append(
                    _("«%s»: facturado a origen %s, medido %s.")
                    % (label, pline.qty_invoiced, pline.qty_received)
                )
        valuation = self.bill_valuation_id
        if valuation and float_compare(
            self.amount_untaxed, valuation.amount_total, precision_digits=2
        ):
            reasons.append(
                _("Factura %.2f sin IVA y la relación valorada %s es de %.2f.")
                % (self.amount_untaxed, valuation.name, valuation.amount_total)
            )
        return reasons

    def _bill_check_run(self):
        res = super()._bill_check_run()
        if not self.env.context.get("bill_check_skip"):
            self._bill_auto_approve()
        return res

    def _bill_auto_approve(self):
        """Si cuadra con lo medido, el visto bueno ya lo dio el jefe de obra al
        medir: se aprueba sola, a su nombre."""
        approved = super()._bill_auto_approve()
        for move in self.filtered(
            lambda m: (
                m.move_type == "in_invoice"
                and m.bill_review_state == "pending"
                and m.bill_purchase_id
                and not m.bill_check_reasons
            )
        ):
            measures = move.invoice_line_ids.purchase_line_id.measure_ids
            last = measures.sorted(lambda m: (m.date, m.id))[-1:]
            note = _("Cuadra con lo medido el %s") % format_date(self.env, last.date)
            if move.bill_valuation_id:
                note += _(" (relación valorada %s)") % move.bill_valuation_id.name
            move._bill_review_set("approved", note, user=last.user_id)
            approved |= move
        return approved

    def action_post(self):
        res = super().action_post()
        for move in self.filtered("bill_valuation_id"):
            valuation = move.bill_valuation_id.sudo()
            if not float_compare(
                move.amount_untaxed, valuation.amount_total, precision_digits=2
            ):
                valuation.state = "invoiced"
        return res
