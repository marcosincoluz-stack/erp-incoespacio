from markupsafe import Markup

from odoo import _, models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _bill_purchase_link(self, purchase):
        """La compra se busca entre las fichas con el mismo CIF: si el OCR
        eligió otra, se pagaría a la ficha equivocada. Pasa a la de la compra,
        sin tocar los impuestos que leyó el OCR."""
        supplier = purchase.partner_id
        if (
            self.state == "draft"
            and supplier.commercial_partner_id != self.commercial_partner_id
        ):
            old = self.partner_id
            taxes = {line: line.tax_ids for line in self.invoice_line_ids}
            quiet = self.with_context(bill_check_skip=True)
            quiet.partner_id = supplier
            for line, tax_ids in taxes.items():
                line.with_context(bill_check_skip=True).tax_ids = tax_ids
            self.message_post(
                body=Markup("<p>%s</p>")
                % _(
                    "Proveedor cambiado de «%(old)s» a «%(new)s»: es la ficha de "
                    "la compra %(purchase)s, con el mismo CIF."
                )
                % {"old": old.name, "new": supplier.name, "purchase": purchase.name},
                subtype_xmlid="mail.mt_note",
            )
        return super()._bill_purchase_link(purchase)
