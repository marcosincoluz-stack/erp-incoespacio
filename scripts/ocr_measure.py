# Medir dónde falla el OCR (docs/ocr-mejoras-lectura.md, sprint 1). Solo lee.
#
#   docker exec -i <contenedor> odoo shell -d <base> --no-http < scripts/ocr_measure.py
#
# Para cada factura de proveedor leída por el OCR y ya contabilizada (es decir,
# revisada por una persona), compara lo que leyó el OCR (ocr_raw_extracted_json)
# con cómo quedó. Saca el % de acierto de cada campo, las facturas con más
# fallos y cuántas acabaron «Pendiente de revisar» y por qué.
# Para que los números valgan hacen falta unas semanas de facturas reales.
# ruff: noqa: F821  (env lo pone odoo shell)
import json
import re
from collections import Counter

E = env(su=True)
Move = E["account.move"]
DOMAIN = [
    ("move_type", "in", ("in_invoice", "in_refund")),
    ("ocr_raw_extracted_json", "!=", False),
]
FIELDS = ["proveedor", "número", "fecha", "total", "líneas", "vencimiento"]


def vat(text):
    text = re.sub(r"[^A-Za-z0-9]", "", str(text or "")).upper()
    return text[2:] if text.startswith("ES") and len(text) > 2 else text


def num(value):
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def near(a, b):
    """Iguales a 1 céntimo (el IVA redondeado por línea o en total difiere en 1)."""
    return round(abs(a - b), 2) <= 0.01


def compare(move, data):
    """{campo: True si acertó, False si falló}; sin el campo si no se puede medir."""
    fac, emisor, lines = (
        data.get("factura") or {},
        data.get("emisor") or {},
        data.get("lineas") or [],
    )
    product_lines = move.invoice_line_ids.filtered(
        lambda l: l.display_type == "product"
    )
    result = {}
    if emisor.get("cif") and move.partner_id.vat:
        result["proveedor"] = vat(emisor["cif"]) == vat(move.partner_id.vat)
    if fac.get("numero"):
        result["número"] = str(fac["numero"]).strip() == (move.ref or "").strip()
    if fac.get("fecha_emision") and move.invoice_date:
        result["fecha"] = str(fac["fecha_emision"])[:10] == str(move.invoice_date)
    if num(fac.get("total")):
        result["total"] = near(num(fac["total"]), move.amount_total)
    if lines:
        same_count = len(lines) == len(product_lines)
        same_sum = near(sum(num(l.get("subtotal")) for l in lines), move.amount_untaxed)
        result["líneas"] = same_count and same_sum
    if fac.get("fecha_vencimiento") and move.invoice_date_due:
        result["vencimiento"] = str(fac["fecha_vencimiento"])[:10] == str(
            move.invoice_date_due
        )
    return result


posted = Move.search(DOMAIN + [("state", "=", "posted")])
hits, tries, worst = Counter(), Counter(), []
for move in posted:
    try:
        data = json.loads(move.ocr_raw_extracted_json)
    except ValueError:
        continue
    if data.get("es_multifactura"):
        continue  # cada trozo es otra factura: no se compara con esta
    result = compare(move, data)
    for field, ok in result.items():
        tries[field] += 1
        hits[field] += ok
    failed = [field for field, ok in result.items() if not ok]
    if failed:
        worst.append((len(failed), move, failed))

print("Facturas leídas por el OCR y contabilizadas: %d" % len(posted))
print("\n%-12s %8s %8s" % ("campo", "acierto", "medidas"))
for field in FIELDS:
    if tries[field]:
        print(
            "%-12s %7.1f%% %8d"
            % (field, hits[field] * 100.0 / tries[field], tries[field])
        )
print("\nFacturas con más fallos:")
for _count, move, failed in sorted(worst, key=lambda w: -w[0])[:10]:
    print(
        "  %-18s %-30s %s"
        % (move.ref or move.name, (move.partner_id.name or "")[:30], ", ".join(failed))
    )
vendors = Counter(move.partner_id.name for _c, move, _f in worst)
if vendors:
    print(
        "\nProveedores con más facturas con fallos:",
        ", ".join("%s (%d)" % v for v in vendors.most_common(5)),
    )
if "ocr_review_reason" in Move._fields:
    review = Move.search(DOMAIN + [("ocr_status", "=", "review")])
    labels = dict(Move._fields["ocr_review_reason"]._description_selection(E))
    reasons = Counter(
        labels.get(m.ocr_review_reason, m.ocr_review_reason or "sin motivo")
        for m in review
    )
    print("\nPendientes de revisar ahora: %d %s" % (len(review), dict(reasons)))
errors = Move.search_count(DOMAIN + [("ocr_status", "=", "error")])
print("Con error de OCR: %d" % errors)
