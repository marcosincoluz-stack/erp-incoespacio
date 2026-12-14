from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)


class TestValuation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_rv", groups=MEASURER)
        cls.painter = cls.env["res.partner"].create({"name": "Pinturas García"})
        cls.order, cls.purchase = make_obra(cls.env, cls.jefe, cls.painter)
        cls.line = cls.purchase.order_line
        cls.Valuation = cls.env["construction.purchase.valuation"]

    def _measure(self, qty, user=None):
        self.line.with_user(user or self.jefe).measure_qty_origin = qty

    def _drafts(self):
        return self.Valuation.search(
            [("purchase_id", "=", self.purchase.id), ("state", "=", "draft")]
        )

    def test_two_measures_same_period_one_valuation(self):
        self._measure(300)
        self._measure(450)
        valuation = self._drafts()
        self.assertEqual(len(valuation), 1)
        self.assertTrue(valuation.name.startswith("RV/"))
        line = valuation.line_ids
        self.assertEqual(
            (line.qty_previous, line.qty_origin, line.qty_period), (0, 450, 450)
        )
        self.assertAlmostEqual(valuation.amount_total, 450 * 12.0)

    def test_send_needs_email_then_next_period_starts_from_sent(self):
        self._measure(300)
        valuation = self._drafts()
        with self.assertRaises(UserError):
            valuation.with_user(self.jefe).action_send()
        self.painter.email = "pintor@example.com"
        valuation.with_user(self.jefe).action_send()
        self.assertEqual(valuation.state, "sent")
        # Queda en su chatter: a quién, el asunto y el PDF.
        sent = valuation.message_ids.filtered(lambda m: m.message_type == "comment")
        self.assertEqual(sent.partner_ids, self.painter)
        self.assertTrue(sent.attachment_ids)
        self.assertIn(valuation.name, sent.subject)
        self.assertEqual(sent.author_id, self.jefe.partner_id)
        self.assertEqual(valuation.measure_ids.qty_origin, 300)
        self.assertIn(valuation.name, self.purchase.message_ids[:1].body)
        self._measure(450)
        new = self._drafts()
        self.assertNotEqual(new, valuation)
        self.assertEqual(self.purchase.valuation_count, 2)  # botón de la compra
        action = self.purchase.with_user(self.jefe).action_open_valuations()
        self.assertEqual(self.Valuation.search(action["domain"]), valuation | new)
        self.assertEqual(
            (new.line_ids.qty_previous, new.line_ids.qty_period), (300, 150)
        )

    def test_send_from_the_measure_screen_and_only_own_obra(self):
        self.painter.email = "pintor@example.com"
        self._measure(100)
        other = new_test_user(self.env, login="otro_rv", groups=MEASURER)
        with self.assertRaises(UserError):
            self._drafts().with_user(other).sudo(False).action_send()
        self.line.with_user(self.jefe).action_send_valuations()
        self.assertFalse(self._drafts())

    def test_site_email_and_copy_to_the_partner(self):
        with self.assertRaises(ValidationError):
            self.purchase._set_valuation_email("no es un correo")
        self.purchase._set_valuation_email(" obra@example.com ")
        for qty, partner_email in ((300, False), (450, "pintor@example.com")):
            self.painter.email = partner_email
            self._measure(qty)
            valuation = self._drafts()
            valuation.with_user(self.jefe).action_send()  # sin ficha: solo a obra
            sent = valuation.message_ids.filtered(lambda m: m.message_type == "comment")
            self.assertIn("obra@example.com", sent.partner_ids.mapped("email"))
            self.assertEqual(self.painter in sent.partner_ids, bool(partner_email), qty)

    def _resend(self, user, email):
        action = self.valuation.with_user(user).action_resend()
        composer = (
            self.env["mail.compose.message"]
            .with_user(user)
            .with_context(action["context"])
            .create({})
        )
        self.assertTrue(composer.attachment_ids)  # el PDF
        other = self.env["res.partner"].create({"name": email, "email": email})
        composer.partner_ids = other
        composer.action_send_mail()
        return other

    def test_resend_to_another_email_stays_in_the_chatter(self):
        self.painter.email = "pintor@example.com"
        self._measure(300)
        self.valuation = self._drafts()
        self.valuation.with_user(self.jefe).action_send()
        other = self._resend(self.jefe, "otro@example.com")
        sent = self.valuation.message_ids.filtered(
            lambda m: m.message_type == "comment"
        )
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0].partner_ids, other)
        self.assertFalse(self.purchase.valuation_email)  # solo ese envío
        stranger = new_test_user(self.env, login="otro_jefe_rv", groups=MEASURER)
        with self.assertRaises(AccessError):
            self.valuation.with_user(stranger).action_resend()

    def test_supplier_replies_go_to_the_invoice_mailbox(self):
        if "fetchmail.server" not in self.env:
            self.skipTest("Sin servidores de correo entrante")
        self.env["fetchmail.server"].create(
            {
                "name": "Facturas",
                "server": "imap.example.com",
                "server_type": "imap",
                "user": "facturas@example.com",
                "state": "done",
                "object_id": self.env.ref("account.model_account_move").id,
            }
        )
        self._measure(300)
        valuation = self._drafts()
        self.painter.email = "pintor@example.com"
        valuation.with_user(self.jefe).action_send()
        sent = valuation.message_ids.filtered(lambda m: m.message_type == "comment")
        self.assertIn("facturas@example.com", sent.reply_to)
