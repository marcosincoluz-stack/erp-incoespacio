# Mide las herramientas de IncoBot sin Gemini (docs/asistente-ia-rendimiento.md,
# sprint 1): tiempo y consultas SQL de cada llamada típica, con caché fría (como
# en el cron, que contesta cada pregunta en una transacción nueva), para un
# usuario con Facturación y otro sin ella. Todo se deshace al acabar.
#
#   docker exec -i demo_asistente_web odoo shell -d demo_asistente --no-http \
#       < scripts/assistant_bench.py
#
# Necesita los datos de scripts/assistant_demo_volume.py (obras «VOL Obra»).
# ruff: noqa: F821  (env lo pone odoo shell)
import json
import os
import time

E = env(su=True)
Users = E["res.users"]
elena = Users.search([("login", "=", "demo.direccion")])
pedro = Users.search([("login", "=", "demo.jefe1")])
FULL = "account.group_account_invoice"
# En la demo todos tienen Facturación: un jefe de obra sin ella, solo para
# medir (se deshace al acabar).
full = E.ref(FULL)
pedro = Users.with_context(no_reset_password=True).create({
    "name": "Jefe sin Facturación", "login": "bench.sin.facturacion",
    "groups_id": [(6, 0, pedro.groups_id.filtered(
        lambda g: g != full and full not in g.trans_implied_ids).ids)],
})
BIG = "VOL Obra 01"  # 3.000 partidas
MID = "VOL Obra 03"  # 800 partidas


def f(campo, operador, valor):
    return {"campo": campo, "operador": operador, "valor": valor}


on_big = [f("obra", "contiene", BIG)]
CASES = [
    ("obras: lista", "consultar", {"que": "obras", "limite": 20}),
    ("obras: por margen", "consultar",
     {"que": "obras", "orden": "margen", "descendente": True, "limite": 10}),
    ("partidas: obra 3.000", "consultar", {"que": "partidas", "filtros": on_big, "limite": 50}),
    ("partidas: obra 800", "consultar",
     {"que": "partidas", "filtros": [f("obra", "contiene", MID)], "limite": 50}),
    ("partidas: por desviación", "consultar",
     {"que": "partidas", "filtros": on_big, "orden": "desviacion", "descendente": False,
      "limite": 10}),
    ("partidas: por capítulo", "consultar",
     {"que": "partidas", "filtros": on_big, "agrupar": "capitulo",
      "sumar": ["coste", "desviacion"]}),
    ("partidas: un capítulo", "consultar",
     {"que": "partidas", "filtros": on_big + [f("capitulo", "contiene", "alban")],
      "limite": 20}),
    ("partidas: entre obras", "consultar",
     {"que": "partidas", "filtros": [f("descripcion", "contiene", "Tabique alban")],
      "orden": "precio_real", "descendente": True, "limite": 10}),
    ("gastos: por proveedor", "consultar",
     {"que": "gastos", "filtros": on_big, "agrupar": "proveedor", "sumar": ["importe"]}),
    ("gastos: sin partida", "consultar",
     {"que": "gastos", "filtros": on_big + [f("partida", "vacio", "si")], "limite": 50}),
    ("compras por partida", "consultar",
     {"que": "compras_partidas", "filtros": on_big, "limite": 50}),
    ("certificado por mes", "consultar",
     {"que": "certificaciones_partidas", "filtros": on_big, "agrupar": "fecha:mes",
      "sumar": ["importe_periodo"]}),
    ("facturas vencidas por cliente", "consultar",
     {"que": "facturas", "filtros": [f("tipo", "=", "out_invoice"), f("estado", "=", "posted"),
                                     f("pendiente", ">", "0"),
                                     f("vencimiento", "<", "2026-11-29")],
      "agrupar": "empresa", "sumar": ["pendiente"]}),
    ("contactos: por cobrar", "consultar",
     {"que": "contactos", "orden": "por_cobrar", "descendente": True, "limite": 10}),
    # Comparar entre obras (docs/asistente-ia-comparar-obras.md).
    ("comparar: familia × obra (todas)", "consultar",
     {"que": "partidas", "agrupar": "familia,obra", "sumar": ["desviacion"]}),
    ("comparar: una familia por obra", "consultar",
     {"que": "partidas", "filtros": [f("familia", "contiene", "alban")], "agrupar": "obra",
      "sumar": ["desviacion"]}),
    ("comparar: obras por desviación %", "consultar",
     {"que": "obras", "orden": "desviacion_pct", "descendente": False, "limite": 10}),
    ("precios: proveedores de una familia", "consultar",
     {"que": "gastos", "filtros": [f("familia", "contiene", "paviment")],
      "agrupar": "proveedor", "sumar": ["importe"]}),
    # Proveedores frente al objetivo (docs/asistente-ia-proveedores.md).
    ("proveedores de una familia vs objetivo", "consultar",
     {"que": "gastos", "filtros": [f("familia", "contiene", "alban")],
      "agrupar": "proveedor", "sumar": ["importe"]}),
    ("proveedores × familia (toda la empresa)", "consultar",
     {"que": "gastos", "agrupar": "familia,proveedor", "sumar": ["importe"]}),
    ("resumen_obra", "resumen_obra", {"obra": BIG}),
    ("mis_avisos", "mis_avisos", {}),
]


