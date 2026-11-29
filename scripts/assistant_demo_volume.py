# Datos de volumen para medir IncoBot (docs/asistente-ia-rendimiento.md,
# sprint 1). SOLO LOCAL, en una base cuyo nombre empiece por "demo".
#
#   docker exec -i demo_asistente_web odoo shell -d demo_asistente --no-http \
#       < scripts/assistant_demo_volume.py
#
#   Para borrarlo todo:  docker exec -e VOL_BORRAR=1 -i demo_asistente_web ...
#
# Crea, con prefijo VOL- para poder borrarlo:
#   - 40 obras importadas de BC3 generados aquí (de 50 a 3.000 partidas, con
#     capítulos y subcapítulos), con coste objetivo;
#   - de 3 a 6 certificaciones facturadas por obra;
#   - unas 5.000 líneas de factura de proveedor (15 % sin partida) y unas
#     2.000 líneas de pedidos de compra confirmados;
#   - facturas de cliente sueltas hasta unas 1.500 en total, con cobros;
#   - unos 500 contactos.
# Tarda bastante (decenas de minutos): guarda obra a obra.
# ruff: noqa: F821  (env lo pone odoo shell)
import base64
import os
import random
from datetime import date, timedelta

PREFIX = "VOL-"
SIZES = [3000, 1500, 800] + [50 + 10 * i for i in range(37)]  # 40 obras
BILL_LINES, PO_LINES, OUT_INVOICES, PARTNERS = 5000, 2000, 1500, 500
CHAPTERS = [
    "DEMOLICIONES", "MOVIMIENTO DE TIERRAS", "CIMENTACION", "ESTRUCTURA",
    "ALBANILERIA", "CUBIERTAS", "AISLAMIENTOS", "REVESTIMIENTOS", "PAVIMENTOS",
    "CARPINTERIA", "FONTANERIA", "ELECTRICIDAD", "CLIMATIZACION", "PINTURA",
    "SEGURIDAD Y SALUD",
]
WORK = ["Tabique", "Enfoscado", "Solado", "Alicatado", "Falso techo", "Punto de luz",
        "Toma de agua", "Pintura plastica", "Hormigon", "Impermeabilizacion"]
UNITS = ["m2", "m", "ud", "m3", "kg"]
START = date(2026, 3, 2)
if os.environ.get("VOL_PRUEBA"):  # prueba rápida del script: 2 obras pequeñas
    SIZES, BILL_LINES, PO_LINES, OUT_INVOICES, PARTNERS = [60, 50], 40, 20, 30, 170

rnd = random.Random(2026)
if not env.cr.dbname.startswith("demo"):
    raise SystemExit("Solo en bases que empiezan por «demo». No se ha tocado nada.")
env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))


def cleanup():
    orders = env["sale.order"].search([("client_order_ref", "=like", PREFIX + "%")])
    moves = env["account.move"].search([("ref", "=like", PREFIX + "%")])
    moves |= orders.certification_ids.invoice_id
    payments = env["account.payment"].search([("partner_id.name", "=like", "[VOL] %")])
    payments.filtered(lambda p: p.state != "draft").action_draft()
    payments.unlink()
    moves.filtered(lambda m: m.state != "draft").button_draft()
    moves.with_context(force_delete=True).unlink()
    pos = env["purchase.order"].search([("partner_ref", "=like", PREFIX + "%")])
    pos.button_cancel()
    pos.unlink()
    certs = orders.certification_ids
    certs.write({"state": "draft", "invoice_id": False})
    certs.unlink()
    projects = orders.project_id
    orders.filtered(lambda o: o.state != "cancel")._action_cancel()
    orders.unlink()
    projects.unlink()
    partners = env["res.partner"].search([("name", "=like", "[VOL] %")])
    partners.write({"active": False})  # pueden tener apuntes: se archivan
    env.cr.commit()
    print("Borrado: %d obras, %d facturas, %d pedidos, %d pagos, %d contactos"
          % (len(orders), len(moves), len(pos), len(payments), len(partners)))


def partner(name, **extra):
    name = "[VOL] " + name
    found = env["res.partner"].with_context(active_test=False).search(
        [("name", "=", name)], limit=1)
    if found:
        found.write(dict(extra, active=True))
        return found
    return env["res.partner"].create(dict({"name": name, "is_company": True}, **extra))


