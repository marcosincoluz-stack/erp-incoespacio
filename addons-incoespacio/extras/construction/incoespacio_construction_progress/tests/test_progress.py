from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)

JEFE = MEASURER + ",sales_team.group_sale_salesman_all_leads"


class TestProgress(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_avance", groups=JEFE)
        cls.painter = cls.env["res.partner"].create({"name": "Pinturas Avance"})
        # 1000 m2 vendidos a 15; el proveedor, al precio de su compra.
        cls.order, cls.purchase = make_obra(cls.env, cls.jefe, cls.painter, qty=1000)
        cls.line = cls.purchase.order_line.filtered(lambda l: not l.display_type)
        cls.price = cls.line.price_unit

    def _bill(self, qty, post=True):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.painter.id,
                "invoice_date": "2026-12-01",
                "project_id": self.order.project_id.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Pintura",
                            "quantity": qty,
                            "price_unit": self.price,
                            "purchase_line_id": self.line.id,
                            "tax_ids": [(6, 0, [])],
                        },
                    )
                ],
            }
        )
        if post:
            bill.action_post()
        return bill

    def _row(self, user=None):
        order = self.order.with_user(user) if user else self.order
        order.invalidate_recordset(["progress_line_ids"])
        self.line.invalidate_recordset()
        return order.progress_line_ids

    def test_measured_invoiced_certified_and_graph(self):
        self.line.with_user(self.jefe).measure_qty_origin = 300
        row = self._row(self.jefe)
        self.assertEqual(row, self.line)
        self.assertAlmostEqual(row.progress_measured_pct, 30.0)
        self.assertAlmostEqual(row.amount_measured, 300 * self.price)
        self.assertEqual(row.progress_alert, "uncertified")

        action = self.order.action_create_certification()
        cert = self.env["construction.certification"].browse(action["res_id"])
        cert.line_ids.filtered(lambda l: not l.display_type).qty_origin = 300
        cert.action_confirm()
        row = self._row()
        self.assertAlmostEqual(row.progress_cert_pct, 30.0)
        self.assertFalse(row.progress_alert)

        draft = self._bill(300, post=False)  # un borrador no es facturado
        self.assertAlmostEqual(self._row().progress_invoiced_pct, 0.0)
        draft.action_post()
        self.assertAlmostEqual(self._row().progress_invoiced_pct, 30.0)
        self._bill(50)  # factura más de lo medido
        self.assertEqual(self._row().progress_alert, "over_invoiced")

        Report = self.env["construction.progress.report"]
        totals = {
            g["kind"]: g["amount"]
            for g in Report.read_group(
                [("order_id", "=", self.order.id)], ["amount"], ["kind"]
            )
        }
        self.assertAlmostEqual(totals["measured"], 300 * self.price)
        self.assertAlmostEqual(totals["invoiced"], 350 * self.price)
        self.assertAlmostEqual(totals["certified"], cert.amount_period_untaxed)
        action = self.order.action_open_progress_graph()
        self.assertEqual(action["res_model"], Report._name)

    def test_other_jefe_sees_nothing(self):
        self.line.with_user(self.jefe).measure_qty_origin = 100
        other = new_test_user(self.env, login="otro_avance", groups=JEFE)
        self.assertFalse(self._row(other))
        Report = self.env["construction.progress.report"].with_user(other)
        self.assertFalse(Report.search([("order_id", "=", self.order.id)]))
        mine = self.env["construction.progress.report"].with_user(self.jefe)
        self.assertTrue(mine.search([("order_id", "=", self.order.id)]))
