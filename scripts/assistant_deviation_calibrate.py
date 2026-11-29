# Calibrar el aviso de obra que se desvía (docs/asistente-avisos-desviacion.md,
# sprint 1): qué obras avisarían con cada juego de umbrales. Solo lee.
#
#   docker exec -i demo_asistente_web odoo shell -d demo_asistente --no-http \
#       < scripts/assistant_deviation_calibrate.py
# ruff: noqa: F821  (env lo pone odoo shell)
E = env(su=True)
orders = E["sale.order"].search(
    [("state", "=", "sale"), ("project_id", "!=", False), ("project_id.active", "=", True)]
)
# (nombre, % de desviación, € de desviación, avance mínimo %)
SETS = [("estricto", -15, 2000, 30), ("propuesto", -10, 1000, 20), ("laxo", -5, 500, 10)]

rows = []
for order in orders:
    done = order.amount_planned_done
    dev = order.amount_cost_deviation
    pct = dev / done * 100 if done else 0.0
    forecast = order.amount_margin_forecast
    rows.append((order.project_id.name, order.progress_percent, dev, pct, forecast, done))

print("%-30s %7s %10s %7s %12s  %s" % ("obra", "avance", "desv €", "desv %", "margen prev", " ".join(n[:4] for n, *_ in SETS)))
counts = {name: 0 for name, *_ in SETS}
loss = 0
for name, progress, dev, pct, forecast, done in sorted(rows, key=lambda r: r[3]):
    marks = []
    for set_name, max_pct, min_eur, min_progress in SETS:
        hit = (done and pct <= max_pct and -dev >= min_eur and progress >= min_progress) or forecast < 0
        counts[set_name] += bool(hit)
        marks.append(" sí " if hit else "  · ")
    loss += forecast < 0
    print("%-30s %6.0f%% %10.0f %6.1f%% %12.0f  %s" % (name[:30], progress, dev, pct, forecast, "".join(marks)))
print("\nobras en marcha: %d · van a perder dinero (margen previsto < 0): %d" % (len(rows), loss))
for name, max_pct, min_eur, min_progress in SETS:
    print("%-10s (desv ≤ %d %%, ≥ %d €, avance ≥ %d %%, o pérdida prevista): %d obras" % (
        name, max_pct, min_eur, min_progress, counts[name]))
