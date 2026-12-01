import re
import unicodedata

from odoo import api, fields, models

# docs/asistente-ia-comparar-obras.md, sprint 2.
ORIGINS = [("base", "De partida"), ("ai", "Creada por la IA"), ("manual", "A mano")]
LINES_VIEW = "incoespacio_assistant_ai_construction_family.view_family_lines"
MAPPING_ORIGINS = [
    ("keyword", "Palabra clave"),
    ("ai", "IA"),
    ("manual", "Corregido a mano"),
]


def plain(text):
    """Mayúsculas, sin acentos ni el código de delante («[02] Albañilería»)."""
    text = re.sub(r"^\s*\[[^\]]*\]\s*", "", str(text or ""))
    text = unicodedata.normalize("NFKD", text.upper())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


class AssistantChapterFamily(models.Model):
    _name = "assistant.chapter.family"
    _description = "Familia de capítulo"
    _order = "sequence, name"

    name = fields.Char(string="Familia", required=True)
    sequence = fields.Integer(default=10)
    keywords = fields.Char(
        string="Palabras clave",
        help="Separadas por comas. Basta el principio de la palabra: «albanil» "
        "vale para albañilería y albañiles. Sin acentos ni mayúsculas.",
    )
    origin = fields.Selection(ORIGINS, string="Origen", default="manual", readonly=True)
    to_review = fields.Boolean(
        string="Nueva, por revisar",
        help="La creó la IA para un capítulo que no encajaba en ninguna. Se usa ya; "
        "quita la marca cuando la hayas revisado.",
    )
    line_count = fields.Integer(string="Partidas", compute="_compute_line_count")
    mapping_ids = fields.One2many("assistant.chapter.mapping", "family_id")
    active = fields.Boolean(default=True)

    _sql_constraints = [("name_unique", "unique(name)", "Ya hay una familia así.")]

    def _compute_line_count(self):
        groups = (
            self.env["sale.order.line"]
            .sudo()
            ._read_group(
                [("assistant_family_id", "in", self.ids)],
                ["assistant_family_id"],
                ["__count"],
            )
        )
        counts = {family.id: count for family, count in groups}
        for family in self:
            family.line_count = counts.get(family.id, 0)

    def write(self, vals):
        res = super().write(vals)
        if "keywords" in vals or "active" in vals:
            # Lo clasificado por palabra clave se vuelve a mirar; lo de la IA y
            # lo corregido a mano se queda.
            self.env["assistant.chapter.mapping"].search(
                [("origin", "=", "keyword")]
            ).unlink()
            self.env["sale.order.line"]._assistant_family_reset()
        return res

    def action_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "sale.order.line",
            "view_mode": "tree",
            "views": [(self.env.ref(LINES_VIEW).id, "tree")],
            "domain": [("assistant_family_id", "=", self.id)],
        }

    # ------------------------------------------------------------------ #
    # Clasificar
    # ------------------------------------------------------------------ #
    @api.model
    def _by_keywords(self, text):
        """Las familias cuyas palabras clave salen en el texto, la primera la
        que sale antes («Pintura plástica en techos»: pintura, no techos)."""
        text, found = plain(text), []
        for family in self.search([]):
            hits = [
                match.start()
                for word in (family.keywords or "").split(",")
                if plain(word)
                for match in [re.search(r"\b" + re.escape(plain(word)), text)]
                if match
            ]
            if hits:
                found.append((min(hits), family.sequence, family.id))
        return self.browse([family_id for _pos, _seq, family_id in sorted(found)])

    @api.model
    def _from_answer(self, answer):
        """La familia que dice Gemini, comprobada: una que exista o una nueva
        con nombre corto y limpio. Lo demás se descarta (False)."""
        if not isinstance(answer, dict):
            return False
        name = answer.get("familia") or answer.get("nueva")
        if not isinstance(name, str):
            return False
        name = " ".join(name.split())
        if not re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ\- ]{3,40}", name):
            return False
        for family in self.with_context(active_test=False).search([]):
            if plain(family.name) == plain(name):
                if not family.active:
                    family.active = True
                return family
        if "nueva" not in answer:
            return False  # dijo una «existente» que no existe
        return self.create(
            {"name": name.capitalize(), "origin": "ai", "to_review": True}
        )


class AssistantChapterMapping(models.Model):
    _name = "assistant.chapter.mapping"
    _description = "Capítulo clasificado"
    _order = "name"

    name = fields.Char(string="Capítulo", required=True, readonly=True)
    family_id = fields.Many2one("assistant.chapter.family", string="Familia")
    origin = fields.Selection(MAPPING_ORIGINS, string="De dónde", readonly=True)
    mixed = fields.Boolean(
        string="Varias especialidades",
        readonly=True,
        help="El capítulo mezcla especialidades: cada partida va por su descripción.",
    )

    _sql_constraints = [("name_unique", "unique(name)", "Ese capítulo ya está.")]

    def write(self, vals):
        if "family_id" in vals and not self.env.context.get("assistant_family_code"):
            vals = dict(vals, origin="manual", mixed=False)
        res = super().write(vals)
        if "family_id" in vals:
            for mapping in self:
                self.env["sale.order.line"].sudo().search(
                    [("assistant_family_key", "=", mapping.name)]
                )._assistant_family_reset()
        return res
