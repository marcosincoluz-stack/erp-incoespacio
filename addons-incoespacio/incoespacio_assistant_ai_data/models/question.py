import contextlib
import logging
import re

from markupsafe import Markup, escape

from odoo import fields, models
from odoo.exceptions import AccessError

from odoo.addons.incoespacio_ai_guard.guard import for_ai

OMITTED = "[texto sospechoso omitido]"  # el de guard.for_ai: no se enlaza

_logger = logging.getLogger(__name__)

MAX_ROWS = 20
# Nunca se consultan, aunque una herramienta lo pidiera por error (2.13).
BLOCKED_MODELS = {
    "ir.config_parameter",
    "incoespacio.secret",
    "res.users",
    "res.users.apikeys",
    "res.partner.bank",
    "mail.message",
    "mail.mail",
    "discuss.channel",
    "assistant.ai.question",
}
BLOCKED_WORDS = ("password", "token", "secret", "api_key", "iban", "acc_number")
BLOCKED_FIELDS = {"vat", "bank_ids", "message_ids", "signature"}

LINK = '<a href="/web#id={id}&amp;model={model}&amp;view_type=form" data-oe-model="{model}" data-oe-id="{id}" class="o_incobot_link{extra}">{text}</a>'
MIN_LABEL = 3
# Columnas que no merece la pena enlazar: unidades, provincias, usuarios y
# familias (configuración, no negocio).
NO_LINK = {
    "uom.uom",
    "res.country.state",
    "res.country",
    "res.users",
    "assistant.chapter.family",
}

ALERTS_SPEC = {
    "name": "mis_avisos",
    "description": "Los avisos abiertos de quien pregunta: tipo, texto y días.",
    "parameters": {"type": "object", "properties": {}},
}


def blocked_field(name):
    return name in BLOCKED_FIELDS or any(word in name for word in BLOCKED_WORDS)


