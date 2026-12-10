from odoo import _, api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    supply_partidas = fields.Char(
        string="Partidas",
        compute="_compute_supply_partidas",
        help="Las partidas del presupuesto que se contratan en esta compra.",
    )

    def button_cancel(self):
        """Cancelada ya no es el contrato: sus partidas vuelven al presupuesto."""
        res = super().button_cancel()
        supplies = self.env["construction.supply"].search(
            [("purchase_line_id", "in", self.order_line.ids)]
        )
        supplies.purchase_line_id = False
        return res

    @api.depends(
        "order_line.name", "order_line.sequence", "order_line.construction_line_id"
    )
    def _compute_supply_partidas(self):
        for order in self:
            names = [
                (line.name or "").splitlines()[0][:60]
                for line in order.order_line.sorted(lambda l: (l.sequence, l.id))
                if line.construction_line_id
            ]
            text = "; ".join(names[:3])
            if len(names) > 3:
                text += _(" y %s más") % (len(names) - 3)
            order.supply_partidas = text


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    supply_chapter = fields.Char(
        string="Capítulo",
        compute="_compute_supply_chapter",
        help="Capítulo y subcapítulo del presupuesto de la obra.",
    )

    @api.depends("construction_line_id")
    def _compute_supply_chapter(self):
        trees = {}
        for line in self:
            # sudo justificado: solo se lee el árbol de capítulos del
            # presupuesto; quien mide o factura puede no tener Ventas.
            sol = line.construction_line_id.sudo()
            order = sol.order_id
            if order.id not in trees:
                trees[order.id] = order._supply_chapters() if order else {}
            line.supply_chapter = " › ".join(
                section.name for section in trees[order.id].get(sol.id, [])
            )
