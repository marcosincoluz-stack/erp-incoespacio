from odoo import api, models

# Ganchos (docs/asistente-avisos-desviacion.md, sprint 4): al guardar una
# factura de proveedor o un pedido de compra se vuelve a mirar el aviso de las
# obras a las que va, justo antes del commit. Si ya no se desvía, se tacha en
# el chat con el nombre de quien guardó (incoespacio_assistant_done). Que vuelva
# a salir si empeora lo hace la revisión diaria.


def _orders(lines):
    """Las obras de unas líneas: por su partida y por la obra del documento."""
    # sudo justificado: solo se buscan obras para recomprobar avisos; quien
    # guarda (p. ej. el jefe de obra midiendo) puede no tener acceso a ventas.
    lines = lines.sudo()
    orders = lines.construction_line_id.order_id
    if lines._name == "purchase.order.line":
        projects = lines.order_id.project_id
    else:
        projects = lines.move_id.project_id
    if projects:
        orders |= (
            lines.env["sale.order"].sudo().search([("project_id", "in", projects.ids)])
        )
    return orders


def _recheck(orders):
    orders.env["assistant.alert"]._recheck_later(orders.exists())


class AccountMove(models.Model):
    _inherit = "account.move"

    def write(self, vals):
        result = super().write(vals)
        if self.filtered(lambda m: m.move_type in ("in_invoice", "in_refund")):
            _recheck(_orders(self.invoice_line_ids))
        return result


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        _recheck(_orders(lines))
        return lines

    def write(self, vals):
        before = _orders(self)  # cambiar la partida: la de antes también
        result = super().write(vals)
        _recheck(before | _orders(self))
        return result

    def unlink(self):
        orders = _orders(self)
        result = super().unlink()
        _recheck(orders)
        return result


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        _recheck(_orders(lines))
        return lines

    def write(self, vals):
        before = _orders(self)
        result = super().write(vals)
        _recheck(before | _orders(self))
        return result


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def write(self, vals):
        result = super().write(vals)  # confirmar o cancelar cambia lo comprometido
        _recheck(_orders(self.order_line))
        return result
