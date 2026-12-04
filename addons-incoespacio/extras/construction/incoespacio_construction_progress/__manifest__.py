{
    "name": "Incoespacio: Avance de obra",
    "summary": "En el presupuesto, por partida: lo medido a proveedores, lo que "
    "han facturado y lo certificado al cliente, y su evolución mes a mes",
    "version": "17.0.1.0.0",
    "category": "Sales",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": [
        "incoespacio_construction_margins",
        "incoespacio_construction_purchase_valuation",
        "incoespacio_security",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "report/progress_report_views.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
    "application": False,
}
