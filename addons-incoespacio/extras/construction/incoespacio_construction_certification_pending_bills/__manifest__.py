{
    "name": "Incoespacio: Facturas de proveedor sin certificar",
    "summary": "Avisar en la certificación de las facturas de la obra aún no cubiertas",
    "version": "17.0.1.1.0",
    "category": "Accounting/Sales",
    "author": "Incoespacio",
    "license": "LGPL-3",
    # construction_cost: la partida de cada línea de factura (construction_line_id).
    "depends": ["incoespacio_construction_cost"],
    "data": [
        "views/construction_certification_views.xml",
        "views/account_move_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
