{
    "name": "Incoespacio: Medir por zonas en el móvil",
    "summary": "En cada partida, el jefe de obra mide por zonas con Uds, largo, "
    "ancho, alto y % hecho, con una nota por línea; el total se calcula solo",
    "version": "17.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": ["incoespacio_construction_purchase_measure_app"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/purchase_measure_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "incoespacio_construction_purchase_measure_breakdown/static/src/breakdown.js",
            "incoespacio_construction_purchase_measure_breakdown/static/src/breakdown.xml",
            "incoespacio_construction_purchase_measure_breakdown/static/src/breakdown.scss",
        ],
    },
    "installable": True,
    "application": False,
}
