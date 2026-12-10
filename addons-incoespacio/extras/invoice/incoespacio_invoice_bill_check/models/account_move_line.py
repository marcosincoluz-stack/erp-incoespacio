from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    bill_repeat_line_id = fields.Many2one(
        "account.move.line",
        string="Línea ya facturada",
        copy=False,
        readonly=True,
        ondelete="set null",
        help="Línea anterior del mismo proveedor con el mismo concepto, "
        "cantidad y precio.",
    )
    bill_repeat_move_id = fields.Many2one(
        related="bill_repeat_line_id.move_id", string="Ya facturada en"
    )
    bill_repeat_recurrent = fields.Boolean(
        string="Se repite cada mes",
        copy=False,
        readonly=True,
        help="Ya salió igual en dos o más facturas publicadas: un alquiler, "
        "una cuota… No es un cobro doble.",
    )
