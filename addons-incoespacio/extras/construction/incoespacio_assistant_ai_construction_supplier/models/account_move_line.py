from odoo import fields, models

# docs/asistente-ia-proveedores.md, sprint 3.
VENDOR_LINES = [
    ("parent_state", "=", "posted"),
    ("move_id.move_type", "in", ("in_invoice", "in_refund")),
    ("display_type", "=", "product"),
]


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    # La parte del objetivo de su partida que le toca a esta línea: el coste
    # objetivo de lo ejecutado × lo que factura esta línea ÷ todo lo facturado
    # en la partida. Sirve aunque la factura no traiga medición («1 × total»).
    # Calculado al vuelo (no guardado): el objetivo ejecutado cambia al
    # certificar y así nunca se queda viejo.
    assistant_objective = fields.Monetary(
        string="Objetivo (su parte)",
        currency_field="company_currency_id",
        compute="_compute_assistant_objective",
    )

    def _compute_assistant_objective(self):
        lines = self.filtered(
            lambda l: (
                l.construction_line_id
                and l.parent_state == "posted"
                and l.display_type == "product"
                and l.move_id.move_type in ("in_invoice", "in_refund")
            )
        )
        (self - lines).assistant_objective = 0.0
        if not lines:
            return
        partidas = lines.construction_line_id
        # sudo: el reparto tiene que contar todas las facturas de la partida, también
        # las que quien pregunta no ve (el resultado solo lo ve con Facturación).
        groups = (
            self.env["account.move.line"]
            .sudo()
            ._read_group(
                VENDOR_LINES + [("construction_line_id", "in", partidas.ids)],
                ["construction_line_id"],
                ["balance:sum"],
            )
        )
        totals = {partida.id: total for partida, total in groups}
        done = {p.id: p.amount_planned_done for p in partidas.sudo()}
        for line in lines:
            total = totals.get(line.construction_line_id.id) or 0.0
            share = line.balance / total if total else 0.0
            line.assistant_objective = (
                done.get(line.construction_line_id.id, 0.0) * share
            )
