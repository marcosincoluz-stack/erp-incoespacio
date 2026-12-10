from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

PURCHASER = "purchase.group_purchase_user"


class ConstructionPurchaseMeasure(models.Model):
    """Lo medido a origen en obra de una línea de compra, con fecha y autor.

    Es el historial: cada medición deja un registro y pone ese «medido» como
    lo recibido de la línea de compra, que es lo que el proveedor puede facturar.
    """

    _name = "construction.purchase.measure"
    _description = "Medición de proveedor en obra"
    _order = "date desc, id desc"

    purchase_line_id = fields.Many2one(
        "purchase.order.line",
        string="Partida contratada",
        required=True,
        ondelete="cascade",
        index=True,
    )
    purchase_id = fields.Many2one(
        related="purchase_line_id.order_id", store=True, string="Compra"
    )
    partner_id = fields.Many2one(
        related="purchase_line_id.partner_id", store=True, string="Proveedor"
    )
    project_id = fields.Many2one(
        related="purchase_line_id.order_id.project_id", store=True, string="Obra"
    )
    product_uom = fields.Many2one(related="purchase_line_id.product_uom")
    date = fields.Date(string="Fecha", required=True, default=fields.Date.context_today)
    qty_origin = fields.Float(
        string="Medido a origen", digits="Product Unit of Measure", required=True
    )
    qty_previous = fields.Float(
        string="Medido antes", digits="Product Unit of Measure", readonly=True
    )
    qty_period = fields.Float(
        string="Medido ahora",
        digits="Product Unit of Measure",
        compute="_compute_qty_period",
        store=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Medido por",
        default=lambda self: self.env.user,
        readonly=True,
    )
    note = fields.Char(string="Nota")
    over_contract = fields.Boolean(
        string="Más de lo contratado",
        readonly=True,
        help="Se midió más de lo contratado en la compra: dato para el jefe de "
        "obra y compras (ampliar la compra o revisar la medición).",
    )

    @api.depends("qty_origin", "qty_previous")
    def _compute_qty_period(self):
        for measure in self:
            measure.qty_period = measure.qty_origin - measure.qty_previous

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            line = self.env["purchase.order.line"].browse(vals["purchase_line_id"])
            line._measure_check(vals.get("qty_origin", 0.0), vals.get("note"))
            vals["qty_previous"] = line.qty_received
            vals["user_id"] = self.env.uid
        measures = super().create(vals_list)
        for measure in measures:
            # sudo justificado: el jefe de obra solo lee la compra; lo medido
            # se apunta en ella una vez comprobado que es su obra.
            measure.purchase_line_id.sudo().qty_received = measure.qty_origin
        return measures

    def write(self, vals):
        if vals.keys() - {"note"}:
            raise UserError(
                _("Una medición no se cambia: apunta otra con la cantidad buena.")
            )
        return super().write(vals)


class PurchaseOrderLineMeasure(models.Model):
    _inherit = "purchase.order.line"

    def _measure_check(self, qty_origin, note):
        """Quién puede medir y qué: la compra confirmada de una obra suya."""
        self.ensure_one()
        user = self.env.user
        order = self.order_id
        if order.state not in ("purchase", "done"):
            raise UserError(
                _("La compra %s no está confirmada: confírmala antes de medir.")
                % order.name
            )
        if not order.project_id:
            raise UserError(_("La compra %s no es de ninguna obra.") % order.name)
        if user != order.project_id.user_id and not user.has_group(PURCHASER):
            raise UserError(
                _("Mide %s, el jefe de la obra %s.")
                % (order.project_id.user_id.name or "", order.project_id.display_name)
            )
        rounding = self.product_uom.rounding or 0.0001
        if float_compare(qty_origin, 0.0, precision_rounding=rounding) < 0:
            raise UserError(_("Lo medido no puede ser negativo."))
        billed = self._qty_billed()
        if (
            float_compare(qty_origin, billed, precision_rounding=rounding) < 0
            and not note
        ):
            raise UserError(
                _(
                    "«%s»: el proveedor ya ha facturado %s y estás midiendo %s. "
                    "Si es correcto, apunta la medición con una nota explicándolo."
                )
                % (self.name, billed, qty_origin)
            )
