# Obras para probar «comparar entre obras» (docs/asistente-ia-comparar-obras.md,
# sprint 1). SOLO LOCAL, en una base cuyo nombre empiece por "demo".
#
#   docker exec -i demo_asistente_web odoo shell -d demo_asistente --no-http \
#       < scripts/assistant_demo_compare.py
#
#   Para borrarlo:  docker exec -e CMP_BORRAR=1 -i demo_asistente_web ...
#
# 12 obras pequeñas (6 locales y 6 viviendas) importadas de BC3 generados aquí.
# Repiten especialidades con nombres de capítulo distintos, como pasa con los
# BC3 de verdad («CLIMATIZACION», «CLIMA Y EXTRACCION»…), y llevan diferencias
# preparadas a propósito:
#   - albañilería: se desvía en 4 de las 5 obras que la tienen;
#   - pavimento: «Pavimentos Norte» cobra un 25 % más por m² que «Pavimentos Sur»;
#   - en cada familia, un proveedor bueno, uno normal y uno malo (este
#     factura «1 × importe total»), y uno con una sola obra;
#   - climatización: bien en locales, mal en viviendas;
#   - «Local Calle Luna» tiene el mismo presupuesto que «Local Calle Sol» y va peor;
#   - un capítulo que no es de ninguna familia de partida (hostelería) y otro
#     que mezcla dos (carpintería y pintura).
# Se puede relanzar: borra lo que creó la vez anterior (prefijo CMP-).
# ruff: noqa: F821  (env lo pone odoo shell)
import base64
import os
from datetime import date

PREFIX = "CMP-"
if not env.cr.dbname.startswith("demo"):
    raise SystemExit("Solo en bases que empiezan por «demo». No se ha tocado nada.")
env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

# Familia: (nombres de capítulo que se usan, [(partida, unidad, medición, precio)])
FAMILIES = {
    "alba": (["ALBANILERIA", "TABIQUERIA", "ALBANILERIA Y CERRAMIENTOS"], [
        ("Tabique de ladrillo hueco doble", "m2", 40, 34.6),
        ("Trasdosado de placa de yeso", "m2", 30, 29.5),
        ("Enfoscado maestreado de paramento", "m2", 50, 14.8),
    ]),
    "pav": (["PAVIMENTOS", "SUELOS", "SOLADOS"], [
        ("Pavimento porcelanico 60x60", "m2", 60, 42.0),
        ("Rodapie ceramico", "m", 45, 9.5),
    ]),
    "clima": (["CLIMATIZACION", "CLIMA Y EXTRACCION", "CLIMATIZACION DE SALA"], [
        ("Split de pared 3,5 kW", "ud", 2, 980.0),
        ("Conducto de fibra de vidrio", "m2", 25, 32.0),
        ("Rejilla de impulsion", "ud", 6, 48.0),
    ]),
    "pint": (["PINTURA", "ACABADOS DE PINTURA"], [
        ("Pintura plastica lisa en paredes", "m2", 120, 7.8),
        ("Imprimacion selladora", "m2", 120, 2.9),
    ]),
    "elec": (["ELECTRICIDAD", "INSTALACION ELECTRICA"], [
        ("Punto de luz", "ud", 14, 38.0),
        ("Toma de corriente", "ud", 18, 32.0),
        ("Cuadro electrico de local", "ud", 1, 640.0),
    ]),
    "font": (["FONTANERIA", "FONTANERIA Y SANEAMIENTO"], [
        ("Toma de agua fria y caliente", "ud", 6, 85.0),
        ("Desague de PVC", "ud", 6, 46.0),
    ]),
    "mix": (["CARPINTERIA Y PINTURA"], [
        ("Puerta de paso lacada", "ud", 5, 310.0),
        ("Pintura plastica en techos", "m2", 70, 8.4),
    ]),
    "host": (["INSTALACIONES DE HOSTELERIA"], [
        ("Campana extractora industrial", "ud", 1, 2400.0),
        ("Fregadero industrial de dos senos", "ud", 1, 890.0),
    ]),
}
# Proveedores de cada familia (docs/asistente-ia-proveedores.md): el bueno
# trabaja donde la partida va por debajo del objetivo, el normal cerca y el
# malo donde se desvía. El malo factura «1 × importe total», sin medición.
SUPPLIERS = {
    "alba": ("Albañiles Reunidos", "Construcciones Ferrer", "Obras Rápidas Sur"),
    "clima": ("Clima Levante", "Frío Industrial Turia", "Climatizaciones Exprés"),
    "elec": ("Electricidad Turia", "Instalaciones Voltio", "Electro Barato"),
    "font": ("Fontanería Turia", "Fontanería Turia", "Fontanería Turia"),
    "pint": ("Pinturas Mediterráneo", "Pinturas Mediterráneo", "Pinturas Mediterráneo"),
    "mix": ("Pinturas Mediterráneo", "Pinturas Mediterráneo", "Pinturas Mediterráneo"),
    "host": ("Hostelería Equip", "Hostelería Equip", "Hostelería Equip"),
}
# Proveedor que solo trabaja en una obra (pocos datos para fiarse).
ONLY_ONE = {("Vivienda Fuente", "font"): "Fontanería Única"}


