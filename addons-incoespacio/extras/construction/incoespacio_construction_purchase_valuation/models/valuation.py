from email.utils import formataddr

from odoo import _, api, fields, models
from odoo.exceptions import UserError

PURCHASER = "purchase.group_purchase_user"


class PurchaseValuation(models.Model):
    """Relación valorada: lo medido a un proveedor desde la última que se le
    envió, con su importe. El proveedor factura exactamente esto, citando la
    referencia (RV/2026/0001), y así la factura se reconoce sola."""

    _name = "construction.purchase.valuation"
    _inherit = ["mail.thread"]
    _description = "Relación valorada a proveedor"
    # El jefe de obra solo lee la relación (de sus obras) y aun así la reenvía.
    _mail_post_access = "read"
    _order = "date desc, id desc"

    name = fields.Char(string="Referencia", default="/", readonly=True, copy=False)
    purchase_id = fields.Many2one(
        "purchase.order", string="Compra", required=True, ondelete="cascade", index=True
    )
    partner_id = fields.Many2one(
        related="purchase_id.partner_id", store=True, string="Proveedor"
    )
    project_id = fields.Many2one(
        related="purchase_id.project_id", store=True, string="Obra"
    )
    currency_id = fields.Many2one(related="purchase_id.currency_id")
    company_id = fields.Many2one(related="purchase_id.company_id")
    date = fields.Date(string="Fecha", default=fields.Date.context_today, required=True)
    state = fields.Selection(
        [("draft", "Por enviar"), ("sent", "Enviada"), ("invoiced", "Facturada")],
        string="Estado",
        default="draft",
        required=True,
        tracking=True,
    )
    line_ids = fields.One2many(
        "construction.purchase.valuation.line", "valuation_id", string="Partidas"
    )
    measure_ids = fields.One2many(
        "construction.purchase.measure", "valuation_id", string="Mediciones"
    )
    amount_total = fields.Monetary(
        string="Importe a facturar", compute="_compute_amount_total", store=True
    )
    reply_mailbox = fields.Char(
        string="Respuestas a", compute="_compute_reply_mailbox", compute_sudo=True
    )

    def _compute_reply_mailbox(self):
        """El proveedor contesta con su factura: al buzón que lee el OCR (el
        servidor entrante de facturas), no al correo general de la empresa."""
        server = "fetchmail.server" in self.env and self.env["fetchmail.server"].search(
            [("state", "=", "done"), ("object_id.model", "=", "account.move")], limit=1
        )
        mailbox = server and "@" in (server.user or "") and server.user
        for valuation in self:
            valuation.reply_mailbox = mailbox or False

    def _notify_get_reply_to(self, default=None):
        res = super()._notify_get_reply_to(default=default)
        for valuation in self.filtered("reply_mailbox"):
            name = valuation.company_id.name or ""
            res[valuation.id] = formataddr((name, valuation.reply_mailbox))
        return res

    @api.depends("line_ids.amount")
    def _compute_amount_total(self):
        for valuation in self:
            valuation.amount_total = sum(valuation.line_ids.mapped("amount"))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code(
                        "construction.purchase.valuation"
                    )
                    or "/"
                )
        return super().create(vals_list)

    @api.model
    def _draft_for(self, purchase):
        return self.search(
            [("purchase_id", "=", purchase.id), ("state", "=", "draft")], limit=1
        ) or self.create({"purchase_id": purchase.id})

    def _add_measure(self, measure):
        """Lleva una medición a la relación por enviar de su compra."""
        self.ensure_one()
        pline = measure.purchase_line_id
        line = self.line_ids.filtered(lambda l: l.purchase_line_id == pline)
        if not line:
            sent = self.env["construction.purchase.valuation.line"].search(
                [
                    ("purchase_line_id", "=", pline.id),
                    ("valuation_id.state", "!=", "draft"),
                ],
                order="id desc",
                limit=1,
            )
            line = line.create(
                {
                    "valuation_id": self.id,
                    "purchase_line_id": pline.id,
                    "qty_previous": sent.qty_origin,
                }
            )
        line.write({"qty_origin": measure.qty_origin, "price_unit": pline.price_unit})
        self.date = measure.date

    def action_send(self):
        """Envía la relación al proveedor por correo, con el PDF."""
        user = self.env.user
        template = self.env.ref(
            "incoespacio_construction_purchase_valuation.mail_template_valuation"
        )
        todo = self.filtered(lambda v: v.state == "draft" and v.amount_total)
        no_mail = todo.filtered(lambda v: not v._mail_ok())
        if no_mail:
            raise UserError(
                _("Falta el correo de: %s. Ponlo en su ficha y vuelve a enviar.")
                % ", ".join(no_mail.mapped("partner_id.name"))
            )
        for valuation in todo:
            if user != valuation.project_id.user_id and not user.has_group(PURCHASER):
                raise UserError(
                    _("La relación %s la envía el jefe de la obra.") % valuation.name
                )
            # sudo justificado: el jefe de obra solo lee la relación; se envía
            # una vez comprobado que es su obra.
            valuation = valuation.sudo()
            # Queda en el chatter: a quién, qué texto y el PDF.
            valuation.message_post_with_source(
                template, message_type="comment", subtype_xmlid="mail.mt_comment"
            )
            valuation.state = "sent"
            valuation.purchase_id.message_post(
                body=_("Relación valorada %s enviada al proveedor: %s.")
                % (valuation.name, valuation._amount_text()),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def _mail_ok(self):
        self.ensure_one()
        return bool(self.partner_id.email or self.purchase_id.valuation_email)

    def action_resend(self):
        """Reenviar (otro correo, otro destinatario): la ventana de correo de
        Odoo con la plantilla y el PDF. Puede quien ve la relación."""
        self.ensure_one()
        self.check_access_rule("read")
        template = self.env.ref(
            "incoespacio_construction_purchase_valuation.mail_template_valuation"
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Reenviar %s") % self.name,
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_model": self._name,
                "default_res_ids": self.ids,
                "default_template_id": template.id,
                "default_composition_mode": "comment",
            },
        }

    def _report_lines(self):
        """Lo medido este periodo, en el orden del presupuesto."""
        self.ensure_one()
        return self.line_ids.filtered("qty_period").sorted(
            lambda l: (l.purchase_line_id.sequence, l.id)
        )

    def _amount_text(self):
        self.ensure_one()
        return "%.2f %s" % (self.amount_total, self.currency_id.symbol or "")


