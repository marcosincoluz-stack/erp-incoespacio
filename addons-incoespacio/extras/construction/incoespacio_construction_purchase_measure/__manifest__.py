{
    "name": "Incoespacio: Medición de proveedores en obra",
    "summary": "El jefe de obra apunta lo medido a origen de cada compra; "
    "es lo que el proveedor puede facturar",
    "version": "17.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": ["incoespacio_construction_purchase_budget"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/alert_type_data.xml",
        "views/purchase_measure_views.xml",
    ],
    "installable": True,
    "application": False,
}
