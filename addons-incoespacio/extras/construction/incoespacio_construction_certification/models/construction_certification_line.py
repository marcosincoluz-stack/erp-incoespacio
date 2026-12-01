from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ConstructionCertificationLine(models.Model):
    _name = "construction.certification.line"
    _description = "Línea de Certificación de Obra"
    _order = "sequence, id"

    certification_id = fields.Many2one(
        "construction.certification",
        string="Certificación",
        required=True,
        ondelete="cascade",
    )
    sale_order_line_id = fields.Many2one(
        "sale.order.line",
        string="Línea de Presupuesto",
        ondelete="set null",
    )
    sequence = fields.Integer(string="Secuencia", default=10)
    bc3_level = fields.Integer(string="Nivel", default=0)
    display_type = fields.Selection(
        [
            ("line_section", "Capítulo / Sección"),
            ("line_note", "Nota"),
        ],
        string="Tipo de Línea",
        default=False,
    )
    code = fields.Char(string="Código")
    name = fields.Text(string="Concepto / Partida", required=True)
    bc3_text = fields.Text(string="Descripción")
    bc3_measures = fields.Json(string="Mediciones")
    bc3_cert_measures = fields.Json(string="Mediciones certificación")
    bc3_prev_measures = fields.Json(
        string="Mediciones anteriores",
        compute="_compute_bc3_prev_measures",
    )
    is_modification = fields.Boolean(string="Modificado")
    product_uom_id = fields.Many2one("uom.uom", string="Ud.")
    price_unit = fields.Float(string="Precio Unit.", digits="Product Price")
    qty_budget = fields.Float(
        string="Med. Presupuesto", digits="Product Unit of Measure"
    )
    qty_previous = fields.Float(
        string="Med. Anterior", digits="Product Unit of Measure", default=0.0
    )
    qty_origin = fields.Float(
        string="Med. a Origen", digits="Product Unit of Measure", default=0.0
    )
    qty_period = fields.Float(
        string="Med. Periodo",
        digits="Product Unit of Measure",
        compute="_compute_qty_period",
        inverse="_inverse_qty_period",
        store=True,
    )
    percentage_origin = fields.Float(
        string="% Origen",
        compute="_compute_amounts",
        store=True,
    )
    amount_budget = fields.Monetary(
        string="Imp. Presupuesto",
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
    )
    amount_previous = fields.Monetary(
        string="Imp. Anterior",
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
    )
    amount_origin = fields.Monetary(
        string="Imp. a Origen",
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
    )
    amount_period = fields.Monetary(
        string="Imp. Periodo",
        compute="_compute_amounts",
        store=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="certification_id.currency_id",
        store=True,
        readonly=True,
    )
    tax_ids = fields.Many2many("account.tax", string="Impuestos")

    def unlink(self):
        if any(line.certification_id.state != "draft" for line in self):
            raise UserError(_("Solo se puede borrar una certificación en borrador."))
        return super().unlink()

    def _get_report_name(self):
        """PDF: código ya va en su columna; aquí el resumen, no el pliego."""
        self.ensure_one()
        text = (self.name or "").strip()
        if self.code:
            prefix = "[%s]" % self.code
            if text.startswith(prefix):
                text = text[len(prefix) :].strip()
        text = text.splitlines()[0] if text else ""
        # ponytail: 110 chars, texto completo si piden el pliego en el PDF
        if len(text) > 110:
            text = text[:107].rsplit(" ", 1)[0] + "..."
        return text

    @api.depends("qty_origin", "qty_previous")
    def _compute_qty_period(self):
        for line in self:
            line.qty_period = line.qty_origin - line.qty_previous

    def _inverse_qty_period(self):
        for line in self:
            line.qty_origin = line.qty_previous + line.qty_period

    @api.onchange("qty_period")
    def _onchange_qty_period(self):
        # El inverso solo se aplica al guardar; sin esto Med. Origen no se mueve hasta F5.
        for line in self:
            if line.display_type:
                continue
            line.qty_origin = (line.qty_previous or 0.0) + (line.qty_period or 0.0)

    def write(self, vals):
        if "bc3_cert_measures" in vals:
            vals = self._apply_cert_measure_vals(vals)
        return super().write(vals)

    def _apply_cert_measure_vals(self, vals):
        vals = dict(vals)
        had_rows = bool(self.bc3_cert_measures) if len(self) == 1 else False
        rows = self._normalize_cert_measures(vals.get("bc3_cert_measures"))
        vals["bc3_cert_measures"] = rows
        if len(self) != 1 or self.display_type or vals.get("display_type"):
            return vals
        period = self._measures_period_qty(rows)
        # ponytail: una fila a 0 no pisa Med. Periodo; vaciar las filas sí lo deja a 0
        if period is None and not (had_rows and not rows):
            return vals
        vals.pop("qty_period", None)
        previous = (
            vals["qty_previous"]
            if "qty_previous" in vals
            else (self.qty_previous or 0.0)
        )
        vals["qty_origin"] = previous + (period or 0.0)
        return vals

    @api.onchange("bc3_cert_measures")
    def _onchange_bc3_cert_measures(self):
        for line in self:
            if line.display_type:
                continue
            had_rows = bool(line._origin.bc3_cert_measures) if line._origin else False
            rows = line._normalize_cert_measures(line.bc3_cert_measures)
            line.bc3_cert_measures = rows
            period = line._measures_period_qty(rows)
            if period is not None:
                line.qty_origin = (line.qty_previous or 0.0) + period
            elif had_rows and not rows:
                line.qty_origin = line.qty_previous or 0.0

    @api.depends(
        "certification_id.number",
        "certification_id.order_id",
        "sale_order_line_id",
        "display_type",
    )
    def _compute_bc3_prev_measures(self):
        lines = self.filtered(
            lambda line: (
                not line.display_type
                and line.sale_order_line_id
                and line.certification_id
            )
        )
        for line in self - lines:
            line.bc3_prev_measures = False
        if not lines:
            return
        previous = self.search(
            [
                ("sale_order_line_id", "in", lines.sale_order_line_id.ids),
                (
                    "certification_id.order_id",
                    "in",
                    lines.certification_id.order_id.ids,
                ),
                ("certification_id.state", "!=", "cancel"),
                ("display_type", "=", False),
            ]
        )
        grouped = {}
        for pline in previous:
            grouped.setdefault(pline.sale_order_line_id.id, []).append(pline)
        for line in lines:
            number = line.certification_id.number or 0
            rows = []
            siblings = grouped.get(line.sale_order_line_id.id, [])
            for pline in sorted(
                siblings, key=lambda item: (item.certification_id.number, item.id)
            ):
                if (
                    pline.id == line.id
                    or (pline.certification_id.number or 0) >= number
                ):
                    continue
                for row in pline.bc3_cert_measures or []:
                    copied = dict(row)
                    copied["cert"] = pline.certification_id.number
                    rows.append(copied)
            line.bc3_prev_measures = rows or False

    @api.model
    def _budget_key(self, value):
        if not value or not isinstance(value, str):
            return None
        return value

    @api.model
    def _budget_idx(self, value):
        # 0 es la primera fila; `in (False,)` lo tragaría porque 0 == False.
        if value is None or value is False or value == "":
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @api.model
    def _measure_num(self, value):
        if value in (None, False, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @api.model
    def _measure_partial(self, row):
        nums = [
            num
            for num in (
                self._measure_num((row or {}).get(key))
                for key in ("units", "length", "width", "height")
            )
            if num is not None
        ]
        if not nums:
            return None
        partial = 1.0
        for num in nums:
            partial *= num
        return partial

    @api.model
    def _normalize_cert_measures(self, rows):
        if not rows:
            return False
        cleaned = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            partial = self._measure_partial(row)
            cleaned.append(
                {
                    "comment": row.get("comment") or "",
                    "units": self._measure_num(row.get("units")),
                    "length": self._measure_num(row.get("length")),
                    "width": self._measure_num(row.get("width")),
                    "height": self._measure_num(row.get("height")),
                    "partial": 0 if partial is None else partial,
                    "budget_idx": self._budget_idx(row.get("budget_idx")),
                    "budget_key": self._budget_key(row.get("budget_key")),
                }
            )
        return cleaned or False

    @api.model
    def _measures_period_qty(self, rows):
        total = 0.0
        any_qty = False
        for row in rows or []:
            qty = row.get("partial") or 0.0
            if qty:
                any_qty = True
                total += qty
        return total if any_qty else None

    @api.depends("qty_budget", "qty_previous", "qty_origin", "qty_period", "price_unit")
    def _compute_amounts(self):
        for line in self:
            if line.display_type:
                line.percentage_origin = 0.0
                line.amount_budget = 0.0
                line.amount_previous = 0.0
                line.amount_origin = 0.0
                line.amount_period = 0.0
            else:
                rnd = (
                    line.currency_id.round
                    if line.currency_id
                    else lambda amount: amount
                )
                line.percentage_origin = (
                    (line.qty_origin / line.qty_budget * 100.0)
                    if line.qty_budget
                    else 0.0
                )
                line.amount_budget = rnd(line.qty_budget * line.price_unit)
                line.amount_previous = rnd(line.qty_previous * line.price_unit)
                line.amount_origin = rnd(line.qty_origin * line.price_unit)
                line.amount_period = rnd(line.qty_period * line.price_unit)
