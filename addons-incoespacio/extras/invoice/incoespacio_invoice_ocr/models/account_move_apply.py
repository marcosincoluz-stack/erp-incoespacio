# -*- coding: utf-8 -*-
import logging
import re
from markupsafe import Markup
from schwifty import IBAN
from schwifty.exceptions import SchwiftyException

from odoo import models, _

_logger = logging.getLogger(__name__)
_SPAIN = ("es", "esp", "españa", "espana", "spain")
_ES_VAT = re.compile(r"^(?:[A-Z]\d{7}[0-9A-J]|\d{8}[A-Z]|[XYZ]\d{7}[A-Z])$")


class AccountMove(models.Model):
    _inherit = "account.move"

    def _apply_ai_extracted_data(self, data, force=False):
        self.ensure_one()
        factura_data = data.get("factura", {})
        emisor_data = data.get("emisor", {})
        receptor_data = data.get("receptor", {})
        lineas_data = data.get("lineas", [])
        pago_data = data.get("pago", {})

        is_customer = self.move_type in ("out_invoice", "out_refund", "out_receipt")

        # Cortafuegos Fiscal: Comprobar identidad de emisor/receptor antes de crear registros
        if not force:
            is_mismatch, details = self._check_fiscal_identity(
                emisor_data, receptor_data
            )
            if is_mismatch:
                self.write(
                    {
                        "ocr_status": "mismatch",
                        "ocr_company_mismatch": True,
                        "ocr_mismatch_details": details.get("msg", ""),
                        "ocr_error_message": False,
                    }
                )
                title = details.get("title", "Discrepancia de Empresa")
                msg = details.get("msg", "")
                body = Markup(
                    "<div class='alert alert-warning'>"
                    "<b>%s:</b> %s<br/>"
                    "<b>Cómo resolverlo:</b> Cambia de empresa en el selector superior de Odoo antes de registrar esta factura. "
                    'Si deseas procesarla en esta empresa de todos modos, pulsa el botón <b>"Forzar procesado de todos modos"</b>.'
                    "</div>"
                ) % (title, msg)
                self.message_post(body=body, subtype_xmlid="mail.mt_note")
                return False

        # Si no hay discrepancia o se ha forzado manualmente, limpiar estados de discrepancia
        self.write({"ocr_company_mismatch": False, "ocr_mismatch_details": False})

        if not is_customer:
            partner, was_created = self._find_or_create_partner(
                emisor_data, is_supplier=True
            )
        else:
            partner, was_created = self._find_or_create_partner(
                receptor_data if receptor_data.get("cif") else emisor_data,
                is_supplier=False,
            )

        if not self.partner_id and partner:
            self.partner_id = partner.id

        num_factura = (factura_data.get("numero") or "").strip()
        if num_factura:
            if not is_customer:
                self.ref = num_factura
            elif self.name in (False, "/", "Draft", _("Draft")):
                self.name = num_factura

        fecha_emision = factura_data.get("fecha_emision")
        if (
            fecha_emision
            and isinstance(fecha_emision, str)
            and re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_emision.strip())
        ):
            self.invoice_date = fecha_emision.strip()

        fecha_venc = factura_data.get("fecha_vencimiento")
        if (
            fecha_venc
            and isinstance(fecha_venc, str)
            and re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_venc.strip())
        ):
            self.invoice_date_due = fecha_venc.strip()

        currency_code = (factura_data.get("moneda") or "EUR").strip().upper()
        if currency_code:
            curr = self.env["res.currency"].search(
                [("name", "=ilike", currency_code)], limit=1
            )
            if curr:
                self.currency_id = curr.id

        keep_lines = bool(
            self.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        )
        if lineas_data and not keep_lines:
            header_irpf = float(factura_data.get("retencion_irpf_porcentaje") or 0.0)
            if header_irpf and len(lineas_data) > 1:
                self.message_post(
                    body=Markup(
                        "<div class='alert alert-warning'><b>OCR IA:</b> "
                        "IRPF de cabecera no aplicado: hay varias líneas. "
                        "Revísalo a mano.</div>"
                    ),
                    subtype_xmlid="mail.mt_note",
                )
                header_irpf = 0.0
            new_lines = []
            for line in lineas_data:
                desc = (line.get("descripcion") or "Servicio / Mercancía").strip()
                qty = float(line.get("cantidad") or 1.0)
                price = float(line.get("precio_unitario") or 0.0)
                pct_iva = float(line.get("porcentaje_iva") or 0.0)
                taxes = self._find_matching_taxes(
                    "sale" if is_customer else "purchase",
                    pct_iva,
                    0.0 if is_customer else header_irpf,
                )
                vals = {
                    "name": desc,
                    "quantity": qty,
                    "price_unit": price,
                    "tax_ids": [(6, 0, taxes.ids)],
                }
                gross = qty * price
                try:
                    net = float(line.get("subtotal") or 0.0)
                except (TypeError, ValueError):
                    net = 0.0
                if net > 0 and gross - net > 0.01:
                    vals["discount"] = round((1 - net / gross) * 100, 2)
                new_lines.append((0, 0, vals))
            self.invoice_line_ids = new_lines

        # Verificación IBAN
        raw_iban = pago_data.get("iban", "") if pago_data else ""
        bank_name = pago_data.get("banco", "") if pago_data else ""
        self._process_iban_verification(partner, raw_iban, bank_name)

        # Detección de duplicados
        total_factura = float(factura_data.get("total") or 0.0)
        self._check_invoice_duplicate(partner, num_factura, total_factura)

        self.write({"ocr_status": "done", "ocr_error_message": False})
        self._post_ai_chatter_summary(data, was_created, partner)
        return True

    def _find_or_create_partner(self, data, is_supplier):
        cif = (data.get("cif") or "").strip().upper()
        nombre = (data.get("nombre") or "").strip()
        country_name = (data.get("pais") or "").strip()
        partner_obj = self.env["res.partner"]
        body = self._clean_vat(cif)
        spanish = country_name.lower() in _SPAIN or (
            not country_name and bool(body and _ES_VAT.match(body))
        )
        if cif:
            prefixed = "ES" + body if body else ""
            values = list(dict.fromkeys(v for v in (cif, body, prefixed) if v))
            domain = ["|"] * (len(values) - 1) + [
                ("vat", "=ilike", value) for value in values
            ]
            partner = partner_obj.search(domain, limit=1)
            if partner:
                return partner, False
        if nombre:
            partner = partner_obj.search([("name", "=ilike", nombre)], limit=1)
            if partner:
                return partner, False

        vals = {
            "name": nombre
            or cif
            or (
                _("Proveedor Nuevo (OCR IA)")
                if is_supplier
                else _("Cliente Nuevo (OCR IA)")
            ),
            "vat": ("ES" + body) if spanish and body else (cif or False),
            "is_company": True,
            "customer_rank": 0 if is_supplier else 1,
            "supplier_rank": 1 if is_supplier else 0,
        }
        if is_supplier:
            vals.update(
                {
                    "street": (data.get("direccion") or "").strip() or False,
                    "zip": (data.get("codigo_postal") or "").strip() or False,
                    "city": (data.get("ciudad") or "").strip() or False,
                    "phone": (data.get("telefono") or "").strip() or False,
                    "email": (data.get("email") or "").strip() or False,
                }
            )
        country = (
            self.env["res.country"].search([("name", "=ilike", country_name)], limit=1)
            if country_name
            else self.env["res.country"]
        )
        if not country and spanish:
            country = self.env.ref("base.es")
        if country:
            vals["country_id"] = country.id
        vals["ocr_pending_review"] = True
        return partner_obj.create(vals), True

    def _find_matching_taxes(self, use, pct, irpf=0.0):
        Tax = self.env["account.tax"]
        comp = self.company_id or self.env.company
        taxes = Tax.search(
            [
                ("type_tax_use", "=", use),
                ("amount", "=", pct),
                ("company_id", "=", comp.id),
            ],
            limit=1,
        )
        if use == "purchase" and irpf > 0:
            taxes |= Tax.search(
                [
                    ("type_tax_use", "=", "purchase"),
                    ("amount", "=", -abs(irpf)),
                    ("company_id", "=", comp.id),
                ],
                limit=1,
            )
        return taxes

    def _check_invoice_duplicate(self, partner, ref, total_amount):
        self.ensure_one()
        if not partner or not ref:
            self.is_duplicate_detected = False
            self.duplicate_move_id = False
            return

        # En facturas de cliente el número va a name; en proveedor, a ref.
        number_field = (
            "name" if self.move_type in ("out_invoice", "out_refund") else "ref"
        )
        match = self.search(
            [
                ("id", "!=", self.id),
                ("partner_id", "=", partner.id),
                (number_field, "=ilike", ref.strip()),
                ("move_type", "=", self.move_type),
                ("state", "!=", "cancel"),
            ],
            limit=1,
        )
        self.is_duplicate_detected = bool(match)
        self.duplicate_move_id = match.id

    def _process_iban_verification(self, partner, raw_iban, bank_name=None):
        self.ensure_one()
        if not partner or not raw_iban:
            self.ocr_extracted_iban = False
            self.ocr_iban_status = "none"
            return

        clean_iban = re.sub(r"[^A-Z0-9]", "", str(raw_iban).upper())
        self.ocr_extracted_iban = clean_iban

        partner_ibans = [
            re.sub(r"[^A-Z0-9]", "", (b.acc_number or "").upper())
            for b in partner.bank_ids
        ]
        if clean_iban in partner_ibans:
            self.ocr_iban_status = "verified"
            return

        if partner_ibans:
            self.ocr_iban_status = "mismatch"
            _logger.warning(
                "Alerta IBAN factura %s: %s no coincide con cuentas de %s: %s",
                self.id,
                clean_iban,
                partner.name,
                partner_ibans,
            )
            return

        try:
            iban_valid = IBAN(clean_iban).is_valid
        except SchwiftyException:
            iban_valid = False
        self.ocr_iban_status = "new" if iban_valid else "none"
