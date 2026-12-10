{
    "name": "Incoespacio: Compras de obra desde el presupuesto",
    "summary": "Proveedor y precio pactado en cada partida; al confirmar la obra, "
    "una compra por proveedor con un clic",
    "version": "17.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": [
        "incoespacio_construction_cost",
        "incoespacio_bc3_planned_cost",
        "incoespacio_assistant_done",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/product_data.xml",
        "data/alert_type_data.xml",
        "views/construction_supply_views.xml",
        "views/purchase_order_views.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
    "application": False,
}
