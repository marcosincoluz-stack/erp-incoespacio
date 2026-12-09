from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    certification_share_id = fields.Many2one(
        "construction.certification.share",
        string="Parte de la certificación",
        copy=False,
        index="btree_not_null",
        ondelete="set null",
    )

    def _compute_invoice_certification_id(self):
        res = super()._compute_invoice_certification_id()
        for move in self:
            if not move.invoice_certification_id and move.certification_share_id:
                move.invoice_certification_id = (
                    move.certification_share_id.certification_id
                )
        return res
