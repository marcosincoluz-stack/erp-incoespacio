# Los avisos de las facturas en borrador se guardan al comprobarlas: se vuelven
# a calcular con las reglas nuevas (la repetida es la que llega después, el
# nombre de la otra factura cuando tienen el mismo número).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    drafts = env["account.move"].search(
        [("state", "=", "draft"), ("move_type", "in", ("in_invoice", "in_refund"))]
    )
    drafts._bill_check_run()
