from odoo import models

FULL_COST = "account.group_account_invoice"
HELP = (
    " Para saber qué proveedor nos hace ganar: agrupa por proveedor (filtrando por"
    " familia para una especialidad, o por «familia,proveedor» para todas) sumando"
    " importe: cada grupo trae objetivo (su parte del coste objetivo de lo que"
    " hizo) y vs_objetivo_pct (negativo = nos cobra por debajo del objetivo, el"
    " bueno). Es la medida justa de un proveedor, no el que más factura ni su"
    " precio medio. Mide cómo van las partidas donde trabaja, no solo su precio:"
    " dilo, y di de cuántas obras y partidas sale (cada grupo trae obras y"
    " partidas); con menos de 3 obras, avisa de que es poco para fiarse. Para"
    " el precio por unidad, filtra con_medicion = sí: las facturas «1 × total»"
    " no tienen medición."
)


class AssistantAIQuestion(models.Model):
    _inherit = "assistant.ai.question"

    def _catalog(self):
        catalog = super()._catalog()
        if "gastos" in catalog:
            entry = dict(catalog["gastos"])
            entry["help"] += HELP
            entry["fields"] = dict(
                entry["fields"],
                # Con signo: las rectificativas restan (price_subtotal no).
                importe=(
                    "balance",
                    "Importe sin IVA; las rectificativas restan.",
                    FULL_COST,
                ),
                con_medicion=(
                    "assistant_measured",
                    "Si la línea trae medición real (no «1 × importe total»).",
                ),
                objetivo=(
                    "assistant_objective",
                    "Su parte del coste objetivo de lo ejecutado en la partida.",
                    FULL_COST,
                ),
            )
            entry["ratios"] = dict(
                entry.get("ratios", {}),
                vs_objetivo_pct=("importe", "objetivo", 100, -100),
            )
            entry["distinct"] = dict(
                entry.get("distinct", {}),
                obras="assistant_project_id",
                partidas="construction_line_id",
            )
            catalog["gastos"] = entry
        return catalog