class PurchaseValuationLine(models.Model):
    _name = "construction.purchase.valuation.line"
    _description = "Partida de una relación valorada"
    _order = "valuation_id, id"

    valuation_id = fields.Many2one(
        "construction.purchase.valuation", required=True, ondelete="cascade", index=True
    )
    purchase_line_id = fields.Many2one(
        "purchase.order.line", string="Partida", required=True, ondelete="cascade"
    )
    name = fields.Text(related="purchase_line_id.name", string="Concepto")
    chapter = fields.Char(related="purchase_line_id.supply_chapter", string="Capítulo")
    product_uom = fields.Many2one(related="purchase_line_id.product_uom", string="Ud.")
    currency_id = fields.Many2one(related="valuation_id.currency_id")
    qty_previous = fields.Float(string="Medido antes", digits="Product Unit of Measure")
    qty_origin = fields.Float(string="A origen", digits="Product Unit of Measure")
    qty_period = fields.Float(
        string="Este periodo",
        digits="Product Unit of Measure",
        compute="_compute_amount",
        store=True,
    )
    price_unit = fields.Float(string="Precio pactado", digits="Product Price")
    amount = fields.Monetary(string="Importe", compute="_compute_amount", store=True)

    @api.depends("qty_origin", "qty_previous", "price_unit")
    def _compute_amount(self):
        for line in self:
            line.qty_period = line.qty_origin - line.qty_previous
            line.amount = line.qty_period * line.price_unit
