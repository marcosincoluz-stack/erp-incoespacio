import base64
import io
from unittest.mock import patch

from PyPDF2 import PdfFileWriter

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestOcrScan(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Proveedor OCR", "is_company": True, "vat": "B12345678"}
        )
        cls.product = cls.env["product.product"].search([], limit=1)

    def _bill(self, ref=None, lines=False):
        vals = {
            "move_type": "in_invoice",
            "partner_id": self.partner.id,
            "invoice_date": "2026-01-15",
        }
        if ref:
            vals["ref"] = ref
        if lines:
            vals["invoice_line_ids"] = [
                (
                    0,
                    0,
                    {
                        "name": "Linea existente",
                        "product_id": self.product.id,
                        "quantity": 1,
                        "price_unit": 10,
                        "tax_ids": [(6, 0, [])],
                    },
                )
            ]
        return self.env["account.move"].create(vals)

    def test_chatter_attachment_found(self):
        move = self._bill()
        attach = self.env["ir.attachment"].create(
            {
                "name": "factura.pdf",
                "datas": base64.b64encode(b"%PDF-1.4 test"),
                "mimetype": "application/pdf",
            }
        )
        move.message_post(attachment_ids=[attach.id])
        atts = move._ocr_attachments().filtered(
            lambda a: (
                a.mimetype == "application/pdf"
                or (a.name and a.name.lower().endswith(".pdf"))
            )
        )
        self.assertTrue(atts)

    def test_scan_raises_without_file(self):
        move = self._bill()
        with self.assertRaises(UserError):
            move.action_scan_with_ai()

    def test_duplicate_by_ref(self):
        self._bill(ref="F-100")
        other = self._bill()
        other._check_invoice_duplicate(self.partner, "F-100", 0)
        self.assertTrue(other.is_duplicate_detected)
        other._check_invoice_duplicate(self.partner, "F-999", 0)
        self.assertFalse(other.is_duplicate_detected)

    def test_duplicate_customer_by_name(self):
        first = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner.id,
                "name": "F-CLI-1",
            }
        )
        other = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner.id,
            }
        )
        other._check_invoice_duplicate(self.partner, "F-CLI-1", 0)
        self.assertEqual(first.name, "F-CLI-1")
        self.assertTrue(other.is_duplicate_detected)
        self.assertEqual(other.duplicate_move_id, first)

    def test_extend_pdf_uses_core_decoder_signature(self):
        move = self._bill()
        writer = PdfFileWriter()
        writer.addBlankPage(72, 72)
        buffer = io.BytesIO()
        writer.write(buffer)
        attachment = self.env["ir.attachment"].create(
            {
                "name": "factura.pdf",
                "datas": base64.b64encode(buffer.getvalue()),
                "mimetype": "application/pdf",
            }
        )
        calls = []

        def _fake(this, content, filename=None):
            calls.append((filename, content[:4]))
            return True

        with patch.object(type(move), "_decode_with_gemini_ai", _fake):
            move._extend_with_attachments(attachment, new=False)
        self.assertEqual(calls, [("factura.pdf", b"%PDF")])

    def test_reocr_keeps_lines(self):
        move = self._bill(lines=True)
        names = move.invoice_line_ids.mapped("name")
        move._apply_ai_extracted_data(
            {
                "factura": {"numero": "F-KEEP", "total": 10},
                "emisor": {"cif": "B12345678", "nombre": "Proveedor OCR"},
                "receptor": {},
                "lineas": [
                    {
                        "descripcion": "Nueva linea OCR",
                        "cantidad": 1,
                        "precio_unitario": 99,
                    }
                ],
                "pago": {},
            },
            force=True,
        )
        self.assertEqual(move.invoice_line_ids.mapped("name"), names)
        self.assertEqual(move.ref, "F-KEEP")

    def test_fiscal_mismatch_skips_lines(self):
        self.env.company.vat = "B25962432"
        move = self._bill()
        move._apply_ai_extracted_data(
            {
                "factura": {"numero": "F-MIS", "total": 50},
                "emisor": {"cif": "B25962432", "nombre": self.env.company.name},
                "receptor": {"cif": "B12345678", "nombre": "Proveedor OCR"},
                "lineas": [
                    {
                        "descripcion": "No debe crearse",
                        "cantidad": 1,
                        "precio_unitario": 50,
                    }
                ],
                "pago": {},
            }
        )
        self.assertEqual(move.ocr_status, "mismatch")
        self.assertTrue(move.ocr_company_mismatch)
        self.assertFalse(
            move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        )

    def test_header_irpf_skipped_on_many_lines(self):
        move = self._bill()
        move._apply_ai_extracted_data(
            {
                "factura": {
                    "numero": "F-IRPF",
                    "retencion_irpf_porcentaje": 15,
                    "total": 30,
                },
                "emisor": {"cif": "B12345678", "nombre": "Proveedor OCR"},
                "receptor": {},
                "lineas": [
                    {
                        "descripcion": "Linea A",
                        "cantidad": 1,
                        "precio_unitario": 10,
                        "porcentaje_iva": 21,
                    },
                    {
                        "descripcion": "Linea B",
                        "cantidad": 1,
                        "precio_unitario": 20,
                        "porcentaje_iva": 21,
                    },
                ],
                "pago": {},
            },
            force=True,
        )
        lines = move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        self.assertEqual(len(lines), 2)
        self.assertFalse(any(t.amount == -15 for t in lines.tax_ids))

    def test_new_iban_does_not_create_bank(self):
        move = self._bill()
        move._process_iban_verification(self.partner, "ES91 2100 0418 4502 0005 1332")
        self.assertEqual(move.ocr_iban_status, "new")
        self.assertFalse(
            self.env["res.partner.bank"].search([("partner_id", "=", self.partner.id)])
        )

    def test_ocr_attachments_prefers_parte(self):
        move = self._bill()
        self.env["ir.attachment"].create(
            {
                "name": "factura.pdf",
                "datas": base64.b64encode(b"%PDF-1.4 full"),
                "mimetype": "application/pdf",
                "res_model": "account.move",
                "res_id": move.id,
            }
        )
        part = self.env["ir.attachment"].create(
            {
                "name": "factura_parte_1.pdf",
                "datas": base64.b64encode(b"%PDF-1.4 part"),
                "mimetype": "application/pdf",
                "res_model": "account.move",
                "res_id": move.id,
            }
        )
        atts = move._ocr_attachments()
        self.assertEqual(atts.ids, part.ids)

    def test_chatter_escapes_invoice_number(self):
        move = self._bill()
        move._apply_ai_extracted_data(
            {
                "factura": {
                    "numero": "<img src=x onerror=alert(1)>",
                    "total": 10,
                },
                "emisor": {"cif": "B12345678", "nombre": "Proveedor OCR"},
                "receptor": {},
                "lineas": [],
                "pago": {},
            },
            force=True,
        )
        body = str(move.message_ids[:1].body)
        self.assertIn("&lt;img", body)
        self.assertNotIn("<img", body)

    def test_new_partner_blocks_post_until_reviewed(self):
        move = self._bill()
        partner, created = move._find_or_create_partner(
            {"cif": "-B12345674", "nombre": "Proveedor sin ficha"},
            is_supplier=True,
        )
        self.assertTrue(created)
        self.assertEqual(partner.vat, "ESB12345674")
        self.assertEqual(partner.country_id.code, "ES")
        self.assertTrue(partner.ocr_pending_review)
        known, created_known = move._find_or_create_partner(
            {"cif": "B12345678", "nombre": "Proveedor OCR"},
            is_supplier=True,
        )
        self.assertFalse(created_known)
        self.assertFalse(known.ocr_pending_review)
        move.partner_id = partner
        with self.assertRaises(UserError):
            move.action_post()
        move.action_confirm_ocr_partner()
        self.assertFalse(partner.ocr_pending_review)
        move.invoice_line_ids = [
            (
                0,
                0,
                {
                    "name": "Linea",
                    "quantity": 1,
                    "price_unit": 10,
                    "tax_ids": [(6, 0, [])],
                },
            )
        ]
        move.action_post()
        self.assertEqual(move.state, "posted")

    def test_foreign_nif_has_no_es_prefix(self):
        move = self._bill()
        partner, created = move._find_or_create_partner(
            {"cif": "99FOREIGN", "nombre": "Proveedor Extranjero", "pais": "Narnia"},
            is_supplier=True,
        )
        self.assertTrue(created)
        self.assertEqual(partner.vat, "99FOREIGN")
        self.assertFalse(partner.country_id)

    def test_existing_partner_matches_es_prefix(self):
        move = self._bill()
        known, created = move._find_or_create_partner(
            {"cif": "ES-B12345678", "nombre": "Otro nombre"},
            is_supplier=True,
        )
        self.assertFalse(created)
        self.assertEqual(known, self.partner)

    def _apply_line(self, line):
        move = self._bill()
        move._apply_ai_extracted_data(
            {
                "factura": {"numero": "070159", "total": 152.76},
                "emisor": {"cif": "B12345678", "nombre": "Proveedor OCR"},
                "receptor": {},
                "lineas": [line],
                "pago": {},
            },
            force=True,
        )
        return move.invoice_line_ids.filtered(
            lambda item: item.display_type == "product"
        )

    def test_line_discount_from_subtotal(self):
        line = self._apply_line(
            {
                "descripcion": "Peldano recto",
                "cantidad": 12,
                "precio_unitario": 15.03,
                "porcentaje_iva": 21,
                "subtotal": 126.25,
            }
        )
        self.assertEqual(line.discount, 30)
        self.assertAlmostEqual(line.move_id.amount_untaxed, 126.25, places=2)
        self.assertAlmostEqual(line.move_id.amount_total, 152.76, places=2)

    def test_matching_or_missing_subtotal_has_no_discount(self):
        priced = {
            "descripcion": "Peldano recto",
            "cantidad": 12,
            "precio_unitario": 15.03,
            "porcentaje_iva": 21,
        }
        self.assertEqual(self._apply_line(dict(priced, subtotal=180.36)).discount, 0)
        self.assertEqual(self._apply_line(priced).discount, 0)

    def test_surcharge_subtotal_has_no_discount(self):
        line = self._apply_line(
            {
                "descripcion": "Peldano recto",
                "cantidad": 12,
                "precio_unitario": 15.03,
                "porcentaje_iva": 21,
                "subtotal": 200,
            }
        )
        self.assertEqual(line.discount, 0)

    def test_iban_status_without_partner_accounts(self):
        move = self._bill()
        self.assertFalse(self.partner.bank_ids)
        move._process_iban_verification(self.partner, "ES91 2100 0418 4502 0005 1332")
        self.assertEqual(move.ocr_iban_status, "new")
        move._process_iban_verification(self.partner, "XX12")
        self.assertEqual(move.ocr_iban_status, "none")
        self.assertEqual(move.ocr_extracted_iban, "XX12")
