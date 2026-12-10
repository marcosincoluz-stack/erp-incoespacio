{
    "name": "Incoespacio: Pantalla de medir en el móvil",
    "summary": "El jefe de obra mide en una sola pantalla: sus obras, cada "
    "proveedor plegable y la cantidad en la misma fila",
    "version": "17.0.1.1.0",
    "category": "Inventory/Purchase",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": ["incoespacio_construction_purchase_measure_mobile"],
    "data": [
        "views/measure_app_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "incoespacio_construction_purchase_measure_app/static/src/measure_app.js",
            "incoespacio_construction_purchase_measure_app/static/src/measure_app.xml",
            "incoespacio_construction_purchase_measure_app/static/src/measure_app.scss",
            "incoespacio_construction_purchase_measure_app/static/src/mobile_home.js",
        ],
    },
    "installable": True,
    "application": False,
}
