{
    "name": "Incoespacio - Obra con varios clientes",
    "summary": "Reparte presupuesto, certificación, facturas, retención y PDFs entre clientes por %",
    "version": "17.0.1.0.0",
    "category": "Accounting/Sales",
    "author": "Incoespacio",
    "license": "LGPL-3",
    "depends": [
        "incoespacio_construction_certification",
        "incoespacio_construction_certification_nav",
        "incoespacio_construction_print_layout",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/client_share_views.xml",
        "report/client_share_reports.xml",
    ],
    "installable": True,
    "application": False,
}
