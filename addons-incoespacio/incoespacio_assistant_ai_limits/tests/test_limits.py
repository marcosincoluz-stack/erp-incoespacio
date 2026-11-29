import time
from unittest.mock import MagicMock, patch

from odoo.tests.common import TransactionCase

from odoo.addons.incoespacio_assistant_ai_limits.models import question as limits

ANSWER = {
    "candidates": [{"content": {"role": "model", "parts": [{"text": "Hecho."}]}}],
    "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 2},
}


class TestLimits(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = (
            cls.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Lola Límites",
                    "login": "lola.limites",
                    "groups_id": [(6, 0, [cls.env.ref("base.group_user").id])],
                }
            )
        )
        bot = cls.env.ref("incoespacio_assistant.partner_incobot_assistant")
        cls.channel = (
            cls.env["discuss.channel"].with_user(cls.user).channel_get([bot.id])
        )
        cls.Question = cls.env["assistant.ai.question"]

    def _question(self, text="¿Qué tal?"):
        return self.Question.create(
            {"user_id": self.user.id, "channel_id": self.channel.id, "text": text}
        )

    def _gemini_http(self):
        """Gemini de mentira a nivel HTTP: guarda lo que se le manda."""
        self.payloads = []
        response = MagicMock(status_code=200)
        response.json.return_value = ANSWER

        def post(url, json=None, **kwargs):
            self.payloads.append(json)
            return response

        session = MagicMock()
        session.post.side_effect = post
        Secret = type(self.env["incoespacio.secret"])
        return (
            patch.object(Secret, "_get_secret", lambda self, key: "clave-de-prueba"),
            patch(
                "odoo.addons.incoespacio_assistant_ai.models.question_ai."
                "AiOcrService._new_session",
                return_value=session,
            ),
        )

    def test_out_of_time_it_answers_with_what_it_has(self):
        question = self._question()
        secret, http = self._gemini_http()
        with secret, http:
            question.with_context(assistant_started=time.monotonic())._gemini_call(
                "sistema", [], {}
            )
            late = time.monotonic() - limits.QUESTION_BUDGET - 1
            question.with_context(assistant_started=late)._gemini_call(
                "sistema", [], {}
            )
        self.assertNotIn("toolConfig", self.payloads[0])
        self.assertEqual(
            self.payloads[1]["toolConfig"], {"functionCallingConfig": {"mode": "NONE"}}
        )

    def test_time_and_slowest_query_are_saved(self):
        question = self._question()
        spec = {"name": "lenta", "description": "x", "parameters": {"type": "object"}}

        def slow(env):
            time.sleep(0.05)
            return {"ok": True}

        call = {
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [{"functionCall": {"name": "lenta", "args": {}}}],
                    }
                }
            ],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 2},
        }
        queue = [call, ANSWER]
        Model = type(self.Question)
        with (
            patch.object(Model, "_tools", lambda self: {"lenta": (spec, slow)}),
            patch.object(
                Model, "_gemini_call", side_effect=lambda *a, **k: queue.pop(0)
            ),
        ):
            question._answer_one()
        self.assertEqual(question.state, "done")
        self.assertEqual(question.slowest_tool, "lenta")
        self.assertGreaterEqual(question.slowest_tool_seconds, 0.05)
        self.assertGreaterEqual(question.duration, question.slowest_tool_seconds)

    def test_cron_leaves_the_rest_for_later_when_out_of_time(self):
        first, second = self._question("Una"), self._question("Otra")
        answered = []
        Model = type(self.Question)
        Cron = type(self.env["ir.cron"])
        with (
            patch.object(limits, "CRON_BUDGET", -1),
            patch.object(Model, "_answer_one", lambda self: answered.append(self.id)),
            patch.object(Cron, "_trigger", autospec=True) as trigger,
        ):
            self.Question._cron_answer()
        self.assertEqual(answered, [first.id])
        self.assertEqual(second.state, "pending")
        trigger.assert_called_once()
