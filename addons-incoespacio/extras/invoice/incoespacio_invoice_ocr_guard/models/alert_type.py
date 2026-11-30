from odoo import models


class AssistantAlertType(models.Model):
    _inherit = "assistant.alert.type"

    def _collect_ocr_review(self):
        """Las facturas del OCR que hay que mirar a mano: con texto sospechoso
        y, si está el OCR por correo, las que dejó en «Pendiente de revisar»
        (IVA o total que no cuadran, PDF duplicado…), que no tenían aviso."""
        self.ensure_one()
        Move = self.env["account.move"]
        domain = [("ocr_suspicious", "=", True)]
        if "review" in dict(Move._fields["ocr_status"].selection):
            domain = ["|", ("ocr_status", "=", "review")] + domain
        moves = Move.search([("state", "=", "draft")] + domain)
        reasons = {}
        if "ocr_review_reason" in Move._fields:
            reasons = dict(
                Move._fields["ocr_review_reason"]._description_selection(self.env)
            )
        rows = []
        for move in moves:
            if move.ocr_suspicious:
                why = (move.ocr_suspicious_reason or "").split("\n")[0]
            else:
                why = reasons.get(move.ocr_review_reason, "") or "Pendiente de revisar"
            label = move.ref or move.name or ""
            text = "%s · %s · %s" % (label, move.partner_id.display_name or "", why)
            rows.append((move, move.create_uid, text, None))
        return rows