def supplier(name, fam, factor):
    if (name, fam) in ONLY_ONE:
        return ONLY_ONE[(name, fam)], False
    good, normal, bad = SUPPLIERS[fam]
    if factor < 0.97:
        return good, False
    if factor < 1.18:
        return normal, False
    return bad, True  # sin medición
PAV_VENDORS = [("Pavimentos Norte", 1.25), ("Pavimentos Sur", 1.0)]
# Obra, tipo, {familia: coste real / objetivo}
OBRAS = [
    ("Local Calle Sol", {"alba": 0.92, "pav": 0.95, "clima": 0.9, "elec": 0.95, "pint": 0.95}),
    ("Local Calle Luna", {"alba": 1.2, "pav": 1.2, "clima": 1.15, "elec": 1.2, "pint": 1.2}),
    ("Local Avenida Puerto", {"alba": 1.3, "clima": 0.9, "font": 0.95, "host": 1.0}),
    ("Local Mercado Central", {"pav": 0.95, "clima": 0.88, "elec": 0.97, "host": 1.05}),
    ("Local Plaza Mayor", {"clima": 0.92, "mix": 0.95, "pint": 0.95}),
    ("Local Ronda Norte", {"pav": 0.95, "elec": 0.95, "font": 0.95}),
    ("Vivienda Rosales", {"alba": 1.3, "pav": 0.95, "clima": 1.25, "font": 0.95}),
    ("Vivienda Olivo", {"alba": 1.35, "clima": 1.3, "pint": 0.95}),
    ("Vivienda Pinar", {"pav": 0.95, "clima": 1.2, "elec": 0.95}),
    ("Vivienda Ribera", {"clima": 1.25, "mix": 0.95, "font": 0.95}),
    ("Vivienda Alameda", {"pav": 0.95, "elec": 0.95, "pint": 0.95}),
    ("Vivienda Fuente", {"font": 0.95, "pint": 0.95, "mix": 0.95}),
]
CERTS = [(0.4, date(2026, 10, 20)), (0.75, date(2026, 11, 20))]
# Dirección de cada obra (su «Dirección de entrega»): la zona para IncoBot.
CITIES = {
    "Local Calle Sol": ("Valencia", "V"), "Local Calle Luna": ("Valencia", "V"),
    "Local Avenida Puerto": ("Valencia", "V"), "Local Mercado Central": ("Alicante", "A"),
    "Local Plaza Mayor": ("Alicante", "A"), "Local Ronda Norte": ("Alicante", "A"),
    "Vivienda Rosales": ("Castellón de la Plana", "CS"), "Vivienda Olivo": ("Castellón de la Plana", "CS"),
    "Vivienda Pinar": ("Castellón de la Plana", "CS"), "Vivienda Ribera": ("Valencia", "V"),
    "Vivienda Alameda": ("Valencia", "V"), "Vivienda Fuente": ("Valencia", "V"),
}


def partner(name, **extra):
    name = "[CMP] " + name
    found = env["res.partner"].with_context(active_test=False).search(
        [("name", "=", name)], limit=1)
    if found:
        found.write(dict(extra, active=True))
        return found
    return env["res.partner"].create(dict({"name": name, "is_company": True}, **extra))


def cleanup():
    orders = env["sale.order"].search([("client_order_ref", "=like", PREFIX + "%")])
    moves = env["account.move"].search([("ref", "=like", PREFIX + "%")])
    moves |= orders.certification_ids.invoice_id
    moves.filtered(lambda m: m.state != "draft").button_draft()
    moves.with_context(force_delete=True).unlink()
    certs = orders.certification_ids
    certs.write({"state": "draft", "invoice_id": False})
    certs.unlink()
    projects = orders.project_id
    orders.filtered(lambda o: o.state != "cancel")._action_cancel()
    orders.unlink()
    projects.unlink()
    env["res.partner"].search([("name", "=like", "[CMP] %")]).write({"active": False})
    env.cr.commit()
    print("Borrado: %d obras, %d facturas" % (len(orders), len(moves)))