def summary(reply):
    if "error" in reply:
        return "error: " + str(reply["error"])[:70]
    result = reply.get("result")
    if not isinstance(result, dict):
        return "ok"
    if "grupos" in result:
        return "%d grupos de %s" % (len(result["grupos"]), result.get("total"))
    if "filas" in result:
        return "%d filas de %s" % (len(result["filas"]), result.get("total"))
    return "ok"


def run(user, tool, args):
    question = E["assistant.ai.question"].create({"user_id": user.id, "text": "bench"})
    tools = question._tools()
    E.flush_all()
    E.invalidate_all()  # caché fría, como en una pregunta nueva
    before = E.cr.sql_log_count
    start = time.perf_counter()
    reply = question._run_tool(tools, tool, json.loads(json.dumps(args)))
    seconds = time.perf_counter() - start
    return seconds, E.cr.sql_log_count - before, summary(reply)


print("Usuarios: %s (Facturación %s), %s (Facturación %s)" % (
    elena.name, elena.has_group(FULL), pedro.name, pedro.has_group(FULL)))
print("%-30s %-8s %7s %7s  %s" % ("consulta", "usuario", "seg", "SQL", "resultado"))
slow = []
for name, tool, args in CASES:
    for user, label in ((elena, "dirección"), (pedro, "jefe")):
        seconds, queries, text = run(user, tool, args)
        mark = " <-- lento" if seconds > 2 else ""
        if seconds > 2:
            slow.append((name, label, seconds))
        print("%-30s %-8s %7.2f %7d  %s%s" % (name, label, seconds, queries, text, mark),
              flush=True)

# La pestaña Márgenes de la obra grande, como la abre la dirección.
order = E["sale.order"].search([("project_id.name", "ilike", BIG)], limit=1)
E.invalidate_all()
before, start = E.cr.sql_log_count, time.perf_counter()
order.with_user(elena).read(["amount_job_cost", "amount_margin_real", "amount_cost_deviation",
                             "amount_cost_forecast"])
lines = order.order_line.with_user(elena)
lines.read(["amount_vendor_cost", "amount_cost_deviation", "amount_margin",
            "amount_cost_forecast", "amount_po_cost"])
print("%-30s %-8s %7.2f %7d  %d líneas" % ("pestaña Márgenes (obra 3.000)", "dirección",
      time.perf_counter() - start, E.cr.sql_log_count - before, len(lines)))
print("Lentas (> 2 s): %d" % len(slow))

# Con BENCH_GEMINI=1, también preguntas enteras (unos 0,05 € de Gemini).
QUESTIONS = [
    "¿Qué obra tiene más margen?",
    "¿Cuánto llevamos gastado en la %s y con qué proveedores?" % BIG,
    "¿Qué capítulo va peor en la %s?" % BIG,
    "¿Por qué va mal la partida con más desviación de la %s?" % BIG,
    "¿Qué facturas de cliente están vencidas y cuánto suman?",
]
if os.environ.get("BENCH_GEMINI"):
    print("\n%-70s %6s %6s" % ("pregunta", "seg", "€"))
    for text in QUESTIONS:
        question = E["assistant.ai.question"].create({"user_id": elena.id, "text": text})
        E.invalidate_all()
        start = time.perf_counter()
        answer, usage = question._ask()
        print("%-70s %6.1f %6.4f" % (text[:70], time.perf_counter() - start, usage["cost"]))
        print("    " + answer.replace("\n", " ")[:220], flush=True)
E.cr.rollback()
