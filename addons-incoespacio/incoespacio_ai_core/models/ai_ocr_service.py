# -*- coding: utf-8 -*-
import base64
import io
import json
import logging
import PyPDF2
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from odoo.exceptions import UserError
from odoo.tools import file_open
from odoo.tools.mimetypes import guess_mimetype

from .secret_store import GEMINI_KEY

MODEL_PARAM = "incoespacio_invoice_ocr.gemini_model"
# gemini-2.5-flash se apaga el 2026-12-01; Google lo sustituye por este, al mismo
# precio, y es el que recomienda para proyectos nuevos.
DEFAULT_MODEL = "gemini-3.5-flash-lite"
GEMINI_MODELS = [
    (
        "gemini-3.5-flash-lite",
        "Gemini 3.5 Flash-Lite (Recomendado - Rápido y económico)",
    ),
    ("gemini-3.8-flash", "Gemini 3.8 Flash (Más capacidad, unas 2,5 veces más caro)"),
    ("gemini-flash-latest", "Gemini Flash (Última versión disponible)"),
]

_logger = logging.getLogger(__name__)

# Forma obligatoria de la respuesta de facturas (responseSchema de Gemini).
with file_open("incoespacio_ai_core/data/ocr_schema.json") as schema_file:
    INVOICE_SCHEMA = json.load(schema_file)

GEMINI_API_BASE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

INVOICE_PROMPT_SYSTEM = """
Eres un asistente contable experto en fiscalidad española y procesamiento de facturas para ERP Odoo.
Analiza minuciosamente el documento adjunto (factura de compra/proveedor) y extrae todos los datos fiscales.

REGLAS DE FISCALIDAD Y EXTRACCIÓN (ESPAÑA):
1. EMISOR (PROVEEDOR):
   - Es la empresa o profesional que emite la factura (el vendedor). NUNCA confundir con el receptor/cliente.
   - Extrae con precisión: CIF / NIF / NIE, Razón Social o Nombre fiscal, Dirección (calle y número), Código Postal, Ciudad, País, Teléfono y Email si aparecen.
2. RECEPTOR (CLIENTE / COMPAÑÍA):
   - Es quien recibe la factura. Extrae CIF y Nombre fiscal.
3. NÚMERO Y FECHAS:
   - Número de factura: código o serie completo del emisor (ej: '2024/0145', 'B-1289').
   - Fecha de emisión: Formato obligatorio 'YYYY-MM-DD'.
   - Fecha de vencimiento: Formato 'YYYY-MM-DD' si está indicada; si no, null.
   - Referencias: todo lo que la factura cite de nuestros documentos ("Su referencia", pedido o compra como 'P00012', relación valorada como 'RV/2026/0001', albarán, obra). Una por elemento, copiada tal cual; [] si no hay ninguna.
4. LÍNEAS DE FACTURA:
   - Extrae cada concepto desglosado con: descripción, cantidad (float), precio_unitario (float), porcentaje_iva (float, ej: 21.0, 10.0, 4.0, 0.0) e importe de línea (subtotal sin impuestos).
   - precio_unitario es el precio antes del descuento. subtotal es el importe de la línea después de los descuentos, sin impuestos.
   - Si no hay líneas claras pero hay una base imponible general, crea una única línea con la descripción general o concepto.
5. IMPUESTOS (IVA E IRPF):
   - Desglosa las bases imponibles y cuotas por cada tipo de IVA.
   - Retención de IRPF: Si aplica retención (ej. profesionales -15%, -7% o alquileres -19%), extrae el porcentaje como número positivo (ej: 15.0) y la cuota retenida.
6. TOTALES:
   - Base imponible total, IVA total, cuota retención IRPF y Total factura a pagar.
7. DATOS BANCARIOS Y PAGO (IBAN SEPA):
   - Si en el documento figura una cuenta bancaria o IBAN para transferencias (ej: ES91 2100 ...), extráelo limpio en "pago.iban" (sin espacios ni guiones, todo en mayúsculas).
   - Extrae también la entidad o banco si aparece en "pago.banco".
8. DOCUMENTOS MULTIPÁGINA Y DETECCIÓN MULTI-FACTURA:
   - Si el archivo contiene 2 o más facturas distintas escaneadas o unidas en un solo archivo:
     * Marca "es_multifactura": true
     * Incluye en la lista "documentos_particionados" cada factura separada con sus propios campos (emisor, factura, lineas, pago) y el array "paginas": [p1, p2, ...] indicando las páginas (base 1) que pertenecen a esa factura concreta.
   - Si el documento contiene solo UNA factura (aunque tenga varias páginas de desglose):
     * Marca "es_multifactura": false y deja "documentos_particionados": []
9. VALIDACIÓN:
   - Si el documento no es una factura válida o es completamente ilegible, marca "es_factura_valida": false y explica el "motivo".

Debes responder ÚNICAMENTE un objeto JSON válido con la siguiente estructura exacta:
{
  "es_factura_valida": true,
  "es_multifactura": false,
  "motivo": "",
  "emisor": {
    "cif": "B12345678",
    "nombre": "Razón Social del Proveedor",
    "direccion": "Calle Ejemplo 12",
    "codigo_postal": "28001",
    "ciudad": "Madrid",
    "pais": "España",
    "telefono": "",
    "email": ""
  },
  "receptor": {
    "cif": "B99999999",
    "nombre": "Nombre del Cliente o Empresa Receptora"
  },
  "factura": {
    "numero": "FAC-2024-001",
    "fecha_emision": "2024-05-15",
    "fecha_vencimiento": "2024-06-15",
    "moneda": "EUR",
    "base_imponible_total": 100.0,
    "iva_total": 21.0,
    "retencion_irpf_porcentaje": 0.0,
    "retencion_irpf_cuota": 0.0,
    "total": 121.0,
    "referencias": ["RV/2026/0001", "P00012", "Obra: Reforma local Calle Mayor 3"]
  },
  "lineas": [
    {
      "descripcion": "Descripción del producto o servicio",
      "cantidad": 1.0,
      "precio_unitario": 100.0,
      "porcentaje_iva": 21.0,
      "subtotal": 100.0
    }
  ],
  "pago": {
    "iban": "ES9121000418450200051332",
    "banco": "CaixaBank"
  },
  "documentos_particionados": []
}
"""


