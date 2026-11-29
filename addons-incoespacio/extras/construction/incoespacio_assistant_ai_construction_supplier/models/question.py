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


# Partida y especialidad no son lo mismo: la IA confundía «¿en qué partida
# vamos mejor?» con la familia (docs/asistente-ia-proveedores.md, sprint 5).
PARTIDAS_HELP = (
    " Partida = una línea del presupuesto (p. ej. «Tabique de ladrillo» de una"
    " obra); familia = la especialidad, un grupo de partidas. Para «¿qué partida"
    " va mejor/peor (en todas las obras)?» consulta partidas sin agrupar,"
    " ordenando por desviacion, y nombra la partida y su obra. Para saber qué"
    " proveedor la hizo, después consulta gastos filtrando por esa obra y esa"
    " partida."
)
RANKING_HELP = (
    " Para el mejor proveedor de cada especialidad a la vez, agrupa por"
    " «familia,proveedor» sumando importe."
)


class AssistantAIQuestion(models.Model):
    _inherit = "assistant.ai.question"

    def _catalog(self):
        catalog = super()._catalog()
        if "partidas" in catalog:
            entry = dict(catalog["partidas"])
            entry["help"] += PARTIDAS_HELP
            catalog["partidas"] = entry
        if "gastos" in catalog:
            entry = dict(catalog["gastos"])
            entry["help"] += HELP + RANKING_HELP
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
