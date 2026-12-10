from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import email_normalize


class ConstructionPurchaseMeasure(models.Model):
    _inherit = "construction.purchase.measure"

    valuation_id = fields.Many2one(
        "construction.purchase.valuation",
        string="Relación valorada",
        ondelete="set null",
        index=True,
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        # sudo justificado: el jefe de obra solo lee las relaciones; cada
        # medición suya prepara la de su compra.
        Valuation = self.env["construction.purchase.valuation"].sudo()
        Line = self.env["purchase.order.line"].sudo()
        for vals in vals_list:
            purchase = Line.browse(vals["purchase_line_id"]).order_id
            vals["valuation_id"] = Valuation._draft_for(purchase).id
        measures = super().create(vals_list)
        for measure in measures.sudo():
            measure.valuation_id._add_measure(measure)
        return measures


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    valuation_email = fields.Char(
        string="Correo de las relaciones",
        tracking=True,
        help="Si el proveedor quiere las relaciones de esta obra en otro correo: "
        "se le envían a este y, además, al de su ficha.",
    )
    valuation_ids = fields.One2many(
        "construction.purchase.valuation", "purchase_id", string="Relaciones valoradas"
    )
    valuation_count = fields.Integer(compute="_compute_valuation_count")

    def _compute_valuation_count(self):
        for order in self:
            order.valuation_count = len(order.valuation_ids)

    def action_open_valuations(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "incoespacio_construction_purchase_valuation.action_valuation"
        )
        action.update(domain=[("purchase_id", "=", self.id)], context={"create": 0})
        return action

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

    def _qty_billed(self):
        """También lo cobrado por relación valorada (factura de una sola línea
        sin enlazar a la compra): a origen de la última, lo que sea mayor.
        sudo: solo se lee una cantidad."""
        valued = (
            self.env["construction.purchase.valuation.line"]
            .sudo()
            .search(
                [
                    ("purchase_line_id", "=", self.id),
                    ("valuation_id.state", "=", "invoiced"),
                ]
            )
            .mapped("qty_origin")
        )
        return max([super()._qty_billed()] + valued)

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
