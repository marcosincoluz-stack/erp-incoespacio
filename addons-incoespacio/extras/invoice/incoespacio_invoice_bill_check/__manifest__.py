{
    "name": "Incoespacio: Comprobaciones de facturas de proveedor",
    "summary": "Marca líneas ya facturadas antes, duplicados, IBAN distinto y "
    "receptor dudoso; un duplicado no se publica sin confirmar",
    "version": "17.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": [
        "incoespacio_invoice_ocr_product",
        "incoespacio_construction_cost",
        "incoespacio_security",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/account_move_views.xml",
        "wizard/duplicate_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
}
