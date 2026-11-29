from odoo import models

FAMILY_HELP = (
    " Familia = especialidad comparable entre obras (cada BC3 llama distinto a "
    "sus capítulos: «Clima y extracción» y «Climatización» son la misma "
    "familia). Para comparar entre obras, filtra o agrupa por familia, no por "
    "capítulo. Para ver una especialidad obra por obra, agrupa por «familia,obra» "
    "sumando desviacion: cada grupo trae desviacion_pct (negativa = sobrecoste)."
    " Al comparar: en %, no en euros (una obra grande siempre tiene más euros);"
    " di en cuántas obras de cuántas pasa; con menos de 3 obras, avisa de que es"
    " poco para sacar una regla."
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
        return catalog
