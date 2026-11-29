import time

from odoo import fields, models
from odoo.tools import config

# docs/asistente-ia-rendimiento.md, sprint 4.
QUESTION_BUDGET = 60  # s: pasado esto, contesta con lo que ya ha reunido
CRON_BUDGET = 90  # s por vuelta del cron: el resto, en otra vuelta
SLOW = 15  # s: «Lentas» en la lista de preguntas


class AssistantAIQuestion(models.Model):
    _inherit = "assistant.ai.question"

    duration = fields.Float(string="Tiempo (s)", digits=(10, 1), readonly=True)
    slowest_tool = fields.Char(string="Consulta más lenta", readonly=True)
    slowest_tool_seconds = fields.Float(
        string="Tiempo de esa consulta (s)", digits=(10, 2), readonly=True
    )

    def _cron_answer(self):
        # De una en una y guardando cada respuesta: si el cron se corta (Odoo
        # lo mata al pasar de limit_time_cpu), lo contestado no se pierde y la
        # misma pregunta no vuelve a tumbarlo una y otra vez.
        start = time.monotonic()
        pending = self.search([("state", "=", "pending")], order="id", limit=20)
        for index, question in enumerate(pending):
            question._answer_one()
            if not config["test_enable"]:
                self.env.cr.commit()
            if time.monotonic() - start > CRON_BUDGET and index + 1 < len(pending):
                self.env.ref("incoespacio_assistant_ai.ir_cron_assistant_ai")._trigger()
                break

    def _answer_one(self):
        start = time.monotonic()
        result = super(
            AssistantAIQuestion, self.with_context(assistant_started=start)
        )._answer_one()
        self.duration = time.monotonic() - start
        return result

    def _gemini_call(self, system, contents, tools, last=False):
        started = self.env.context.get("assistant_started")
        if started and time.monotonic() - started > QUESTION_BUDGET:
            last = True  # sin más consultas: contesta ya
        return super()._gemini_call(system, contents, tools, last)

    def _run_tool(self, tools, name, args):
        start = time.monotonic()
        reply = super()._run_tool(tools, name, args)
        seconds = time.monotonic() - start
        if seconds > self.slowest_tool_seconds:
            self.write({"slowest_tool": name, "slowest_tool_seconds": seconds})
        return reply
