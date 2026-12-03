from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import email_normalize


class ConstructionPurchaseMeasure(models.Model):
    _inherit = "construction.purchase.measure"

    @api.model_create_multi
    def create(self, vals_list):
        measures = super().create(vals_list)
        # sudo justificado: el jefe de obra solo lee las relaciones; cada
        # medición suya prepara la de su compra.
        Valuation = self.env["construction.purchase.valuation"].sudo()
        for measure in measures:
            Valuation._draft_for(measure.purchase_id)._add_measure(measure.sudo())
        return measures


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    valuation_email = fields.Char(
        string="Correo de las relaciones",
        tracking=True,
        help="Si el proveedor quiere las relaciones de esta obra en otro correo: "
        "se le envían a este y, además, al de su ficha.",
    )

    @api.constrains("valuation_email")
    def _check_valuation_email(self):
        for order in self.filtered("valuation_email"):
            if not email_normalize(order.valuation_email):
                raise ValidationError(
                    _("«%s» no es un correo válido.") % order.valuation_email
                )

    def _set_valuation_email(self, email):
        """Lo pide el proveedor en obra; vacío, vuelve al de su ficha."""
        self.write({"valuation_email": (email or "").strip() or False})


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    def action_send_valuations(self):
        """Desde la pantalla de mediciones: enviar las relaciones por enviar
        de las compras seleccionadas."""
        valuations = self.env["construction.purchase.valuation"].search(
            [("purchase_id", "in", self.order_id.ids), ("state", "=", "draft")]
        )
        valuations.action_send()
        sent = valuations.filtered(lambda v: v.state == "sent")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success" if sent else "warning",
                "message": _("Relaciones enviadas: %s")
                % (", ".join(sent.mapped("name")) or _("ninguna con importe")),
            },
        }
