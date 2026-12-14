from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from odoo.addons.incoespacio_ai_core.models.ai_ocr_service import (
    INVOICE_SCHEMA,
    AiOcrService,
    company_context,
)


class TestAiOcrService(TransactionCase):
    def setUp(self):
        super().setUp()
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("incoespacio_invoice_ocr.gemini_api_key", "test-key")
        params.set_param(
            "incoespacio_invoice_ocr.gemini_model", "gemini-3.5-flash-lite"
        )

    def test_retry_budget(self):
        retry = AiOcrService._new_session().get_adapter("https://").max_retries
        self.assertEqual(retry.total, 3)

    def test_strips_markdown_fence(self):
        response = MagicMock(status_code=200)
        response.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '```json\n{"es_factura_valida": true, "factura": {"numero": "A1"}}\n```'
                            }
                        ]
                    }
                }
            ]
        }
        with patch.object(AiOcrService, "_new_session") as session:
            session.return_value.post.return_value = response
            data = AiOcrService.analyze_invoice_document(self.env, b"hola", "a.pdf")
        self.assertEqual(data["factura"]["numero"], "A1")

    def test_connection_error(self):
        with patch.object(AiOcrService, "_new_session") as session:
            session.return_value.post.side_effect = requests.exceptions.ConnectionError(
                "down"
            )
            with self.assertRaises(UserError):
                AiOcrService.analyze_invoice_document(self.env, b"hola", "a.pdf")

    def test_http_error_uses_api_message(self):
        response = MagicMock(status_code=400, text="no")
        response.json.return_value = {"error": {"message": "bad key"}}
        with patch.object(AiOcrService, "_new_session") as session:
            session.return_value.post.return_value = response
            with self.assertRaises(UserError) as caught:
                AiOcrService.analyze_invoice_document(self.env, b"hola", "a.pdf")
        self.assertIn("bad key", str(caught.exception))

    def test_unreadable_json(self):
        response = MagicMock(status_code=200)
        response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "no es json"}]}}]
        }
        with patch.object(AiOcrService, "_new_session") as session:
            session.return_value.post.return_value = response
            with self.assertRaises(UserError):
                AiOcrService.analyze_invoice_document(self.env, b"hola", "a.pdf")

    def test_missing_key(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "incoespacio_invoice_ocr.gemini_api_key", ""
        )
        with self.assertRaises(UserError):
            AiOcrService.analyze_invoice_document(self.env, b"hola", "a.pdf")
        self.assertEqual(AiOcrService.complete_json(self.env, "hola"), {})

    def _sent_prompt(self, **kwargs):
        response = MagicMock(status_code=200)
        response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "{}"}]}}]
        }
        with patch.object(AiOcrService, "_new_session") as session:
            session.return_value.post.return_value = response
            AiOcrService.analyze_invoice_document(self.env, b"hola", "a.pdf", **kwargs)
        self.sent = session.return_value.post.call_args.kwargs["json"]
        return self.sent["systemInstruction"]["parts"][0]["text"]

    def test_prompt_says_who_we_are(self):
        # Sin crear empresas: base_vat (l10n_es) rechaza CIF inventados.
        one = SimpleNamespace(name="Empresa Uno SL", vat="ESA11111111")
        two = SimpleNamespace(name="Empresa Dos SL", vat="ESB22222222")
        self.assertIn("Empresa Uno SL, CIF ESA11111111", self._sent_prompt(company=one))
        prompt = self._sent_prompt(company=two)
        self.assertIn("Empresa Dos SL, CIF ESB22222222", prompt)
        self.assertNotIn("A11111111", prompt)
        # Sin empresa usa la activa.
        self.assertTrue(
            self._sent_prompt().startswith(company_context(self.env.company))
        )

    def test_prompt_without_company_vat(self):
        nameless = SimpleNamespace(name="Sin CIF SL", vat=False)
        self.assertNotIn("NUESTRA EMPRESA", self._sent_prompt(company=nameless))

    def test_invoice_schema_always_asks_for_date_and_totals(self):
        """Sin «required», Gemini a veces devuelve solo el número y la referencia."""
        factura = INVOICE_SCHEMA["properties"]["factura"]
        for key in ("fecha_emision", "total", "base_imponible_total", "referencias"):
            self.assertIn(key, factura["required"])
            self.assertTrue(factura["properties"][key].get("nullable"))

    def test_invoice_sends_strict_schema(self):
        self._sent_prompt()
        config = self.sent["generationConfig"]
        self.assertEqual(config["response_schema"], INVOICE_SCHEMA)
        props = INVOICE_SCHEMA["properties"]
        # Misma forma de siempre: las claves que leen los módulos del OCR.
        self.assertIn("es_factura_valida", INVOICE_SCHEMA["required"])
        self.assertEqual(props["factura"]["properties"]["total"]["type"], "NUMBER")
        line = props["lineas"]["items"]["properties"]
        self.assertEqual(
            set(line),
            {
                "descripcion",
                "cantidad",
                "precio_unitario",
                "porcentaje_iva",
                "subtotal",
            },
        )
        part = props["documentos_particionados"]["items"]["properties"]
        self.assertIn("paginas", part)
        # Una factura sin líneas cabe: la lista puede ir vacía.
        self.assertNotIn("minItems", props["lineas"])

    def test_text_calls_have_no_schema(self):
        response = MagicMock(status_code=200)
        response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "{}"}]}}]
        }
        with patch.object(AiOcrService, "_new_session") as session:
            session.return_value.post.return_value = response
            AiOcrService.complete_json(self.env, "hola")
        config = session.return_value.post.call_args.kwargs["json"]["generationConfig"]
        self.assertNotIn("response_schema", config)