class AssistantAIQuestion(models.Model):
    _inherit = "assistant.ai.question"

    # Enlaces que dieron las herramientas en esta respuesta: si la siguiente se
    # contesta con lo ya hablado, sin consultar, se reutilizan.
    link_data = fields.Json(readonly=True)

    def _rows(
        self, env, model, domain, fieldnames, order=None, limit=MAX_ROWS, cap=MAX_ROWS
    ):
        """Lectura para las herramientas: como el usuario, nunca con sudo.

        Aplica sus permisos y reglas de registro, quita los campos que no puede
        ver y los de la lista negra, y devuelve como mucho MAX_ROWS filas, con
        los nombres en vez de ids y las etiquetas de las selecciones. «cap» lo
        sube el catálogo (50 filas).
        """
        if env.su or model in BLOCKED_MODELS:
            raise AccessError("Consulta no permitida.")
        records = env[model]
        records.check_access_rights("read")
        readable = set(records.check_field_access_rights("read", None))
        names = [
            name
            for name in fieldnames
            if name in readable and name in records._fields and not blocked_field(name)
        ]
        found = records.search(domain, order=order, limit=min(limit, cap))
        values = self._read_all(found, names, env)
        rows = []
        for record in found:
            row = values[record.id]
            # «_link» no llega a Gemini: _take_links lo quita y lo guarda.
            row.update(id=record.id, _link=[model, record.id, [row.get("name")]])
            rows.append(row)
        return {"total": records.search_count(domain), "filas": rows}

    def _read_all(self, found, names, env):
        """{id: {campo: valor}} leído de golpe (3.000 partidas: 1,2 s en vez de 4).

        Si algún campo da AccessError, ese campo se lee aparte para todos, y
        si aun así falla, registro a registro con _cell: solo sale «sin
        permiso» donde de verdad no se puede ver.
        """
        values = {record.id: {} for record in found}
        if not found or not names:
            return values
        # La moneda de los importes, antes y de golpe: si no, al calcular un
        # importe Odoo la pide línea a línea (2.200 consultas en 3.000 partidas).
        currencies = {
            found._fields[name].get_currency_field(found)
            for name in names
            if found._fields[name].type == "monetary"
        }
        with contextlib.suppress(AccessError):  # solo es para ir más rápido
            found.fetch([c for c in currencies if c in found._fields])
        try:
            batches = [(names, found.read(names))]
        except AccessError:
            batches = []
            for name in names:
                try:
                    batches.append(([name], found.read([name])))
                except AccessError:
                    for record in found:
                        values[record.id][name] = self._cell(record, name, env)
        for fieldnames, rows in batches:
            for row in rows:
                for name in fieldnames:
                    field = found._fields[name]
                    plain = self._plain(field, row[name], env)
                    values[row["id"]][name] = self._shown(
                        plain, found._name, row["id"], name
                    )
                    raw = row[name]
                    if (
                        field.type == "many2one"
                        and raw
                        and field.comodel_name not in NO_LINK
                    ):
                        # El registro de la columna, para enlazarlo en la
                        # respuesta (_take_links lo quita antes de Gemini).
                        refs = values[row["id"]].setdefault("_m2o", {})
                        refs[name] = [field.comodel_name, raw[0], [raw[1]]]
        return values

    def _take_links(self, reply):
        links = super()._take_links(reply)
        stack = [reply]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                link = item.pop("_link", None)
                if link:
                    links.append(link)
                links += item.pop("_links", None) or []  # los de un resultado agrupado
                links += list((item.pop("_m2o", None) or {}).values())  # columnas
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
        return links

    def _linkify(self, body, links):
        """Enlaza en la respuesta los nombres de los registros consultados.

        Los enlaces los construye este código con lo que han devuelto las
        herramientas (que ya respetan los permisos), nunca la IA. El texto de
        la IA llega escapado; solo se envuelve en <a> lo que coincide.
        """
        targets = {}
        for model, rec_id, labels, *alert in links:
            # Los avisos llevan su id: así se tachan aquí cuando se hagan.
            extra = " o_incobot_alert_%d" % int(alert[0]) if alert else ""
            for label in labels:
                label = str(label or "").strip()
                if len(label) >= MIN_LABEL and label not in ("sin permiso", OMITTED):
                    targets.setdefault(str(escape(label)), (model, int(rec_id), extra))
        if not targets:
            return body
        names = sorted(targets, key=len, reverse=True)
        # Las etiquetas y entidades HTML se saltan: un registro llamado «amp» o
        # «br/» no puede romper el mensaje metiendo un enlace dentro de ellas.
        pattern = re.compile(
            "|".join(re.escape(name) for name in names) + r"|(<[^>]*>|&#?\w+;)"
        )

        def link(match):
            if match.group(1):
                return match.group(0)
            model, rec_id, extra = targets[match.group(0)]
            return LINK.format(
                id=rec_id, model=escape(model), extra=extra, text=match.group(0)
            )

        return Markup(pattern.sub(link, str(body)))

    def _recent_links(self):
        # Las 3 últimas respuestas de esta persona en este chat: registros que ya
        # consultó con sus permisos (al abrirlos, Odoo los vuelve a comprobar).
        previous = self.sudo().search(
            [
                ("user_id", "=", self.user_id.id),
                ("channel_id", "=", self.channel_id.id),
                ("id", "<", self.id),
                ("state", "=", "done"),
            ],
            order="id desc",
            limit=3,
        )
        return [link for question in previous for link in question.link_data or []]

    def _reply(self, text, links=None):
        own = list(links or [])
        if own:
            self.link_data = own
        # Primero los de esta respuesta: mandan si un nombre sale en los dos.
        links = own + self._recent_links()
        result = super()._reply(text, links)
        # Los avisos que salen enlazados en la respuesta se apuntan en el
        # mensaje, para tacharlos ahí también (incoespacio_assistant_done).
        message = self.reply_message_id.sudo()
        body = str(message.body or "")
        ids = {int(link[3]) for link in links or [] if len(link) > 3}
        shown = [i for i in ids if 'o_incobot_alert_%d"' % i in body]
        if shown:
            alerts = self.env["assistant.alert"].sudo().browse(shown).exists()
            alerts._link_message(alerts, message)
        return result

    def _cell(self, record, name, env):
        # Un campo calculado puede tirar de otro modelo que el usuario no ve
        # (p. ej. el comprometido en compras): ese dato sale «sin permiso».
        try:
            value = record.read([name])[0][name]
        except AccessError:
            return "sin permiso"
        plain = self._plain(record._fields[name], value, env)
        return self._shown(plain, record._name, record.id, name)

    @staticmethod
    def _shown(value, model, rec_id, name):
        """Lo que ve la IA de un texto: recortado, u omitido si parece escrito
        para manipularla (docs/asistente-ia-inyeccion.md). El ERP no cambia."""
        if not isinstance(value, str):
            return value
        text, reason = for_ai(value)
        if reason:
            _logger.warning(
                "IncoBot: texto sospechoso omitido en %s,%s (%s): %s",
                model,
                rec_id,
                name,
                reason,
            )
        return text

    @staticmethod
    def _plain(field, value, env):
        if field.type == "many2one":
            return value[1] if value else ""
        if field.type == "selection" and value:
            return dict(field._description_selection(env)).get(value, value)
        if field.type in ("one2many", "many2many"):
            return len(value or [])
        return value

    def _tools(self):
        tools = super()._tools()
        tools[ALERTS_SPEC["name"]] = (ALERTS_SPEC, self._tool_my_alerts)
        return tools

    def _tool_my_alerts(self, env):
        today = env["assistant.alert"]._madrid_today()
        mine = env["assistant.alert"].search(
            [("user_id", "=", env.uid), ("state", "in", ("new", "open"))]
        )
        result = self._rows(
            env,
            "assistant.alert",
            # Comprobados en el momento: lo ya arreglado no sale (solo lee).
            [("id", "in", mine._still_matching().ids)],
            [
                "type_id",
                "message",
                "pending_since",
                "first_seen",
                "res_model",
                "res_id",
            ],
            order="pending_since, id",
        )
        for row in result["filas"]:
            # El enlace va al registro del aviso (la factura, la obra…).
            label = (row["message"] or "").split(" · ", 1)[0]
            row["_link"] = [row.pop("res_model"), row.pop("res_id"), [label], row["id"]]
            since = row.pop("pending_since") or row["first_seen"]
            row.pop("first_seen")
            row["dias"] = (today - since).days if since else None
        return result
