{
    "name": "Incoespacio: Relación valorada al proveedor",
    "summary": "Tras medir, un PDF con lo que el proveedor tiene que facturar, "
    "con su referencia, que se le envía por correo",
    "version": "17.0.1.1.0",
    "category": "Inventory/Purchase",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": ["incoespacio_construction_purchase_measure", "mail"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/sequence_data.xml",
        "report/valuation_report.xml",
        "data/mail_template_data.xml",
        "views/valuation_views.xml",
    ],
    "installable": True,
    "application": False,
}
