from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class ConstructionCertification(models.Model):
    _inherit = "construction.certification"

    review_pending_bill_ids = fields.Many2many(
        "account.move",
        compute="_compute_review_pending",
        string="Facturas sin visto bueno",
    )
    review_pending_count = fields.Integer(compute="_compute_review_pending")
    measured_line_count = fields.Integer(compute="_compute_review_pending")

    def _pending_bill_domain(self):
        # Lo rechazado por el jefe de obra no se paga: no es coste que medir.
        domain = super()._pending_bill_domain()
        return domain + [("bill_review_state", "!=", "rejected")]

    @api.depends("project_id", "date", "state", "line_ids.qty_supplier_measured")
    def _compute_review_pending(self):
        for cert in self:
            bills = cert.pending_bill_ids.filtered(
                lambda b: (
                    b.move_type == "in_invoice" and b.bill_review_state == "pending"
                )
            )
            cert.review_pending_bill_ids = bills
            cert.review_pending_count = len(bills)
            cert.measured_line_count = len(cert._lines_to_fill())

    def _lines_to_fill(self):
        return self.line_ids.filtered(
            lambda l: (
                not l.display_type
                and float_compare(l.qty_supplier_measured, l.qty_origin, 4) > 0
            )
        )

    def action_fill_from_measures(self):
        """Pone a origen lo medido a los proveedores, sin pasar del presupuesto."""
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Solo se rellena una certificación en borrador."))
        blocked = self._lines_to_fill().filtered("bc3_cert_measures")
        for line in self._lines_to_fill() - blocked:
            qty = line.qty_supplier_measured
            line.qty_origin = min(qty, line.qty_budget) if line.qty_budget else qty
        if blocked:
            self.message_post(
                body=_("Se miden en su desglose, no se han rellenado: %s")
                % ", ".join(blocked.mapped("code") or blocked.mapped("name"))
            )
        return True

    def action_open_review_pending(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "incoespacio_invoice_bill_approval.action_bill_review_mine"
        )
        action["domain"] = [("id", "in", self.review_pending_bill_ids.ids)]
        action["context"] = {"default_move_type": "in_invoice"}
        return action

    def action_confirm(self):
        for cert in self:
            if cert.review_pending_bill_ids:
                raise UserError(
                    _(
                        "Antes de certificar, revisa las facturas de proveedor de "
                        "esta obra que esperan tu visto bueno: %s"
                    )
                    % ", ".join(
                        bill.ref or bill.name for bill in cert.review_pending_bill_ids
                    )
                )
        res = super().action_confirm()
        for cert in self:
            cert._note_supplier_over_client()
        return res

    def _note_supplier_over_client(self):
        """Control cruzado: lo medido (y pagado) a los proveedores no debería
        pasar de lo que se certifica al cliente. No bloquea, deja constancia."""
        self.ensure_one()
        over = self.line_ids.filtered(
            lambda l: (
                not l.display_type
                and float_compare(l.qty_supplier_measured, l.qty_origin, 4) > 0
            )
        )
        if over:
            self.message_post(
                body=_(
                    "Partidas con más medido a los proveedores que certificado "
                    "al cliente: %s"
                )
                % "; ".join(
                    _("%s (proveedor %s, cliente %s)")
                    % (
                        line.code or (line.name or "")[:40],
                        line.qty_supplier_measured,
                        line.qty_origin,
                    )
                    for line in over
                ),
                subtype_xmlid="mail.mt_note",
            )
        return over


class ConstructionCertificationLine(models.Model):
    _inherit = "construction.certification.line"

    qty_supplier_measured = fields.Float(
        string="Medido proveedor",
        digits="Product Unit of Measure",
        compute="_compute_qty_supplier_measured",
        help="Lo medido a origen a los proveedores de esta partida hasta la "
        "fecha de la certificación, en la unidad de la partida.",
    )

    @api.depends("sale_order_line_id", "certification_id.date")
    def _compute_qty_supplier_measured(self):
        for line in self:
            line.qty_supplier_measured = line._supplier_measured()

    def _supplier_measured(self):
        """Lo mayor medido a origen entre las compras de la partida con su
        misma unidad (los m² del pintor, no los litros de la tienda)."""
        return self._supplier_best_measure().qty_origin

    def _supplier_best_measure(self):
        """La medición que da _supplier_measured: la última hasta la fecha de
        la certificación en cada compra de la partida, la mayor."""
        self.ensure_one()
        Measure = self.env["construction.purchase.measure"].sudo()
        sol = self.sale_order_line_id
        if self.display_type or not sol:
            return Measure
        # sudo justificado: solo se leen cantidades medidas para proponerlas;
        # quien certifica puede no tener acceso a Compras.
        plines = (
            self.env["purchase.order.line"]
            .sudo()
            .search(
                [
                    ("construction_line_id", "=", sol.id),
                    ("order_id.state", "in", ("purchase", "done")),
                    ("product_uom", "=", sol.product_uom.id),
                ]
            )
        )
        cut = self.certification_id.date or fields.Date.context_today(self)
        best = Measure
        for pline in plines:
            last = pline.measure_ids.filtered(lambda m: m.date <= cut)[:1]
            if last and last.qty_origin > best.qty_origin:
                best = last
        return best