def bc3(title, size):
    """BC3 de 'size' partidas en capítulos y subcapítulos (formato de pruebas/obras)."""
    chapters = rnd.sample(CHAPTERS, min(len(CHAPTERS), max(3, size // 40)))
    per_chapter = [size // len(chapters)] * len(chapters)
    per_chapter[0] += size - sum(per_chapter)
    out = ["~V|INCOESPACIO|FIEBDC-3/2002|%s||ANSI|" % title,
           "~C|OBRA##||%s|0||" % title,
           "~D|OBRA##|%s|" % "".join("%02d\\1\\1\\" % (i + 1)
                                       for i in range(len(chapters)))]
    for c, (name, count) in enumerate(zip(chapters, per_chapter), start=1):
        subs = max(1, count // 25)
        out.append("~C|%02d#||%s|0||" % (c, name))
        out.append("~D|%02d#|%s|" % (c, "".join("%02d.%02d\\1\\1\\" % (c, s + 1)
                                                for s in range(subs))))
        items = [count // subs] * subs
        items[0] += count - sum(items)
        for s, n in enumerate(items, start=1):
            code = "%02d.%02d" % (c, s)
            out.append("~C|%s#||%s %d|0||" % (code, name.capitalize(), s))
            children = []
            for k in range(1, n + 1):
                item = "%s.%03d" % (code, k)
                qty = round(rnd.uniform(1, 120), 2)
                price = round(rnd.uniform(8, 450), 2)
                children.append("%s\\1\\%s\\" % (item, qty))
                out.append("~C|%s|%s|%s %s %d|%s||" % (
                    item, rnd.choice(UNITS), rnd.choice(WORK), name.lower(), k, price))
            out.append("~D|%s#|%s|" % (code, "".join(children)))
    return "\r\n".join(out).encode("ascii")


def import_obra(number, size, client, jefes):
    title = "OBRA VOLUMEN %02d" % number
    wizard = env["bc3.import.wizard"].create({
        "bc3_file": base64.b64encode(bc3(title, size)),
        "bc3_file_name": "vol%02d.bc3" % number,
        "partner_id": client.id,
        "create_products": False,
    })
    wizard.do_action()
    order = wizard.sale_id
    order.write({"client_order_ref": "%s%02d" % (PREFIX, number),
                 "planned_percent": rnd.choice([15, 18, 20, 22, 25])})
    order.action_confirm()
    order.project_id.write({"name": "VOL Obra %02d (%d partidas)" % (number, size),
                            "user_id": rnd.choice(jefes).id})
    return order


def certify(order, shares):
    lines = order.order_line.filtered(lambda l: not l.display_type)
    speed = {line.id: rnd.uniform(0.6, 1.3) for line in lines}
    for index, share in enumerate(shares):
        when = START + timedelta(days=30 * (index + 1))
        order.action_create_certification()
        cert = order.certification_ids.sorted("number")[-1]
        cert.date = when
        for line in cert.line_ids.filtered(lambda l: not l.display_type):
            sol = line.sale_order_line_id
            ratio = min(1.0, share * speed.get(sol.id, 1.0))
            line.qty_origin = round(sol.product_uom_qty * ratio, 2)
        cert.action_confirm()
        cert.action_create_invoice()
        cert.invoice_id.write({"invoice_date": when, "ref": PREFIX + cert.name,
                               "invoice_date_due": when + timedelta(days=30)})
        cert.invoice_id.action_post()


def bills(order, vendors, n_lines, product):
    lines = order.order_line.filtered(lambda l: not l.display_type)
    number = 0
    while n_lines > 0:
        chunk = min(10, n_lines)
        n_lines -= chunk
        number += 1
        when = START + timedelta(days=rnd.randint(20, 260))
        vals = []
        for _i in range(chunk):
            line = rnd.choice(lines)
            imputed = rnd.random() > 0.15
            vals.append((0, 0, {
                "product_id": product.id,
                "name": line.name[:60],
                # Una factura por partida, más o menos lo que lleva hecho.
                "quantity": round(line.product_uom_qty * rnd.uniform(0.3, 0.9), 2),
                "price_unit": round((line.price_planned or 10) * rnd.uniform(0.7, 1.4), 2),
                "tax_ids": [(6, 0, [])],
                "construction_line_id": line.id if imputed else False,
            }))
        move = env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": rnd.choice(vendors).id,
            "ref": "%s%s-F%03d" % (PREFIX, order.client_order_ref[-2:], number),
            "invoice_date": when,
            "invoice_date_due": when + timedelta(days=30),
            "project_id": order.project_id.id,
            "invoice_line_ids": vals,
        })
        move.action_post()


def purchases(order, vendors, n_lines, product):
    lines = order.order_line.filtered(lambda l: not l.display_type)
    number = 0
    while n_lines > 0:
        chunk = min(10, n_lines)
        n_lines -= chunk
        number += 1
        po = env["purchase.order"].create({
            "partner_id": rnd.choice(vendors).id,
            "partner_ref": "%s%s-P%03d" % (PREFIX, order.client_order_ref[-2:], number),
            "project_id": order.project_id.id,
            "order_line": [(0, 0, {
                "product_id": product.id,
                "name": line.name[:60],
                "product_qty": round(line.product_uom_qty * rnd.uniform(0.2, 0.6), 2),
                "price_unit": round((line.price_planned or 10) * rnd.uniform(0.8, 1.3), 2),
                "taxes_id": [(6, 0, [])],
                "construction_line_id": line.id,
            }) for line in rnd.sample(list(lines), min(chunk, len(lines)))],
        })
        po.button_confirm()


def post_and_collect(moves):
    moves.action_post()
    pay = moves.filtered(lambda m: rnd.random() < 0.4)
    if pay:
        env["account.payment.register"].with_context(
            active_model="account.move", active_ids=pay.ids
        ).create({"group_payment": False, "communication": PREFIX + "cobro"})._create_payments()
    env.cr.commit()


def loose_invoices(clients, count, product):
    moves = env["account.move"]
    for number in range(1, count + 1):
        when = START + timedelta(days=rnd.randint(0, 270))
        moves |= env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": rnd.choice(clients).id,
            "ref": "%sV%04d" % (PREFIX, number),
            "invoice_date": when,
            # Sin plazo de pago Odoo pone hoy: vencimiento a 30 días.
            "invoice_date_due": when + timedelta(days=30),
            "invoice_line_ids": [(0, 0, {
                "product_id": product.id,
                "name": "Trabajos varios",
                "quantity": 1,
                "price_unit": round(rnd.uniform(200, 9000), 2),
                "tax_ids": [(6, 0, [])],
            }) for _i in range(rnd.randint(1, 3))],
        })
        if number % 100 == 0:
            post_and_collect(moves)
            moves = env["account.move"]
    post_and_collect(moves)


if os.environ.get("VOL_BORRAR"):
    cleanup()
    raise SystemExit
cleanup()
product = env["product.product"].search([("default_code", "=", "DEMO-MAT")], limit=1)
if not product:
    raise SystemExit("Falta el producto DEMO-MAT: lanza antes assistant_demo_data.py")
product.write({"purchase_ok": True, "purchase_method": "purchase"})
jefes = env["res.users"].search([("login", "in", ("demo.jefe1", "demo.jefe2"))])
vendors = [partner("Proveedor %02d" % i, supplier_rank=1) for i in range(1, 61)]
clients = [partner("Cliente %03d" % i, customer_rank=1) for i in range(1, 101)]
for i in range(1, PARTNERS - len(vendors) - len(clients) + 1):
    partner("Contacto %03d" % i, customer_rank=1, is_company=rnd.random() < 0.5,
            city=rnd.choice(["Valencia", "Madrid", "Alicante", "Castellón"]))
env.cr.commit()
total = sum(SIZES)
for number, size in enumerate(SIZES, start=1):
    order = import_obra(number, size, rnd.choice(clients), jefes)
    certify(order, sorted(rnd.uniform(0.1, 0.95) for _i in range(rnd.randint(3, 6))))
    bills(order, vendors, max(10, BILL_LINES * size // total), product)
    purchases(order, vendors, max(5, PO_LINES * size // total), product)
    env.cr.commit()
    print("Obra %02d: %d partidas" % (number, size), flush=True)
done = env["account.move"].search_count(
    [("ref", "=like", PREFIX + "%"), ("move_type", "=", "out_invoice")])
loose_invoices(clients, max(0, OUT_INVOICES - done), product)
env.cr.commit()
print("Hecho.")
