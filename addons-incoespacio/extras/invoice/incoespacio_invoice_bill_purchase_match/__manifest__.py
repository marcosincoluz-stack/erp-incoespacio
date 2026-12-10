{
    "name": "Incoespacio: Factura de proveedor enlazada a su compra",
    "summary": "La factura encuentra sola su compra y su obra por la relación "
    "valorada o por lo medido; si cuadra, se aprueba sola",
    "version": "17.0.1.0.3",
    "category": "Accounting/Accounting",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": [
        "incoespacio_invoice_bill_approval",
        "incoespacio_invoice_ocr_obra",
        "incoespacio_construction_purchase_valuation",
        "bc3_importer",
    ],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/account_move_views.xml",
        "views/valuation_views.xml",
    ],
    "installable": True,
    "application": False,
}
