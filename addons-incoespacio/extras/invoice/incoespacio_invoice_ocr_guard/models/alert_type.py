from odoo import models


class AssistantAlertType(models.Model):
    _inherit = "assistant.alert.type"

    def _collect_ocr_review(self):
        self.ensure_one()
        moves = self.env["account.move"].search(
            [("ocr_review_needed", "=", True), ("state", "!=", "cancel")]
        )
        rows = []
        for move in moves:
            first = (move.ocr_review_reason or "").split("\n")[0]
            label = move.ref or move.name or ""
            text = "%s · %s · %s" % (label, move.partner_id.display_name or "", first)
            rows.append((move, move.create_uid, text, None))
        return rows
