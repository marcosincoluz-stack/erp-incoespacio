from odoo import _, fields, models
from odoo.tools import formatLang


class AssistantAlertType(models.Model):
    _inherit = "assistant.alert.type"

    def _collect_bill_review_pending(self):
        """Facturas que esperan el visto bueno: al jefe de su obra."""
        self.ensure_one()
        moves = self.env["account.move"].search(
            [
                ("move_type", "=", "in_invoice"),
                ("bill_review_state", "=", "pending"),
                ("state", "!=", "cancel"),
                ("amount_total", "!=", 0),
            ]
        )
        return [
            (move, move.bill_reviewer_id, self._bill_review_text(move), self._day(move))
            for move in moves
        ]

    def _collect_bill_rejected(self):
        """Rechazadas sin pagar: facturación reclama al proveedor."""
        self.ensure_one()
        moves = self.env["account.move"].search(
            [
                ("move_type", "=", "in_invoice"),
                ("bill_review_state", "=", "rejected"),
                ("state", "!=", "cancel"),
                ("payment_state", "=", "not_paid"),
            ]
        )
        empty = self.env["res.users"]
        return [
            (
                move,
                empty,
                "%s · %s"
                % (
                    self._bill_review_text(move),
                    move.bill_review_note or _("rechazada"),
                ),
                self._day(move),
            )
            for move in moves
        ]

    def _bill_review_text(self, move):
        amount = formatLang(self.env, move.amount_total, currency_obj=move.currency_id)
        bits = [move.ref or move.name, move.partner_id.name or "", amount]
        if move.project_id:
            bits.append(move.project_id.display_name)
        return " · ".join(bit for bit in bits if bit)

    def _day(self, move):
        return fields.Date.to_date(move.create_date)
