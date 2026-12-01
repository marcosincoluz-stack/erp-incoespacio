from odoo.tests.common import TransactionCase


class TestTalk(TransactionCase):
    def test_anyone_can_open_the_chat_with_incobot(self):
        # Sin avisos no había chat con IncoBot: el menú lo crea y lo abre.
        user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Sin avisos",
                    "login": "sin.avisos",
                    "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
                }
            )
        )
        bot = self.env.ref("incoespacio_assistant.partner_incobot_assistant")
        server_action = self.env.ref("incoespacio_assistant_ai.action_talk_to_incobot")
        action = server_action.with_user(user).run()
        channel = self.env["discuss.channel"].browse(action["context"]["active_id"])
        self.assertEqual(action["tag"], "mail.action_discuss")
        self.assertEqual(channel.channel_type, "chat")
        self.assertEqual(channel.channel_member_ids.partner_id, user.partner_id | bot)
        # La segunda vez, el mismo chat.
        again = server_action.with_user(user).run()
        self.assertEqual(again["context"]["active_id"], channel.id)
