from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_repr


def _num(value):
    """450.0 → «450», 12.5 → «12,5»."""
    return float_repr(value, 2).rstrip("0").rstrip(".").replace(".", ",")


class MeasureWizard(models.TransientModel):
    """Medir una obra desde el móvil: todas sus partidas contratadas, por
    proveedor. Solo se mide lo que se toca."""

    _name = "construction.purchase.measure.wizard"
    _description = "Medir una obra"

    project_id = fields.Many2one("project.project", string="Obra", readonly=True)
    line_ids = fields.One2many(
        "construction.purchase.measure.wizard.line", "wizard_id", string="Partidas"
    )
    note = fields.Char(
        string="Nota",
        help="Obligatoria si mides menos de lo que el proveedor ya ha facturado.",
    )
    photo = fields.Binary(string="Foto", attachment=False)
    photo_name = fields.Char()

    @api.model
    def _for_project(self, project, finished=False):
        """finished: también lo terminado este mes, para poder corregirlo."""
        plines = project._measure_open_lines()
        if finished:
            plines |= project._measure_finished_lines()
        plines = plines.with_env(self.env)
        plines = plines.sorted(lambda l: (l.partner_id.name or "", l.sequence, l.id))
        return self.create(
            {
                "project_id": project.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "sequence": i,
                            "purchase_line_id": pline.id,
                            "qty_previous": pline.qty_received,
                            "qty_origin": pline.qty_received,
                        },
                    )
                    for i, pline in enumerate(plines)
                ],
            }
        )

    def action_save(self):
        return self._notify(*self._save_and_report())

    def _save_and_report(self):
        """Guarda, envía y devuelve (mensaje, tipo) para quien lo muestre."""
        self.ensure_one()
        return self._after_save(self._save_measures())

    def _save_measures(self):
        changed = self.line_ids.filtered(
            lambda l: float_compare(l.qty_origin, l.qty_previous, precision_digits=6)
        )
        if not changed:
            raise UserError(_("No has cambiado ninguna partida."))
        Measure = self.env["construction.purchase.measure"]
        for line in changed:
            Measure.create(
                {
                    "purchase_line_id": line.purchase_line_id.id,
                    "qty_origin": line.qty_origin,
                    "note": self.note,
                    "over_contract": line.over_contract,
                }
            )
        purchases = changed.purchase_line_id.order_id
        if self.photo:
            self._attach_photo(purchases)
        return purchases

    def _attach_photo(self, records):
        # sudo justificado: el jefe de obra solo lee las compras; la foto de su
        # medición se adjunta a las que acaba de medir.
        name = self.photo_name or _("medicion-%s.jpg") % fields.Date.context_today(self)
        for record in records.sudo():
            attachment = (
                self.env["ir.attachment"]
                .sudo()
                .create(
                    {
                        "name": name,
                        "datas": self.photo,
                        "res_model": record._name,
                        "res_id": record.id,
                    }
                )
            )
            record.message_post(
                body=_("Foto de la medición de %s.") % self.env.user.name,
                attachment_ids=attachment.ids,
                author_id=self.env.user.partner_id.id,
                subtype_xmlid="mail.mt_note",
            )

    def _after_save(self, purchases):
        """Cada proveedor medido recibe su relación valorada; si a alguno le
        falta el correo, lo medido se queda guardado y se avisa."""
        # sudo justificado: el jefe de obra solo lee las relaciones; envía las
        # de las compras que acaba de medir (action_send comprueba su obra).
        drafts = (
            self.env["construction.purchase.valuation"]
            .sudo()
            .search([("purchase_id", "in", purchases.ids), ("state", "=", "draft")])
        )
        no_mail = drafts.filtered(lambda v: not v._mail_ok())
        to_send = (drafts - no_mail).with_env(self.env)
        to_send.action_send()
        sent = to_send.filtered(lambda v: v.state == "sent")
        if self.photo:
            self._attach_photo(sent)
        message = _("Medición guardada.")
        if sent:
            message += " " + _("Relación enviada a: %s.") % ", ".join(
                sent.mapped("partner_id.name")
            )
        if no_mail:
            message += " " + _("No se ha enviado a %s: falta su correo.") % ", ".join(
                no_mail.mapped("partner_id.name")
            )
        return message, "warning" if no_mail else "success"

    def _notify(self, message, kind="success"):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": kind,
                "message": message,
                "sticky": kind != "success",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }


class MeasureWizardLine(models.TransientModel):
    _name = "construction.purchase.measure.wizard.line"
    _description = "Partida a medir"
    _order = "sequence, id"

    wizard_id = fields.Many2one(
        "construction.purchase.measure.wizard", required=True, ondelete="cascade"
    )
    sequence = fields.Integer()
    purchase_line_id = fields.Many2one(
        "purchase.order.line", string="Partida contratada", required=True, readonly=True
    )
    partner_id = fields.Many2one(
        related="purchase_line_id.partner_id", string="Proveedor"
    )
    name = fields.Text(related="purchase_line_id.name", string="Partida")
    chapter = fields.Char(related="purchase_line_id.supply_chapter", string="Capítulo")
    product_uom = fields.Many2one(related="purchase_line_id.product_uom", string="Ud.")
    product_qty = fields.Float(
        related="purchase_line_id.product_qty", string="Contratado"
    )
    qty_invoiced = fields.Float(string="Facturado", compute="_compute_qty_invoiced")
    qty_previous = fields.Float(string="Llevabas", readonly=True)
    qty_origin = fields.Float(
        string="Medido a origen", digits="Product Unit of Measure"
    )
    over_contract = fields.Boolean(compute="_compute_warning")
    warning = fields.Char(string="Aviso", compute="_compute_warning")

    @api.depends("purchase_line_id")
    def _compute_qty_invoiced(self):
        for line in self:
            pline = line.purchase_line_id
            line.qty_invoiced = pline._qty_billed() if pline else 0.0

    @api.depends("qty_origin", "qty_previous", "product_qty", "qty_invoiced")
    def _compute_warning(self):
        num = _num
        for line in self:
            unit = line.product_uom.name or ""
            line.over_contract = (
                float_compare(line.qty_origin, line.product_qty, precision_digits=4) > 0
            )
            if line.over_contract:
                line.warning = _("%s %s contratados, estás midiendo %s.") % (
                    num(line.product_qty),
                    unit,
                    num(line.qty_origin),
                )
            elif (
                float_compare(line.qty_origin, line.qty_invoiced, precision_digits=4)
                < 0
            ):
                line.warning = _("Ya ha facturado %s %s: escribe la nota abajo.") % (
                    num(line.qty_invoiced),
                    unit,
                )
            elif (
                float_compare(line.qty_origin, line.qty_previous, precision_digits=4)
                < 0
            ):
                line.warning = _("Antes llevabas %s %s.") % (
                    num(line.qty_previous),
                    unit,
                )
            else:
                line.warning = False
