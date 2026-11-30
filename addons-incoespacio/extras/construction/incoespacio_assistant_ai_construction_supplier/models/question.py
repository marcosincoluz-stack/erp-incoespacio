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
    " «el mejor» o «el peor», elige entre los que tienen al menos 3 obras y"
    " nombra aparte, como dato poco fiable, a los de 1 o 2 obras. Para"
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
    " partida. Para «¿qué especialidad se desvía en casi todas las obras?»,"
    " agrupa por «familia,obra» sumando desviacion: «resumen» trae, por familia,"
    " en cuántas obras está y en cuántas tiene desviación negativa (sobrecoste);"
    " compara esa proporción."
)
RANKING_HELP = (
    " Para el mejor proveedor de cada especialidad a la vez, agrupa por"
    " «familia,proveedor» sumando importe."
)


NO_SUM = {
    "partidas": ("precio", "precio_objetivo", "precio_real"),
    "gastos": ("precio",),
    "compras_partidas": ("precio",),
}
CITY = ("assistant_city", "Ciudad de la obra (su dirección de entrega): la zona.")
PROVINCE = ("assistant_province", "Provincia de la obra.")
CITY_HELP = (
    " Zona = ciudad de la obra (ciudad), o provincia para algo más amplio: filtra"
    " o agrupa por ellas, igual que por familia."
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
                    "Su parte del coste objetivo de lo ejecutado en la partida (en"
                    " partidas aún sin avance, lo facturado: cuentan como neutras).",
                    FULL_COST,
                ),
            )
            entry["ratios"] = dict(
                entry.get("ratios", {}),
                vs_objetivo_pct=("importe", "objetivo", 100, -100),
            )
            # Al agrupar se recorren más: proveedores de toda la empresa.
            entry["group_scan"] = 15000
            entry["distinct"] = dict(
                entry.get("distinct", {}),
                obras="assistant_project_id",
                partidas="construction_line_id",
            )
            catalog["gastos"] = entry
        if "certificaciones_partidas" in catalog:
            entry = dict(catalog["certificaciones_partidas"], no_sum=("avance",))
            catalog["certificaciones_partidas"] = entry
        # Zona geográfica (sprint 6) en todo lo que va por obra.
        for que in ("obras", "partidas", "gastos", "compras_partidas"):
            if que not in catalog:
                continue
            entry = dict(catalog[que])
            entry["help"] += CITY_HELP
            fields_ = dict(entry["fields"], ciudad=CITY, provincia=PROVINCE)
            if entry.get("requires"):  # una ciudad también acota lo que se recorre
                entry["requires"] = list(entry["requires"]) + ["ciudad", "provincia"]
            if que == "obras":
                # Al sumar obras, sus % se calculan con las partes, no se suman.
                entry["ratios"] = dict(
                    entry.get("ratios", {}),
                    margen_pct=("margen", "certificado", 100),
                    desviacion_pct=("desviacion", "objetivo_ejecutado", 100),
                    avance=("certificado", "importe", 100),
                )
                fields_["ciudad_de"] = (
                    "assistant_city_source",
                    "De dónde sale la ciudad: si es la del cliente, dilo (no es"
                    " seguro que la obra esté ahí).",
                )
                entry["default"] = list(entry.get("default") or entry["fields"]) + [
                    "ciudad"
                ]
            # Ni precios por unidad ni % se suman (sin un cociente que los calcule).
            entry["no_sum"] = NO_SUM.get(que, ())
            if que == "partidas":
                entry["ratios"] = dict(
                    entry.get("ratios", {}), avance=("certificado", "venta", 100)
                )
            entry["fields"] = fields_
            catalog[que] = entry
        return catalog
