from odoo import models

FAMILY_HELP = (
    " Familia = especialidad comparable entre obras (cada BC3 llama distinto a "
    "sus capítulos: «Clima y extracción» y «Climatización» son la misma "
    "familia). Para comparar entre obras, filtra o agrupa por familia, no por "
    "capítulo."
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
