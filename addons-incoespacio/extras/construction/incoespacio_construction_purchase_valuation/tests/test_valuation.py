from odoo.exceptions import UserError, ValidationError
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
        mail = self.env["mail.mail"].search(
            [("model", "=", valuation._name), ("res_id", "=", valuation.id)]
        )
        self.assertTrue(mail.attachment_ids)
        self.assertIn(valuation.name, mail.subject)
        self.assertIn(valuation.name, self.purchase.message_ids[:1].body)
        self._measure(450)
        new = self._drafts()
        self.assertNotEqual(new, valuation)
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
        Mail = self.env["mail.mail"]
        for qty, partner_email in ((300, False), (450, "pintor@example.com")):
            self.painter.email = partner_email
            self._measure(qty)
            valuation = self._drafts()
            valuation.with_user(self.jefe).action_send()  # sin ficha: solo a obra
            mail = Mail.search(
                [("model", "=", valuation._name), ("res_id", "=", valuation.id)]
            )
            self.assertEqual(mail.email_to, "obra@example.com")
            expected = self.painter if partner_email else self.painter.browse()
            self.assertEqual(mail.recipient_ids, expected)