def bc3(title, families, number):
    chapters = []
    for index, fam in enumerate(families, start=1):
        names, items = FAMILIES[fam]
        chapters.append(("%02d" % index, names[number % len(names)], items))
    out = ["~V|INCOESPACIO|FIEBDC-3/2002|%s||ANSI|" % title,
           "~C|OBRA##||%s|0||" % title,
           "~D|OBRA##|%s|" % "".join("%s\\1\\1\\" % code for code, _n, _i in chapters)]
    for code, name, items in chapters:
        sub = code + ".01"
        out.append("~C|%s#||%s|0||" % (code, name))
        out.append("~D|%s#|%s\\1\\1\\|" % (code, sub))
        out.append("~C|%s#||%s|0||" % (sub, name.capitalize()))
        children = []
        for k, (desc, unit, qty, price) in enumerate(items, start=1):
            item = "%s.%02d" % (sub, k)
            children.append("%s\\1\\%s\\" % (item, qty))
            out.append("~C|%s|%s|%s|%s||" % (item, unit, desc, price))
        out.append("~D|%s#|%s|" % (sub, "".join(children)))
    return "\r\n".join(out).encode("ascii")


def family_of(line, families):
    # El capítulo de la partida por su código BC3: «03.01.02» es el tercero.
    return families[int((line.bc3_code or "01").split(".")[0]) - 1]


def load(number, name, factors, client, jefes, product):
    families = list(factors)
    wizard = env["bc3.import.wizard"].create({
        "bc3_file": base64.b64encode(bc3(name.upper(), families, number)),
        "bc3_file_name": "cmp%02d.bc3" % number,
        "partner_id": client.id,
        "create_products": False,
    })
    wizard.do_action()
    order = wizard.sale_id
    order.write({"client_order_ref": "%s%02d" % (PREFIX, number), "planned_percent": 20})
    order.action_confirm()
    order.project_id.write({"name": name, "user_id": jefes[number % len(jefes)].id})
    city, state = CITIES[name]
    order.partner_shipping_id = env["res.partner"].create({
        "name": "Obra " + name, "type": "delivery", "parent_id": client.id, "city": city,
        "state_id": env["res.country.state"].search(
            [("country_id.code", "=", "ES"), ("code", "=", state)], limit=1).id,
    })
    for share, when in CERTS:
        order.action_create_certification()
        cert = order.certification_ids.sorted("number")[-1]
        cert.date = when
        for line in cert.line_ids.filtered(lambda l: not l.display_type):
            line.qty_origin = round(line.sale_order_line_id.product_uom_qty * share, 2)
        cert.action_confirm()
        cert.action_create_invoice()
        cert.invoice_id.write({"invoice_date": when, "ref": PREFIX + cert.name,
                               "invoice_date_due": when})
        cert.invoice_id.action_post()
    order.invalidate_recordset()
    by_vendor = {}
    pav_vendor, pav_price = PAV_VENDORS[number % 2]
    for line in order.order_line.filtered(lambda l: not l.display_type):
        fam = family_of(line, families)
        done = line.qty_cert_origin
        if fam == "pav":
            # Más material del previsto (el factor) al precio de cada proveedor.
            vendor, qty, price = pav_vendor, done * factors[fam], line.price_planned * pav_price
        else:
            vendor, lump = supplier(order.project_id.name, fam, factors[fam])
            qty, price = done, line.price_planned * factors[fam]
            if lump:
                qty, price = 1, qty * price
        by_vendor.setdefault(vendor, []).append((0, 0, {
            "product_id": product.id, "name": line.name[:60],
            "quantity": round(qty, 2), "price_unit": round(price, 2),
            "tax_ids": [(6, 0, [])], "construction_line_id": line.id,
        }))
    for index, (vendor, lines) in enumerate(sorted(by_vendor.items())):
        move = env["account.move"].create({
            "move_type": "in_invoice", "partner_id": partner(vendor, supplier_rank=1).id,
            "ref": "%s%02d-F%d" % (PREFIX, number, index), "invoice_date": date(2026, 11, 25),
            "invoice_date_due": date(2026, 12, 25), "project_id": order.project_id.id,
            "invoice_line_ids": lines,
        })
        move.action_post()
    return order


cleanup()
if os.environ.get("CMP_BORRAR"):
    raise SystemExit
product = env["product.product"].search([("default_code", "=", "DEMO-MAT")], limit=1)
if not product:
    raise SystemExit("Falta el producto DEMO-MAT: lanza antes assistant_demo_data.py")
jefes = env["res.users"].search([("login", "in", ("demo.jefe1", "demo.jefe2"))])
client = partner("Cliente comparar", customer_rank=1)
orders = env["sale.order"]
for number, (name, factors) in enumerate(OBRAS, start=1):
    orders |= load(number, name, factors, client, jefes, product)
    env.cr.commit()
env.invalidate_all()
for order in orders:
    print("%-22s certificado %9.2f · coste %9.2f · desviación %9.2f · margen %9.2f" % (
        order.project_id.name, order.amount_certified_origin, order.amount_job_cost,
        order.amount_cost_deviation, order.amount_job_margin))
print("Hecho.")
