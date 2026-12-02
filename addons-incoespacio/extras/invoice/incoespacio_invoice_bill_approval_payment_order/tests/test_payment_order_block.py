from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, new_test_user


class TestPaymentOrderBlock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(
            cls.env, login="jefe_remesa", groups="account.group_account_invoice"
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "Pinturas Remesa", "is_company": True}
        )
        cls.project = cls.env["project.project"].create(
            {"name": "Obra remesa", "user_id": cls.jefe.id}
        )
        cls.mode = cls.env["account.payment.mode"].create(
            {
                "name": "Transferencias a proveedores",
                "company_id": cls.env.company.id,
                "bank_account_link": "variable",
                "payment_order_ok": True,
                "payment_method_id": cls.env.ref(
                    "account.account_payment_method_manual_out"
                ).id,
            }
        )

    def _bill(self, ref):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.partner.id,
                "invoice_date": "2026-11-25",
                "ref": ref,
                "project_id": self.project.id,
                "payment_mode_id": self.mode.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Pintura %s" % ref,
                            "quantity": 1,
                            "price_unit": 100,
                            "tax_ids": [(6, 0, [])],
                        },
                    )
                ],
            }
        )
        bill.action_post()
        return bill

    def _approve(self, bill):
        bill.with_user(self.jefe)._bill_review_apply("approve", "Medido en obra")

    def test_pending_bill_does_not_enter_a_payment_order(self):
        bill = self._bill("R-1")
        with self.assertRaises(UserError):
            bill.create_account_payment_line()

    def test_approved_bill_enters(self):
        bill = self._bill("R-2")
        self._approve(bill)
        bill.create_account_payment_line()
        lines = self.env["account.payment.line"].search(
            [("move_line_id.move_id", "=", bill.id)]
        )
        self.assertTrue(lines)

    def test_rejected_after_adding_blocks_confirmation(self):
        bill = self._bill("R-3")
        self._approve(bill)
        bill.create_account_payment_line()
        order = (
            self.env["account.payment.line"]
            .search([("move_line_id.move_id", "=", bill.id)])
            .order_id
        )
        bill.with_user(self.jefe)._bill_review_apply("reject", "No era de esta obra")
        with self.assertRaises(UserError):
            order.draft2open()

    def test_wizard_does_not_offer_bills_without_review(self):
        pending = self._bill("R-4")
        approved = self._bill("R-5")
        self._approve(approved)
        order = self.env["account.payment.order"].create(
            {"payment_mode_id": self.mode.id, "payment_type": "outbound"}
        )
        wizard = (
            self.env["account.payment.line.create"]
            .with_context(active_model="account.payment.order", active_id=order.id)
            .create(
                {
                    "order_id": order.id,
                    "target_move": "posted",
                    "date_type": "due",
                    "due_date": "2026-12-31",
                    "payment_mode": "same",
                }
            )
        )
        found = self.env["account.move.line"].search(wizard.move_line_domain)
        self.assertIn(approved, found.move_id)
        self.assertNotIn(pending, found.move_id)
