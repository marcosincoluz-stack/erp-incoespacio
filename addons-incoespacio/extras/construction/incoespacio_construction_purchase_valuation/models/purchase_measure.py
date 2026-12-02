from odoo import _, api, models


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
