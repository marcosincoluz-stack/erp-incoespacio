# -*- coding: utf-8 -*-
import re

from odoo import api, fields, models

_ES_VAT = re.compile(r"^(?:[A-Z]\d{7}[0-9A-J]|\d{8}[A-Z]|[XYZ]\d{7}[A-Z])$")
# Mismo separador que base res.partner al mostrar el NIF: " ‒ ".
_VAT_GAP = " \u2012 "


class ResPartner(models.Model):
    _inherit = "res.partner"
    _description = "Res Partner"

    is_customer = fields.Boolean(
        string="Cliente",
        compute="_compute_is_customer_supplier",
        inverse="_inverse_is_customer",
    )
    is_supplier = fields.Boolean(
        string="Proveedor",
        compute="_compute_is_customer_supplier",
        inverse="_inverse_is_supplier",
    )

    @api.depends("customer_rank", "supplier_rank")
    def _compute_is_customer_supplier(self):
        for partner in self:
            partner.is_customer = partner.customer_rank > 0
            partner.is_supplier = partner.supplier_rank > 0

    def _inverse_is_customer(self):
        for partner in self:
            if partner.is_customer:
                if partner.customer_rank <= 0:
                    partner.customer_rank = 1
            else:
                partner.customer_rank = 0

    def _inverse_is_supplier(self):
        for partner in self:
            if partner.is_supplier:
                if partner.supplier_rank <= 0:
                    partner.supplier_rank = 1
            else:
                partner.supplier_rank = 0

    def _compute_display_name(self):
        super()._compute_display_name()
        if not self.env.context.get("show_vat"):
            return
        for partner in self:
            body = re.sub(r"[^A-Za-z0-9]", "", partner.vat or "").upper()
            if body.startswith("ES") and len(body) > 2:
                body = body[2:]
            code = (partner.country_id.code or "").upper()
            if code not in ("", "ES") or not _ES_VAT.match(body):
                continue
            suffix = _VAT_GAP + (partner.vat or "")
            name = partner.display_name or ""
            if name.endswith(suffix):
                partner.display_name = name[: -len(suffix)] + " ES" + body
