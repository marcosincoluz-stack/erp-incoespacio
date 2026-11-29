from odoo import _, fields, models
from odoo.tools import formatLang

# docs/asistente-avisos-desviacion.md
CODE = "obra_deviation"
FULL_COST = "account.group_account_invoice"
WORST = 3


class AssistantAlertType(models.Model):
    _inherit = "assistant.alert.type"

    # Umbrales del aviso de obra que se desvía (solo se usan en ese tipo).
    deviation_percent = fields.Float(
        string="Desvío mínimo (%)",
        default=10.0,
        help="Avisa si la desviación de lo ejecutado pasa de este % (en negativo).",
    )
    deviation_amount = fields.Float(
        string="Desvío mínimo (€)",
        default=1000.0,
        help="Y además pasa de estos euros: así no salta por poco dinero.",
    )
    deviation_min_progress = fields.Float(
        string="Avance mínimo (%)",
        default=20.0,
        help="Con menos avance hay pocos datos y saltaría por nada.",
    )
    deviation_forecast_loss = fields.Boolean(
        string="Avisar si va a perder dinero",
        default=True,
        help="Aunque hoy gane, avisa si el margen previsto a fin de obra es negativo.",
    )

    def _collect_obra_deviation(self):
        self.ensure_one()
        domain = [
            ("state", "=", "sale"),
            ("project_id", "!=", False),
            ("project_id.active", "=", True),
        ]
        # Al comprobar al guardar o al mirar, solo las obras con aviso abierto.
        only = self.env.context.get("assistant_only_ids")
        if only is not None:
            domain.append(("id", "in", list(only)))
        orders = self.env["sale.order"].search(domain)
        # Costes y márgenes recién leídos: el coste de cada partida sale de una
        # consulta a las facturas y, en la misma transacción, podría ser el de
        # antes de guardar una factura (al comprobar al momento).
        orders.order_line.invalidate_recordset()
        orders.invalidate_recordset()
        rows = []
        for order in orders:
            if not self._deviates(order):
                continue
            certs = order.certification_ids.filtered(lambda c: c.state != "cancel")
            since = max(certs.mapped("date")) if certs else self._today()
            rows.append(
                (order, order.project_id.user_id, self._deviation_text(order), since)
            )
        return rows

    def _deviates(self, order):
        done, deviation = order.amount_planned_done, order.amount_cost_deviation
        drifting = (
            done
            and deviation / done * 100.0 <= -self.deviation_percent
            and -deviation >= self.deviation_amount
            and order.progress_percent >= self.deviation_min_progress
        )
        losing = self.deviation_forecast_loss and order.amount_margin_forecast < 0
        return bool(drifting or losing)

    def _worst_lines(self, order):
        """Las partidas que más se desvían: sobrecoste, o coste sin avance."""
        scored = []
        for line in order.order_line.filtered(lambda l: not l.display_type):
            deviation = min(line.amount_cost_deviation, 0.0)
            ahead = line.amount_cost_ahead or 0.0
            if deviation < 0 or ahead > 0:
                scored.append((min(deviation, -ahead), line, ahead > -deviation))
        return sorted(scored, key=lambda item: item[0])[:WORST]

    @staticmethod
    def _short(line):
        return (line.name or "").split("] ", 1)[-1].strip()[:45]

    def _deviation_text(self, order):
        def money(value):
            return formatLang(self.env, value, currency_obj=order.currency_id)

        parts = [order.project_id.display_name]
        done, deviation = order.amount_planned_done, order.amount_cost_deviation
        if deviation < 0:
            pct = " (%.0f %%)" % (deviation / done * 100.0) if done else ""
            parts.append(_("se desvía %s%s") % (money(deviation), pct))
        if order.amount_margin_forecast < 0:
            parts.append(
                _("va a perder %s al acabar") % money(-order.amount_margin_forecast)
            )
        worst = [
            "%s %s%s"
            % (self._short(line), money(value), _(" sin avance") if ahead else "")
            for value, line, ahead in self._worst_lines(order)
        ]
        if worst:
            parts.append(_("peores: %s") % ", ".join(worst))
        return " · ".join(parts)

    def _deviation_text_plain(self, order):
        """Sin importes, para quien no tiene Facturación (red de seguridad)."""
        names = [self._short(line) for _value, line, _ahead in self._worst_lines(order)]
        where = _(" en %s") % ", ".join(names) if names else ""
        return _("%s · se está desviando%s. Habla con administración.") % (
            order.project_id.display_name,
            where,
        )
