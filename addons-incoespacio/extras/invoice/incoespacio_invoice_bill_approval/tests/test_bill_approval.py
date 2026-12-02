from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, new_test_user


class TestBillApproval(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(
            cls.env, login="jefe_obra", groups="account.group_account_invoice"
        )
        cls.other = new_test_user(
            cls.env, login="otro_jefe", groups="account.group_account_invoice"
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "Pinturas García", "is_company": True}
        )
        cls.project = cls.env["project.project"].create(
            {"name": "Calle Mayor", "user_id": cls.jefe.id}
        )
        cls.bank = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.env.company.id)], limit=1
        )

    def _bill(self, price=100.0, post=True, move_type="in_invoice", **extra):
        vals = {
            "move_type": move_type,
            "partner_id": self.partner.id,
            "invoice_date": "2026-11-25",
            "project_id": self.project.id,
            "invoice_line_ids": [
                (
                    0,
                    0,
                    {
                        "name": "Pintura paredes",
                        "quantity": 1,
                        "price_unit": price,
                        "tax_ids": [(6, 0, [])],
                    },
                )
            ],
        }
        vals.update(extra)
        move = self.env["account.move"].create(vals)
        if post:
            move.action_post()
        return move

    def _review(self, moves, action, note=False, user=None):
        moves = moves.with_user(user) if user else moves
        ctx = moves.with_context(bill_review_action=action).action_bill_review()
        wizard = (
            self.env["bill.review.wizard"]
            .with_user(moves.env.user)
            .with_context(**ctx["context"])
            .create({"note": note})
        )
        return wizard.action_confirm()

    def _pay(self, bill):
        return (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=bill.ids)
            .create({"journal_id": self.bank.id})
            ._create_payments()
        )

    def test_new_bill_waits_refund_does_not(self):
        bill = self._bill()
        refund = self._bill(move_type="in_refund")
        self.assertEqual(bill.bill_review_state, "pending")
        self.assertEqual(bill.bill_reviewer_id, self.jefe)
        self.assertEqual(refund.bill_review_state, "approved")

    def test_only_the_jefe_recognizes(self):
        bill = self._bill()
        with self.assertRaises(UserError):
            self._review(bill, "approve", user=self.other)
        with self.assertRaises(UserError):
            self._review(bill, "approve")  # facturación: solo puede forzar
        self._review(bill, "approve", user=self.jefe)
        self.assertEqual(bill.bill_review_state, "approved")
        self.assertEqual(bill.bill_review_uid, self.jefe)

    def test_payment_blocked_until_recognized(self):
        bill = self._bill()
        with self.assertRaises(UserError):
            bill.action_register_payment()
        with self.assertRaises(UserError):
            self._pay(bill)
        self._review(bill, "approve", user=self.jefe)
        self._pay(bill)
        self.assertIn(bill.payment_state, ("paid", "in_payment"))

    def test_bank_reconcile_is_blocked_too(self):
        bill = self._bill()
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": self.partner.id,
                "amount": 100,
                "journal_id": self.bank.id,
            }
        )
        payment.action_post()
        lines = (payment.line_ids + bill.line_ids).filtered(
            lambda l: l.account_id == bill.partner_id.property_account_payable_id
        )
        with self.assertRaises(UserError):
            lines.reconcile()

    def test_refund_can_offset_a_pending_bill(self):
        bill = self._bill()
        refund = self._bill(move_type="in_refund")
        lines = (bill.line_ids + refund.line_ids).filtered(
            lambda l: l.account_type == "liability_payable"
        )
        lines.reconcile()
        self.assertEqual(bill.payment_state, "reversed")

    def test_force_needs_validator_and_reason(self):
        bill = self._bill()
        with self.assertRaises(UserError):
            self._review(bill, "force", note="urgente", user=self.jefe)
        with self.assertRaises(UserError):
            self._review(bill, "force")
        self._review(bill, "force", note="Proveedor bloquea la obra si no cobra")
        self.assertEqual(bill.bill_review_state, "forced")
        self._pay(bill)

    def test_reject_needs_reason_and_blocks(self):
        bill = self._bill()
        with self.assertRaises(UserError):
            self._review(bill, "reject", user=self.jefe)
        self._review(bill, "reject", note="Solo se han hecho 200 m²", user=self.jefe)
        self.assertEqual(bill.bill_review_state, "rejected")
        with self.assertRaises(UserError):
            bill.action_register_payment()
        atype = self.env.ref(
            "incoespacio_invoice_bill_approval.alert_type_bill_rejected"
        )
        self.assertIn(bill, [row[0] for row in atype._collect()])

    def test_approved_bill_changed_goes_back_to_pending(self):
        bill = self._bill(post=False)
        self._review(bill, "approve", user=self.jefe)
        self.assertEqual(bill.bill_review_state, "approved")
        bill.write(
            {"invoice_line_ids": [(1, bill.invoice_line_ids.id, {"price_unit": 150})]}
        )
        self.assertEqual(bill.bill_review_state, "pending")

    def test_repeated_lines_need_a_note(self):
        first = self._bill()
        self._review(first, "approve", user=self.jefe)
        copy = self._bill()
        self.assertEqual(copy.bill_repeat_count, 1)
        with self.assertRaises(UserError):
            self._review(copy, "approve", user=self.jefe)
        self._review(copy, "approve", note="Es la segunda planta", user=self.jefe)
        self.assertEqual(copy.bill_review_state, "approved")

    def test_not_obra_bill_needs_a_second_person(self):
        bill = self._bill(project_id=False, construction_not_job=True)
        self.assertFalse(bill.bill_reviewer_id)
        with self.assertRaises(UserError):
            self._review(bill, "approve")  # la sacó de obra quien la crea
        other = new_test_user(
            self.env,
            login="otra_facturacion",
            groups="account.group_account_invoice,incoespacio_security.group_invoice_validator",
        )
        self._review(bill, "approve", user=other)
        self.assertEqual(bill.bill_review_state, "approved")

    def test_pending_alert_goes_to_the_jefe(self):
        bill = self._bill()
        atype = self.env.ref(
            "incoespacio_invoice_bill_approval.alert_type_bill_review_pending"
        )
        rows = {row[0]: row for row in atype._collect()}
        self.assertEqual(rows[bill][1], self.jefe)
        self._review(bill, "approve", user=self.jefe)
        self.assertNotIn(bill, [row[0] for row in atype._collect()])

    def test_jefe_with_only_the_review_permission(self):
        reviewer = (
            "base.group_user,incoespacio_invoice_bill_approval.group_bill_reviewer"
        )
        solo = new_test_user(self.env, login="jefe_solo", groups=reviewer)
        obra = self.env["project.project"].create(
            {"name": "Obra de Solo", "user_id": solo.id}
        )
        mine = self._bill(project_id=obra.id)
        other = self._bill()
        Move = self.env["account.move"].with_user(solo)
        self.assertEqual(Move.search([("id", "in", (mine | other).ids)]), mine)
        with self.assertRaises(AccessError):
            other.with_user(solo).read(["ref"])
        with self.assertRaises(AccessError):
            mine.with_user(solo).write({"ref": "CAMBIADA"})
        with self.assertRaises(UserError):
            mine.with_user(solo).action_register_payment()
        # Su ficha ligera carga y lee sin permisos de contabilidad.
        form_id = mine.with_user(solo).get_formview_id()
        light = self.env.ref("incoespacio_invoice_bill_approval.view_bill_review_form")
        self.assertEqual(form_id, light.id)
        Move.get_views([(form_id, "form")])
        mine.with_user(solo).read(
            [
                "partner_id",
                "ref",
                "amount_total",
                "bill_check_reasons",
                "bill_review_state",
            ]
        )
        mine.invoice_line_ids.with_user(solo).read(
            ["name", "quantity", "price_unit", "price_subtotal", "bill_repeat_move_id"]
        )
        self._review(mine, "approve", user=solo)
        self.assertEqual(mine.bill_review_state, "approved")
        self.assertEqual(mine.message_ids[:1].author_id, solo.partner_id)

    def test_accountant_with_review_permission_still_sees_everything(self):
        groups = (
            "account.group_account_invoice,"
            "incoespacio_invoice_bill_approval.group_bill_reviewer"
        )
        both = new_test_user(self.env, login="contable_jefe", groups=groups)
        bills = self._bill() | self._bill(price=50)
        found = (
            self.env["account.move"].with_user(both).search([("id", "in", bills.ids)])
        )
        self.assertEqual(found, bills)
        self.assertNotEqual(
            bills[0].with_user(both).get_formview_id(),
            self.env.ref("incoespacio_invoice_bill_approval.view_bill_review_form").id,
        )

    def test_bank_account_change_cancels_the_approval(self):
        bank_a = self.env["res.partner.bank"].create(
            {"acc_number": "ES9121000418450200051332", "partner_id": self.partner.id}
        )
        bank_b = self.env["res.partner.bank"].create(
            {"acc_number": "ES7921000813610123456789", "partner_id": self.partner.id}
        )
        bill = self._bill(post=False, partner_bank_id=bank_a.id)
        self._review(bill, "approve", user=self.jefe)
        bill.partner_bank_id = bank_b
        self.assertEqual(bill.bill_review_state, "pending")

    def test_marking_not_obra_cancels_the_approval(self):
        bill = self._bill(post=False)
        self._review(bill, "approve", user=self.jefe)
        bill.write({"project_id": False, "construction_not_job": True})
        self.assertEqual(bill.bill_review_state, "pending")
        self.assertEqual(bill.bill_not_job_uid, self.env.user)
        with self.assertRaises(UserError):
            self._review(bill, "approve")

    def test_obra_without_owner_cannot_be_recognized(self):
        orphan = self.env["project.project"].create(
            {"name": "Obra sin jefe", "user_id": False}
        )
        bill = self._bill(project_id=orphan.id)
        self.assertTrue(bill.bill_review_no_owner)
        self.assertFalse(bill.bill_can_review)
        with self.assertRaises(UserError):
            self._review(bill, "approve")
        self._review(bill, "force", note="Urgente: asignado responsable después")
        self.assertEqual(bill.bill_review_state, "forced")

    def test_only_accounting_manager_forces(self):
        clerk = new_test_user(
            self.env,
            login="solo_facturacion",
            groups="account.group_account_invoice,incoespacio_security.group_invoice_validator",
        )
        bill = self._bill()
        with self.assertRaises(UserError):
            self._review(bill, "force", note="urgente", user=clerk)
