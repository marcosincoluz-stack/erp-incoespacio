{
    "name": "Incoespacio: Visto bueno de facturas de proveedor",
    "summary": "El jefe de obra reconoce o rechaza las facturas de su obra; "
    "sin visto bueno no se pueden pagar",
    "version": "17.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": ["incoespacio_invoice_bill_check", "incoespacio_assistant_done"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/alert_type_data.xml",
        "wizard/review_wizard_views.xml",
        "views/account_move_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
