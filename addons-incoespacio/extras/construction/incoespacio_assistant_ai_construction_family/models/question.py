from odoo import fields, models

FULL_COST = "account.group_account_invoice"
# Obras comparables (sprint 3): en %, porque una obra grande siempre tiene más euros.
OBRAS_FIELDS = {
    "avance": ("progress_percent", "% certificado sobre el presupuesto."),
    "objetivo": ("amount_planned", "Coste objetivo de toda la obra."),
    "objetivo_ejecutado": ("amount_planned_done", "Coste objetivo de lo hecho."),
    "desviacion": (
        "amount_cost_deviation",
        "Objetivo ejecutado − coste (negativo = sobrecoste).",
        FULL_COST,
    ),
    "desviacion_pct": (
        "assistant_deviation_percent",
        "Desviación en % del objetivo ejecutado: compara obras de distinto tamaño.",
        FULL_COST,
    ),
    "margen_pct": ("margin_percent_real", "% de margen real.", FULL_COST),
}

FAMILY_HELP = (
    " Familia = especialidad comparable entre obras (cada BC3 llama distinto a "
    "sus capítulos: «Clima y extracción» y «Climatización» son la misma "
    "familia). Para comparar entre obras, filtra o agrupa por familia, no por "
    "capítulo. Para ver una especialidad obra por obra, agrupa por «familia,obra» "
    "sumando desviacion: cada grupo trae desviacion_pct (negativa = sobrecoste)."
    " Al comparar: en %, no en euros (una obra grande siempre tiene más euros);"
    " di en cuántas obras de cuántas pasa; para «casi siempre» o «en la mayoría»"
    " compara proporciones (obras con sobrecoste ÷ obras con esa familia), no el"
    " número de obras; con menos de 3 obras, avisa de que es"
    " poco para sacar una regla."
)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    assistant_deviation_percent = fields.Float(
        string="Desviación (%)", compute="_compute_assistant_deviation_percent"
    )

    def _compute_assistant_deviation_percent(self):
        for order in self:
            done = order.amount_planned_done
            order.assistant_deviation_percent = (
                order.amount_cost_deviation / done * 100.0 if done else 0.0
            )


class AssistantAIQuestion(models.Model):
    _inherit = "assistant.ai.question"

    def _catalog(self):
        catalog = super()._catalog()
        if "partidas" in catalog:
            # Copia: la entrada es un dict del módulo de obras.
            entry = dict(catalog["partidas"])
            entry["help"] += FAMILY_HELP
            entry["requires"] = list(entry.get("requires", [])) + ["familia"]
            entry["fields"] = dict(
                entry["fields"],
                familia=("assistant_family_id", "Especialidad (familia de capítulo)."),
            )
            catalog["partidas"] = entry
        if "obras" in catalog:
            entry = dict(catalog["obras"])
            # Los de comparar, solo si se piden: calcularlos en todas las obras
            # cuesta (1,6 s para 66 obras frente a 0,06 s).
            entry["default"] = list(entry["fields"])
            entry["fields"] = dict(entry["fields"], **OBRAS_FIELDS)
            catalog["obras"] = entry
        # Gastos y compras por familia: precios de proveedor de una especialidad.
        for que in ("gastos", "compras_partidas"):
            if que in catalog:
                entry = dict(catalog[que])
                entry["requires"] = list(entry.get("requires", [])) + ["familia"]
                entry["fields"] = dict(
                    entry["fields"],
                    familia=("assistant_family_id", "Especialidad de la partida."),
                )
                catalog[que] = entry
        return catalog