def company_context(company):
    """Quiénes somos, para que no confunda emisor y receptor."""
    if not company or not company.vat:
        return ""
    return (
        f"NUESTRA EMPRESA: {company.name}, CIF {company.vat}. Casi siempre es el "
        "RECEPTOR (factura de proveedor). Si el documento lo emite ella, ponla "
        "como emisor: no inventes ni intercambies emisor y receptor.\n"
    )


class AiOcrService:
    """Servicio para interactuar con la API de Google Gemini para extracción de facturas."""

    @staticmethod
    def _new_session():
        session = requests.Session()
        session.mount(
            "https://",
            HTTPAdapter(
                max_retries=Retry(
                    total=3,
                    backoff_factor=2,
                    status_forcelist=(429, 500, 502, 503, 504),
                    allowed_methods=["POST"],
                    raise_on_status=False,
                )
            ),
        )
        return session

    @staticmethod
    def is_pdf_encrypted(file_bytes):
        """Comprueba si un archivo PDF está protegido con contraseña mediante PyPDF2."""
        if not file_bytes or not file_bytes.startswith(b"%PDF-"):
            return False
        try:
            reader = PyPDF2.PdfFileReader(io.BytesIO(file_bytes), strict=False)
            return bool(getattr(reader, "isEncrypted", False))
        # PyPDF2 1.x no tiene una base común para sus errores de lectura.
        except Exception as e:  # noqa: BLE001
            _logger.warning("No se pudo inspeccionar el cifrado del PDF: %s", e)
            return False

    @staticmethod
    def split_pdf_pages(file_bytes, page_numbers):
        """Extrae un subconjunto de páginas (1-indexadas) de un PDF binario.

        :param file_bytes: Bytes del PDF original
        :param page_numbers: lista de enteros [1, 2, ...]
        :return: bytes del nuevo PDF particionado
        """
        if not file_bytes or not file_bytes.startswith(b"%PDF-") or not page_numbers:
            return file_bytes
        try:
            reader = PyPDF2.PdfFileReader(io.BytesIO(file_bytes), strict=False)
            total_pages = reader.getNumPages()
            writer = PyPDF2.PdfFileWriter()
            added = 0
            for p in page_numbers:
                p_idx = int(p) - 1
                if 0 <= p_idx < total_pages:
                    writer.addPage(reader.getPage(p_idx))
                    added += 1

            if added == 0:
                return file_bytes

            out_stream = io.BytesIO()
            writer.write(out_stream)
            return out_stream.getvalue()
        except Exception as e:
            _logger.exception(
                "Error extrayendo páginas %s del PDF: %s", page_numbers, e
            )
            return file_bytes

    @classmethod
    def _gemini(cls, env, parts, system, timeout, schema=None):
        # sudo justificado: ir.config_parameter es lectura admin-only y la clave
        # Gemini no debe exponerse vía ACL al usuario que sube la factura
        icp = env["ir.config_parameter"].sudo()
        api_key = env["incoespacio.secret"]._get_secret(GEMINI_KEY)
        if not api_key:
            raise UserError(
                "No se ha configurado la clave API de Gemini.\n\n"
                "Por favor, ve a Ajustes > Facturación > sección 'OCR con IA' "
                "e introduce tu clave de Google Gemini para activar la lectura automática."
            )
        model = (
            icp.get_param(MODEL_PARAM, default=DEFAULT_MODEL).strip() or DEFAULT_MODEL
        )
        # Sin thinkingConfig: Flash-Lite piensa lo mínimo por defecto.
        gen_config = {"temperature": 0.1, "response_mime_type": "application/json"}
        if schema:
            gen_config["response_schema"] = schema
        try:
            response = cls._new_session().post(
                GEMINI_API_BASE_URL.format(model=model),
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"parts": parts}],
                    "generationConfig": gen_config,
                },
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                timeout=timeout,
            )
        except requests.exceptions.RequestException as e:
            _logger.exception("Error de conexión con Gemini API tras reintentos: %s", e)
            raise UserError(
                f"Error de conexión con la IA de Google tras reintentos: {e}"
            ) from e
        if response.status_code != 200:
            msg = (
                "Error al procesar la factura con Gemini "
                f"(Código {response.status_code})"
            )
            try:
                msg += ": " + response.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                msg += ": " + (response.text or "")[:200]
            raise UserError(msg)
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        clean = (
            text.strip()
            .removeprefix("```json")
            .removeprefix("```")
            .removesuffix("```")
            .strip()
        )
        return json.loads(clean)

    @classmethod
    def analyze_invoice_document(cls, env, file_bytes, filename="", company=None):
        if cls.is_pdf_encrypted(file_bytes):
            raise UserError(
                "El archivo PDF está protegido con contraseña. "
                "Debe desprotegerse antes de ser procesado por la IA."
            )
        mimetype = guess_mimetype(file_bytes, default="application/pdf")
        b64_data = base64.b64encode(file_bytes).decode("utf-8")
        try:
            parsed = cls._gemini(
                env,
                [
                    {"inline_data": {"mime_type": mimetype, "data": b64_data}},
                    {
                        "text": (
                            "Analiza minuciosamente el documento adjunto "
                            "y extrae todos los datos fiscales en JSON."
                        )
                    },
                ],
                company_context(company or env.company) + INVOICE_PROMPT_SYSTEM,
                45,
                schema=INVOICE_SCHEMA,
            )
        except UserError:
            raise
        except Exception as e:
            _logger.exception("Error parseando el JSON devuelto por Gemini: %s", e)
            raise UserError(f"No se pudo interpretar el resultado de la IA: {e}") from e
        _logger.info(
            "Datos extraídos exitosamente por Gemini para %s: %s",
            filename,
            parsed.get("factura", {}).get("numero"),
        )
        return parsed

    @classmethod
    def complete_json(
        cls,
        env,
        user_prompt,
        system_prompt="Responde únicamente un objeto JSON válido.",
    ):
        """Llamada de texto a Gemini (sin PDF). Devuelve dict o {} si falla."""
        try:
            return cls._gemini(env, [{"text": user_prompt}], system_prompt, 20)
        # Contrato: {} ante cualquier fallo; el OCR de obra sigue sin sugerencia.
        except Exception as e:  # noqa: BLE001
            _logger.warning("complete_json falló: %s", e)
            return {}
