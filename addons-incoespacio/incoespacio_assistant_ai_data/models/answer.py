import re

from markupsafe import Markup, escape

from odoo import models

# docs/asistente-ia-proveedores.md, sprint 2. Gemini escribe algo de Markdown
# aunque se le pida texto normal: lo poco que vale se pasa a HTML aquí,
# siempre DESPUÉS de escapar, así que la IA sigue sin poder meter HTML suyo.
BOLD = re.compile(r"\*\*(.+?)\*\*")
TITLE = re.compile(r"^\s*#{1,6}\s+(.+)$")
BULLET = re.compile(r"^\s*[-*•]\s+")
CODE = re.compile(r"`([^`]+)`")
ITALIC = re.compile(r"(?<![*\w])\*(?![\s*])([^*]+?)(?<!\s)\*(?![*\w])")
RULES = """
Más reglas:
- Si la pregunta se puede contestar con las herramientas, consulta y contesta.
  No ofrezcas hacerlo ni acabes con «¿te interesa…?» o «¿quieres que…?»:
  hazlo. Pregunta de vuelta solo si falta un dato imprescindible (qué obra,
  qué fechas).
- Margen y desviación son cosas distintas: margen = certificado − coste;
  desviación = objetivo ejecutado − coste. No escribas «margen/desviación».
- No pongas nombres internos de los datos (vs_objetivo_pct, desviacion_pct…):
  dilo en palabras («un 5 % por debajo del objetivo»).
- Para «¿por qué va mal (o bien)…?» el resumen de la obra no basta: mira
  también sus partidas (las que más se desvían y las de coste sin avance) y
  di cada causa con su cifra, también lo que esté sin imputar.
- Si un dato sale como «[texto sospechoso omitido]», no lo sustituyas por otro:
  di que ese registro tiene un texto sospechoso y que conviene revisarlo.
"""


class AssistantAIQuestion(models.Model):
    _inherit = "assistant.ai.question"

    def _system(self):
        return super()._system() + RULES

    @staticmethod
    def _to_html(text):
        lines = []
        for line in (text or "").splitlines():
            line = str(escape(line))
            line = TITLE.sub(r"**\1**", line)
            line = BULLET.sub("• ", line)
            line = CODE.sub(r"\1", BOLD.sub(r"<strong>\1</strong>", line))
            lines.append(Markup(ITALIC.sub(r"<em>\1</em>", line)))
        return Markup("<p>%s</p>") % Markup("<br/>").join(lines)
