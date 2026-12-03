from itertools import groupby

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    supply_ids = fields.One2many(
        "construction.supply", "sale_line_id", string="Proveedores"
    )
    # El caso normal, un proveedor por partida, se rellena en la propia línea.
    supply_partner_id = fields.Many2one(
        "res.partner",
        string="Proveedor",
        compute="_compute_supply_one",
        inverse="_inverse_supply_one",
    )
    supply_price = fields.Float(
        string="Precio pactado",
        digits="Product Price",
        compute="_compute_supply_price",
        inverse="_inverse_supply_one",
    )
    supply_count = fields.Integer(compute="_compute_supply_one")
    supply_amount = fields.Monetary(
        string="Contratado", compute="_compute_supply_totals", store=True
    )
    supply_over_target = fields.Boolean(
        string="Contratado por encima del objetivo",
        compute="_compute_supply_totals",
        store=True,
    )
    supply_missing = fields.Boolean(
        string="Sin contratar", compute="_compute_supply_totals", store=True
    )

    @api.depends("supply_ids.partner_id")
    def _compute_supply_one(self):
        for line in self:
            supplies = line.supply_ids
            one = supplies if len(supplies) == 1 else supplies.browse()
            line.supply_count = len(supplies)
            line.supply_partner_id = one.partner_id

    # Aparte del proveedor: al escribir un campo, Odoo no recalcula los que
    # comparten su compute, y el precio llegaría vacío al inverse.
    @api.depends("supply_ids.price_agreed", "price_planned")
    def _compute_supply_price(self):
        for line in self:
            one = line.supply_ids if len(line.supply_ids) == 1 else False
            line.supply_price = one.price_agreed if one else line.price_planned

    @api.depends("supply_ids.amount", "amount_planned", "display_type")
    def _compute_supply_totals(self):
        for line in self:
            amount = sum(line.supply_ids.mapped("amount"))
            line.supply_amount = amount
            line.supply_over_target = bool(line.amount_planned) and (
                float_compare(amount, line.amount_planned, precision_digits=2) > 0
            )
            line.supply_missing = not line.display_type and not line.supply_ids

    def _inverse_supply_one(self):
        Supply = self.env["construction.supply"]
        for line in self.filtered(lambda l: not l.display_type):
            supplies = line.supply_ids
            if len(supplies) > 1:
                raise UserError(
                    _(
                        "La partida «%s» tiene varios proveedores: cámbialos con "
                        "el botón «Varios proveedores»."
                    )
                    % line.name
                )
            if not line.supply_partner_id:
                supplies.unlink()
                continue
            if not supplies:
                Supply.create(
                    {
                        "sale_line_id": line.id,
                        "partner_id": line.supply_partner_id.id,
                        "price_agreed": line.supply_price,
                        "product_qty": line.qty_planned,
                        "product_uom": line.product_uom.id,
                    }
                )
                continue
            changed = {}
            if supplies.partner_id != line.supply_partner_id:
                changed["partner_id"] = line.supply_partner_id.id
            if float_compare(supplies.price_agreed, line.supply_price, 6):
                changed["price_agreed"] = line.supply_price
            if changed:
                supplies.write(changed)

    def action_open_supplies(self):
        self.ensure_one()
        return {
            "name": _("Proveedores de «%s»") % (self.name or "")[:60],
            "type": "ir.actions.act_window",
            "res_model": "construction.supply",
            "view_mode": "tree",
            "domain": [("sale_line_id", "=", self.id)],
            "context": {"default_sale_line_id": self.id},
            "target": "new",
        }


