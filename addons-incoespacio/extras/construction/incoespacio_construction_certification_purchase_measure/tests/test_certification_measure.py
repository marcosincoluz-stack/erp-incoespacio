from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)

JEFE = MEASURER + ",incoespacio_invoice_bill_approval.group_bill_reviewer"


class TestCertificationMeasure(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_cert", groups=JEFE)
        cls.painter = cls.env["res.partner"].create({"name": "Pinturas García"})
        cls.order, cls.purchase = make_obra(cls.env, cls.jefe, cls.painter)
        cls.purchase.order_line.with_user(cls.jefe).measure_qty_origin = 300

    def _cert(self):
        action = self.order.action_create_certification()
        return self.env["construction.certification"].browse(action["res_id"])

    def _line(self, cert):
        return cert.line_ids.filtered(lambda l: not l.display_type)

    def _bill(self, amount=100.0):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.painter.id,
                "invoice_date": "2026-11-26",
                "project_id": self.order.project_id.id,
                "invoice_line_ids": [
                    (0, 0, {"name": "Extra", "quantity": 1, "price_unit": amount})
                ],
            }
        )
        bill.action_post()
        return bill

    def test_fill_from_supplier_measures(self):
        cert = self._cert()
        line = self._line(cert)
        self.assertEqual(line.qty_supplier_measured, 300)
        self.assertEqual(cert.measured_line_count, 1)
        cert.action_fill_from_measures()
        self.assertEqual(line.qty_origin, 300)
        self.assertEqual(line.qty_period, 300)
        cert.invalidate_recordset(["measured_line_count"])
        self.assertEqual(cert.measured_line_count, 0)

    def test_measures_after_the_cert_date_do_not_count(self):
        cert = self._cert()
        cert.date = cert.date - timedelta(days=1)
        self.assertEqual(self._line(cert).qty_supplier_measured, 0)

    def test_cannot_certify_with_bills_waiting_review(self):
        bill = self._bill()
        cert = self._cert()
        self._line(cert).qty_origin = 300
        self.assertEqual(cert.review_pending_bill_ids, bill)
        with self.assertRaises(UserError):
            cert.action_confirm()
        action = cert.action_open_review_pending()
        self.assertEqual(action["domain"], [("id", "in", bill.ids)])
        bill.with_user(self.jefe)._bill_review_apply("approve")
        cert.invalidate_recordset(["review_pending_bill_ids", "review_pending_count"])
        cert.action_confirm()
        self.assertEqual(bill.certification_id, cert)

    def test_rejected_bill_is_not_cost_to_measure(self):
        bill = self._bill()
        bill.with_user(self.jefe)._bill_review_apply("reject", "No es de esta obra")
        cert = self._cert()
        self.assertNotIn(bill, cert.pending_bill_ids)
        self._line(cert).qty_origin = 300
        cert.action_confirm()
        self.assertFalse(bill.certification_id)

    def test_supplier_measured_over_client_certified_is_noted(self):
        cert = self._cert()
        self._line(cert).qty_origin = 200  # al proveedor se le midieron 300
        cert.action_confirm()
        notes = " ".join(cert.message_ids.mapped("body"))
        self.assertIn("proveedor 300", notes)
        self.assertIn("cliente 200", notes)
