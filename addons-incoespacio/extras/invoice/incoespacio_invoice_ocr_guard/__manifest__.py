{
    "name": "Incoespacio: OCR de facturas, revisar a mano",
    "summary": "Marca para revisar las facturas leídas por el OCR con texto "
    "sospechoso o con líneas que no suman el total, y avisa a administración",
    "version": "17.0.1.0.0",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": [
        "incoespacio_invoice_ocr",
        "incoespacio_ai_guard",
        "incoespacio_assistant_done",
    ],
    "data": [
        "data/alert_type_data.xml",
        "views/account_move_views.xml",
    ],
    "installable": True,
}
