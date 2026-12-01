# -*- coding: utf-8 -*-
import base64
import json
import logging
from markupsafe import Markup

from odoo import fields, models, _
from odoo.tools import formatLang
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"

    ocr_status = fields.Selection(
        [
            ("pending", "En cola"),
            ("processing", "Digitalizando..."),
            ("done", "Digitalizada con éxito"),
            ("mismatch", "Discrepancia de empresa"),
            ("error", "Error en extracción"),
        ],
        string="Estado OCR IA",
        default=False,
        copy=False,
        tracking=True,
    )

    ocr_company_mismatch = fields.Boolean(
        string="Discrepancia de Empresa",
        default=False,
        copy=False,
        help="Indica si el emisor o receptor del documento no coincide con la compañía de la factura.",
    )
    ocr_mismatch_details = fields.Text(
        string="Detalle de Discrepancia", copy=False, readonly=True
    )
    ocr_raw_extracted_json = fields.Text(
        string="JSON Extraído por IA", copy=False, readonly=True
    )

    ocr_error_message = fields.Text(
        string="Detalle Error OCR", copy=False, readonly=True
    )

    is_duplicate_detected = fields.Boolean(
        string="Posible Duplicada",
        default=False,
        copy=False,
        help="Marcado si existe otra factura del mismo proveedor con el mismo número.",
    )
    duplicate_move_id = fields.Many2one(
        "account.move", string="Factura Duplicada Detectada", copy=False, readonly=True
    )

    ocr_partner_pending = fields.Boolean(
        related="partner_id.ocr_pending_review",
        string="Contacto OCR pendiente",
    )
    ocr_extracted_iban = fields.Char(
        string="IBAN Extraído por IA", copy=False, readonly=True
    )
    ocr_iban_status = fields.Selection(
        [
            ("verified", "Coincide con proveedor"),
            ("new", "IBAN nuevo (sin dar de alta)"),
            ("mismatch", "¡Alerta! No coincide con cuentas conocidas"),
            ("none", "No detectado en factura"),
        ],
        string="Estado IBAN",
        default="none",
        copy=False,
        readonly=True,
    )

    def _get_edi_decoder(self, file_data, new=False):
        # El core llama decoder(move, file_data, new) fuera de su try.
        # Una firma distinta revienta el correo y el PDF soltado en el chatter.
        if file_data.get("type") != "pdf":
            return super()._get_edi_decoder(file_data, new=new)

        def _gemini_decoder(move, fd, new=False):
            return bool(
                move._decode_with_gemini_ai(fd.get("content"), fd.get("filename"))
            )

        return _gemini_decoder

    def _decode_with_gemini_ai(self, file_data, filename=None):
        self.ensure_one()
        try:
            content_bytes = file_data
            if isinstance(content_bytes, str):
                content_bytes = base64.b64decode(content_bytes)
            self._process_ai_ocr_content(
                content_bytes, filename or self.name or "factura.pdf"
            )
            return True
        except Exception as e:
            _logger.exception(
                "Error en _decode_with_gemini_ai para factura %s: %s", self.id, e
            )
            self.write({"ocr_status": "error", "ocr_error_message": str(e)})
            return False

    def _ocr_attachments(self):
        self.ensure_one()
        atts = self.env["ir.attachment"].search(
            [
                ("res_model", "=", "account.move"),
                ("res_id", "=", self.id),
            ]
        )
        if not atts and self.message_main_attachment_id:
            atts = self.message_main_attachment_id
        if not atts:
            msg_atts = self.message_ids.mapped("attachment_ids")
            if msg_atts:
                atts = msg_atts
        partes = atts.filtered(lambda a: a.name and "_parte_" in a.name.lower())
        return partes or atts

    def action_scan_with_ai(self):
        self.ensure_one()
        attachments = self._ocr_attachments().filtered(
            lambda a: (
                a.mimetype
                in ("application/pdf", "image/jpeg", "image/png", "image/webp")
                or (
                    a.name
                    and a.name.lower().endswith(
                        (".pdf", ".jpg", ".jpeg", ".png", ".webp")
                    )
                )
            )
        )
        if not attachments:
            raise UserError(
                _(
                    "No se encontró ningún archivo PDF o imagen adjunto en esta factura.\n"
                    "Por favor, adjunta el documento antes de pulsar 'Escanear con IA'."
                )
            )

        attachment = attachments[0]
        file_bytes = base64.b64decode(attachment.datas) if attachment.datas else b""
        if not file_bytes:
            raise UserError(_("El archivo adjunto está vacío."))

        self.write({"ocr_status": "processing", "ocr_error_message": False})
        return self._process_ai_ocr_content(file_bytes, attachment.name)

    def _process_ai_ocr_content(self, file_bytes, filename, force=False):
        self.ensure_one()
        # Llamar al servicio centralizado de IA en incoespacio_ai_core
        from odoo.addons.incoespacio_ai_core.models.ai_ocr_service import AiOcrService

        try:
            data = AiOcrService.analyze_invoice_document(
                self.env, file_bytes, filename, company=self.company_id
            )
            self.ocr_raw_extracted_json = json.dumps(data, ensure_ascii=False)
        except Exception as e:
            self.write({"ocr_status": "error", "ocr_error_message": str(e)})
            raise

        if not data.get("es_factura_valida", True):
            motivo = (
                data.get("motivo")
                or "El documento no parece ser una factura válida o es ilegible."
            )
            self.write(
                {
                    "ocr_status": "error",
                    "ocr_error_message": motivo,
                }
            )
            self.message_post(
                body=Markup("<div class='alert alert-warning'><b>OCR IA:</b> %s</div>")
                % motivo,
                subtype_xmlid="mail.mt_note",
            )
            return False

        if data.get("es_multifactura") and data.get("documentos_particionados"):
            return self._process_multi_invoice_partition(data, file_bytes, filename)

        return self._apply_ai_extracted_data(data, force=force)

    def action_force_process_ocr(self):
        """Permite al usuario forzar el procesado saltándose la alerta de discrepancia de empresa."""
        self.ensure_one()
        if self.ocr_raw_extracted_json:
            try:
                data = json.loads(self.ocr_raw_extracted_json)
                self._apply_ai_extracted_data(data, force=True)
                self.message_post(
                    body=Markup(
                        "<div class='alert alert-info'><b>OCR IA:</b> Se ha forzado el procesado contable manualmente a petición del usuario.</div>"
                    ),
                    subtype_xmlid="mail.mt_note",
                )
                return True
            except Exception as e:
                _logger.exception(
                    "Error al forzar procesado con JSON almacenado: %s", e
                )
        return self.action_scan_with_ai()

    def _process_multi_invoice_partition(self, full_data, file_bytes, filename):
        from odoo.addons.incoespacio_ai_core.models.ai_ocr_service import AiOcrService

        sub_docs = full_data.get("documentos_particionados", [])
        if not sub_docs:
            return self._apply_ai_extracted_data(full_data)

        self._apply_ai_extracted_data(sub_docs[0])
        first_pages = sub_docs[0].get("paginas", [])
        if first_pages and file_bytes.startswith(b"%PDF-"):
            part_bytes = AiOcrService.split_pdf_pages(file_bytes, first_pages)
            self.env["ir.attachment"].create(
                {
                    "name": f"{filename or 'factura'}_parte_1.pdf",
                    "datas": base64.b64encode(part_bytes).decode("utf-8"),
                    "mimetype": "application/pdf",
                    "res_model": "account.move",
                    "res_id": self.id,
                }
            )

        created_invoices = self
        for idx, sub_doc in enumerate(sub_docs[1:], start=2):
            pages = sub_doc.get("paginas", [])
            part_bytes = (
                AiOcrService.split_pdf_pages(file_bytes, pages) if pages else file_bytes
            )
            sub_name = f"{filename or 'factura'}_parte_{idx}.pdf"
            b64_part = base64.b64encode(part_bytes).decode("utf-8")

            new_move = self.create(
                {
                    "move_type": self.move_type,
                    "journal_id": self.journal_id.id,
                    "ocr_status": "pending",
                }
            )
            attach = self.env["ir.attachment"].create(
                {
                    "name": sub_name,
                    "datas": b64_part,
                    "mimetype": "application/pdf",
                    "res_model": "account.move",
                    "res_id": new_move.id,
                }
            )
            new_move.message_post(attachment_ids=[attach.id])
            new_move._apply_ai_extracted_data(sub_doc)
            created_invoices |= new_move

        return True

    def action_confirm_ocr_partner(self):
        partners = self.partner_id.filtered("ocr_pending_review")
        partners.ocr_pending_review = False

    def action_post(self):
        pending = self.filtered(lambda m: m.partner_id.ocr_pending_review)
        if pending:
            raise UserError(
                _(
                    "El contacto de esta factura lo creó el OCR y aún no está revisado. "
                    "Pulsa «Contacto revisado» antes de publicar."
                )
            )
        return super().action_post()

    def _post_ai_chatter_summary(self, data, was_created, partner):
        fac = data.get("factura", {})
        emi = data.get("emisor", {})
        rec = data.get("receptor", {})
        is_customer = self.move_type in ("out_invoice", "out_refund", "out_receipt")

        total_eur = formatLang(
            self.env, float(fac.get("total") or 0.0), currency_obj=self.currency_id
        )
        base_eur = formatLang(
            self.env,
            float(fac.get("base_imponible_total") or 0.0),
            currency_obj=self.currency_id,
        )
        iva_eur = formatLang(
            self.env, float(fac.get("iva_total") or 0.0), currency_obj=self.currency_id
        )

        dup_badge = (
            Markup(
                "<div class='alert alert-danger p-2 mb-2'><b>Posible factura duplicada</b></div>"
            )
            if self.is_duplicate_detected
            else ""
        )
        iban_badge = (
            Markup(
                "<div class='alert alert-danger p-2 mb-2'><b>Discrepancia de IBAN con el proveedor</b></div>"
            )
            if self.ocr_iban_status == "mismatch"
            else ""
        )
        new_partner_badge = (
            Markup(
                "<div class='alert alert-info p-2 mb-2'><b>Nuevo contacto creado:</b> %s</div>"
            )
            % partner.name
            if was_created and partner
            else ""
        )

        partner_label = "Cliente:" if is_customer else "Proveedor:"
        partner_name = (
            (rec.get("nombre") if is_customer else emi.get("nombre"))
            or (partner and partner.name)
            or ""
        )
        partner_vat = (
            (rec.get("cif") if is_customer else emi.get("cif"))
            or (partner and partner.vat)
            or ""
        )

        html = Markup("""
        <div style="font-size: 13px; max-width: 500px;">
            <p class="mb-1 text-primary fw-bold">Factura digitalizada con IA</p>
            %s
            %s
            %s
            <table class="table table-sm table-bordered mb-1">
                <tr><td><b>%s</b></td><td>%s (%s)</td></tr>
                <tr><td><b>Nº Factura:</b></td><td><code>%s</code></td></tr>
                <tr><td><b>Fecha Emisión:</b></td><td>%s</td></tr>
                <tr><td><b>Base Imponible:</b></td><td>%s</td></tr>
                <tr><td><b>IVA:</b></td><td>%s</td></tr>
                <tr class="table-light"><td><b>Total Factura:</b></td><td><b>%s</b></td></tr>
            </table>
            <small class="text-muted"><i class="fa fa-check text-success"/> Borrador generado y listo para revisión contable.</small>
        </div>
        """) % (
            dup_badge,
            iban_badge,
            new_partner_badge,
            partner_label,
            partner_name,
            partner_vat,
            fac.get("numero") or self.ref or "N/A",
            fac.get("fecha_emision") or "N/A",
            base_eur,
            iva_eur,
            total_eur,
        )
        self.message_post(body=html, subtype_xmlid="mail.mt_note")
