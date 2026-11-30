from odoo import models
from odoo.exceptions import AccessError

from odoo.addons.incoespacio_assistant_ai_data.models.question import NO_LINK

from odoo.addons.incoespacio_assistant_ai_catalog.models.question import (
    CatalogError,
    _in_db,
    _kind,
)
from odoo.addons.incoespacio_assistant_ai_catalog.models.question_more import (
    MAX_GROUPS,
    SCAN,
)

MAX_PAIRS = 300  # grupos al agrupar por dos campos (familia × obra)

# Va aparte de incoespacio_assistant_ai_catalog, que está en el tope de líneas.
#
# Dos cosas para entradas grandes como las partidas de obra:
# - «requires»: la entrada pide filtrar por alguno de estos campos (p. ej. la
#   obra), para no leer miles de líneas.
# - Agrupar y sumar datos calculados (coste, margen, desviación): se leen los
#   registros (hasta el «scan» de la entrada) y se suma aquí.


class AssistantAIQuestion(models.Model):
    _inherit = "assistant.ai.question"

    def _tool_query(self, env, que="", filtros=None, agrupar="", sumar=None, **kw):
        entry = self._catalog().get(que, {})
        bad = [n for n in sumar or [] if n in entry.get("no_sum", ())]
        if bad:
            return {
                "error": "%s no se suma (es un precio o un %%): suma importes; cada grupo"
                " trae ya su precio medio o su %%." % ", ".join(bad)
            }
        sumar = self._with_ratio_parts(entry, sumar)
        try:
            self._check_required(que, filtros, agrupar, kw.get("orden"))
            if self._needs_calc(env, que, agrupar, sumar, filtros):
                result = self._grouped_calc(
                    env, que, filtros, agrupar, sumar, kw.get("limite", 20)
                )
                return self._with_group_links(
                    env, entry, agrupar, self._with_ratios(entry, result)
                )
        except CatalogError as error:
            return {"error": str(error)}
        result = super()._tool_query(
            env, que=que, filtros=filtros, agrupar=agrupar, sumar=sumar, **kw
        )
        return self._with_group_links(
            env, entry, agrupar, self._with_ratios(entry, result)
        )

    def _with_group_links(self, env, entry, agrupar, result):
        """Enlaces para lo agrupado por un registro (obra, proveedor…): el grupo
        solo trae su nombre, así que se busca el registro, como el usuario."""
        groups = result.get("grupos") if isinstance(result, dict) else None
        if not groups:
            return result
        Model, links = env[entry["model"]], []
        for label in self._labels(agrupar):
            field = Model._fields.get(entry["fields"].get(label, ("",))[0])
            if not field or field.type != "many2one" or field.comodel_name in NO_LINK:
                continue
            Comodel = env[field.comodel_name]
            names = list(
                {g.get(label) for g in groups if isinstance(g.get(label), str)}
            )
            try:
                found = Comodel.search([(Comodel._rec_name, "in", names)], limit=200)
            except AccessError:
                continue
            links += [[Comodel._name, r.id, [r.display_name]] for r in found]
        if links:
            result["_links"] = links
        return result

    def _clean(self, row, entry, known, wanted, hidden):
        # Los enlaces de las columnas pedidas que son un registro (la obra de
        # una factura, el proveedor de un gasto…), salvo las que no puede ver.
        clean = super()._clean(row, entry, known, wanted, hidden)
        refs = row.get("_m2o") or {}
        keep = {known[label][0] for label in wanted if label not in hidden}
        if refs:
            clean["_m2o"] = {name: ref for name, ref in refs.items() if name in keep}
        return clean

    def _query(self, env, que, filtros, campos, orden, descendente, limite):
        # Sin «campos», los de «default» de la entrada si los tiene: los caros de
        # calcular (p. ej. la desviación de cada obra) solo cuando se piden.
        default = self._catalog().get(que, {}).get("default")
        if not campos and default:
            campos = list(default)
        return super()._query(env, que, filtros, campos, orden, descendente, limite)

    # «ratios» de la entrada: {nombre: (numerador, denominador, factor[, suma])}. Si se
    # suma el numerador, se suma también el denominador y cada grupo trae el
    # cociente, calculado aquí para que la IA no tenga que dividir.
    @staticmethod
    def _with_ratio_parts(entry, sumar):
        ratios = entry.get("ratios", {})
        sums = []
        for name in sumar or []:
            # Un % no se suma: se suman sus partes y el código lo calcula.
            parts = ratios[name][:2] if name in ratios else [name]
            sums += [p for p in parts if isinstance(p, str) and p not in sums]
        for num, den, *_rest in ratios.values():
            if num in sums and den not in sums:
                sums.append(den)
        return sums

    @staticmethod
    def _with_ratios(entry, result):
        ratios = entry.get("ratios")
        if not ratios or not isinstance(result, dict):
            return result
        for row in result.get("grupos", []) + [result.get("sumas") or {}]:
            for name, (num, den, factor, *offset) in ratios.items():
                values = row.get(num), row.get(den)
                if all(isinstance(v, (int, float)) for v in values) and values[1]:
                    ratio = values[0] / values[1] * factor + sum(offset)
                    row[name] = round(ratio, 2)
                elif all(isinstance(v, (int, float)) for v in values):
                    row[name] = None
        return result

    # Filtrar por un texto calculado (p. ej. el capítulo de una partida): se lee
    # y se compara aquí, sin distinguir mayúsculas ni acentos de más.
    def _later(self, Model, known, item):
        label, op = item.get("campo"), item.get("operador")
        field = Model._fields[known.get(label, ("id",))[0]]
        if _kind(field) == "texto" and op in ("=", "contiene"):
            wanted = str(item.get("valor", "")).strip().lower()[:100]
            return field.name, ("texto", op), wanted
        return super()._later(Model, known, item)

    def _condition(self, env, Model, known, item):
        # Texto con «=»: sin distinguir mayúsculas, como al recorrer (aquí por el
        # tope de líneas de incoespacio_assistant_ai_catalog).
        item = item if isinstance(item, dict) else {}
        field = Model._fields.get(known.get(item.get("campo"), ("",))[0])
        if field and _kind(field) == "relacion" and item.get("operador") == "!=":
            # La IA escribe «!= vacio» para «que tenga»: se entiende igual.
            value = str(item.get("valor", "")).strip()
            if value.lower() in ("", "vacio", "vacío", "false", "none", "ninguno"):
                return (field.name, "!=", False)
            return (field.name, "not ilike", value[:100])
        name, op, value = super()._condition(env, Model, known, item)
        if op == "=" and _kind(Model._fields[name]) == "texto":
            escaped = str(value).replace("%", r"\%").replace("_", r"\_")
            return (name, "=ilike", escaped)
        return (name, op, value)

    def _holds(self, value, op, wanted):
        if isinstance(op, tuple):
            text = str(value or "").strip().lower()
            return text == wanted if op[1] == "=" else wanted in text
        return super()._holds(value, op, wanted)

    def _check_required(self, que, filtros, agrupar="", orden=""):
        needed = self._catalog().get(que, {}).get("requires")
        # Ordenar en todas las obras («la partida que mejor va») también vale:
        # lo frena el tope de lo que se recorre («scan»).
        if not needed or orden:
            return
        used = {i.get("campo") for i in filtros or [] if isinstance(i, dict)}
        # Agrupar por uno de ellos también vale («por familia» en todas las obras).
        used |= {self._labels(agrupar)[0]} if agrupar else set()
        if not used & set(needed):
            raise CatalogError(
                "Para consultar %s filtra o agrupa por %s, u ordena por un campo."
                % (que, " o ".join(needed))
            )

    def _needs_calc(self, env, que, agrupar, sumar, filtros=None):
        entry = self._catalog().get(que)
        if not entry or not (agrupar or sumar):
            return False
        Model, known = env[entry["model"]], entry["fields"]
        if len(self._labels(agrupar)) > 1:
            return True  # agrupar por dos campos solo se hace aquí
        names = [n for n in self._labels(agrupar) + list(sumar or []) if n in known]
        if any(not _in_db(Model._fields[known[n][0]]) for n in names):
            return True
        # Un filtro por un dato calculado que no se puede buscar en la base.
        used = [i.get("campo") for i in filtros or [] if isinstance(i, dict)]
        fields_ = [Model._fields[known[n][0]] for n in used if n in known]
        return any(not (f.store or f.search) for f in fields_)

    @staticmethod
    def _labels(agrupar):
        """«familia,obra» → ["familia", "obra"] (como mucho dos; sin «:mes»)."""
        parts = [p.partition(":")[0].strip() for p in str(agrupar or "").split(",")]
        return [p for p in parts if p][:2]

    def _grouped_calc(self, env, que, filtros, agrupar, sumar, limite):
        labels = self._labels(agrupar)
        sums = list(sumar or [])
        entry, Model, known, hidden = self._entry(env, que, labels + sums)
        filtros = [i if isinstance(i, dict) else {} for i in filtros or []]
        for name in labels + sums + [i.get("campo") for i in filtros]:
            if name in hidden:
                raise CatalogError("No tienes permiso para ver %s." % name)
        for name in sums:
            if _kind(Model._fields[known[name][0]]) != "numero":
                raise CatalogError("No se puede sumar %s: no es un número." % name)
        domain, later = list(entry.get("domain", [])), []
        for item in filtros:
            field = Model._fields[known.get(item.get("campo"), ("id",))[0]]
            if item.get("campo") in known and not (field.store or field.search):
                later.append(self._later(Model, known, item))
            else:
                domain.append(self._condition(env, Model, known, item))
        Model.check_access_rights("read")
        scan = entry.get("group_scan", entry.get("scan", SCAN))
        total = Model.search_count(domain)
        if total > scan:
            raise CatalogError(
                "Hay %d %s; para sumar datos calculados filtra hasta %d o menos."
                % (total, que, scan)
            )
        group_fields = [known[label][0] for label in labels]
        names = [known[n][0] for n in sums] + [n for n, _o, _v in later]
        # «distinct» de la entrada: {etiqueta: campo}. Cada grupo trae cuántos
        # distintos hay (p. ej. obras y partidas detrás de un proveedor).
        distinct = entry.get("distinct", {})
        rows = self._rows(
            env,
            entry["model"],
            domain,
            names + group_fields + list(distinct.values()),
            entry.get("order"),
            scan,
            scan,
        )["filas"]
        rows = [
            r for r in rows if all(self._holds(r.get(n), o, v) for n, o, v in later)
        ]
        groups = {}
        for row in rows:
            key = tuple(row.get(f) for f in group_fields)
            group = groups.setdefault(key, dict.fromkeys(sums, 0.0) | {"cantidad": 0})
            group["cantidad"] += 1
            for label, fname in distinct.items():
                group.setdefault(label, set()).add(row.get(fname) or None)
            for name in sums:
                value = row.get(known[name][0])
                group[name] += value if isinstance(value, (int, float)) else 0.0
        for group in groups.values():
            for label in distinct:
                group[label] = len(group.get(label, set()) - {None})
        if not labels:
            totals = groups.get((), dict.fromkeys(sums, 0.0))
            return {
                "que": que,
                "total": len(rows),
                "sumas": {n: totals.get(n, 0.0) for n in sums},
            }
        if len(labels) > 1:
            # Por dos campos, hasta MAX_PAIRS: si sobran, los más grandes (en
            # valor absoluto: lo que más va bien o mal) de CADA valor del primero,
            # para que no se quede fuera ninguna familia.
            first = sums[0] if sums else "cantidad"
            by_first = {}
            for key, values in sorted(
                groups.items(), key=lambda kv: abs(kv[1][first]), reverse=True
            ):
                by_first.setdefault(key[0], []).append((key, values))
            per = max(5, MAX_PAIRS // max(1, len(by_first)))
            ordered = [
                pair
                for name in sorted(by_first, key=str)
                for pair in sorted(by_first[name][:per], key=lambda kv: str(kv[0]))
            ]
            top = MAX_PAIRS
        else:
            first = sums[0] if sums else "cantidad"
            ordered = sorted(groups.items(), key=lambda kv: kv[1][first], reverse=True)
            top = self._limit(limite, MAX_GROUPS)
        out = [
            {
                **{
                    label: value
                    if value not in (False, None, "")
                    else "(sin %s)" % label
                    for label, value in zip(labels, key)
                },
                **values,
            }
            for key, values in ordered[:top]
        ]
        result = {
            "que": que,
            "agrupado_por": agrupar,
            "total": len(rows),
            "total_grupos": len(groups),
            "grupos": out,
        }
        if len(labels) > 1 and sums:
            # «¿En cuántas obras de cuántas…?» ya contado: por cada valor del
            # primer campo, cuántos del segundo hay y en cuántos la primera suma
            # es negativa (p. ej. obras con sobrecoste de cada familia).
            summary = {}
            for key, values in groups.items():
                row = summary.setdefault(key[0], {"total": 0, "negativos": 0})
                row["total"] += 1
                row["negativos"] += values[sums[0]] < 0
            result["resumen"] = [
                {
                    labels[0]: name or "(sin %s)" % labels[0],
                    labels[1] + "s": row["total"],
                    "con %s negativa" % sums[0]: row["negativos"],
                }
                for name, row in sorted(summary.items(), key=lambda kv: str(kv[0]))
            ]
        return result