class SaleOrder(models.Model):
    _inherit = "sale.order"

    supply_missing_count = fields.Integer(
        string="Partidas sin proveedor", compute="_compute_supply_counts"
    )
    supply_pending_count = fields.Integer(compute="_compute_supply_counts")
    supply_purchase_count = fields.Integer(
        string="Compras", compute="_compute_supply_purchase_count"
    )

    def _supply_purchases(self):
        self.ensure_one()
        if not self.project_id:
            return self.env["purchase.order"]
        return self.env["purchase.order"].search(
            [("project_id", "=", self.project_id.id)]
        )

    def _compute_supply_purchase_count(self):
        # Sin acceso a Compras, el botón no sale (no da error).
        allowed = self.env["purchase.order"].check_access_rights(
            "read", raise_exception=False
        )
        for order in self:
            order.supply_purchase_count = (
                len(order._supply_purchases()) if allowed else 0
            )

    def _supply_purchases_action(self, purchases):
        tree = self.env.ref(
            "incoespacio_construction_purchase_budget.purchase_order_tree_obra"
        )
        return {
            "name": _("Compras de %s") % (self.project_id.display_name or self.name),
            "type": "ir.actions.act_window",
            "res_model": "purchase.order",
            "view_mode": "tree,form",
            "views": [(tree.id, "tree"), (False, "form")],
            "domain": [("id", "in", purchases.ids)],
            "context": {"create": False},
        }

    def action_open_supply_purchases(self):
        self.ensure_one()
        return self._supply_purchases_action(self._supply_purchases())

    @api.depends("order_line.supply_missing", "order_line.supply_ids.purchase_line_id")
    def _compute_supply_counts(self):
        for order in self:
            lines = order.order_line
            order.supply_missing_count = len(lines.filtered("supply_missing"))
            order.supply_pending_count = len(
                lines.supply_ids.filtered(lambda s: not s.purchase_line_id)
            )

    def _supply_chapters(self):
        """{id de partida: [capítulo, subcapítulo…]} siguiendo el árbol del BC3."""
        self.ensure_one()
        chapters, path = {}, []
        for line in self.order_line.sorted(lambda l: (l.sequence, l.id)):
            if line.display_type == "line_section":
                path = path[: line.bc3_level or 0] + [line]
            elif not line.display_type:
                chapters[line.id] = path
        return chapters

    def _supply_add_sections(self, purchase, chapters):
        """Pone en la compra los capítulos de sus partidas, en el orden del
        presupuesto, para que el proveedor vea el mismo árbol."""
        done = purchase.order_line.filtered(lambda l: l.display_type == "line_section")
        have = set(done.mapped("name"))
        sections = self.env["sale.order.line"]
        for pline in purchase.order_line.filtered("construction_line_id"):
            for section in chapters.get(pline.construction_line_id.id, []):
                sections |= section
        for section in sections.filtered(lambda s: s.name not in have):
            self.env["purchase.order.line"].create(
                {
                    "order_id": purchase.id,
                    "display_type": "line_section",
                    "name": section.name,
                    "sequence": section.sequence,
                    "product_qty": 0,
                }
            )

    def action_create_supply_purchases(self):
        """Una compra por proveedor con sus partidas. Repetible: solo añade lo
        nuevo, y si el proveedor ya tiene una compra en borrador de la obra,
        lo añade a esa."""
        self.ensure_one()
        if self.state != "sale":
            raise UserError(_("Confirma la obra antes de crear las compras."))
        todo = self.order_line.supply_ids.filtered(lambda s: not s.purchase_line_id)
        if not todo:
            raise UserError(
                _(
                    "No hay partidas nuevas con proveedor. Pon el proveedor en las partidas."
                )
            )
        Purchase = self.env["purchase.order"]
        orders = Purchase
        chapters = self._supply_chapters()
        for partner, group in groupby(
            todo.sorted("partner_id"), key=lambda s: s.partner_id
        ):
            order = Purchase.search(
                [
                    ("partner_id", "=", partner.id),
                    ("project_id", "=", self.project_id.id),
                    ("state", "=", "draft"),
                ],
                limit=1,
            ) or Purchase.create(
                {
                    "partner_id": partner.id,
                    "project_id": self.project_id.id,
                    "origin": self.name,
                }
            )
            for supply in group:
                line = self.env["purchase.order.line"].create(
                    supply._purchase_line_vals(order)
                )
                supply.purchase_line_id = line
            self._supply_add_sections(order, chapters)
            orders |= order
        self.message_post(
            body=_("Compras creadas o ampliadas: %s") % ", ".join(orders.mapped("name"))
        )
        return self._supply_purchases_action(orders)
