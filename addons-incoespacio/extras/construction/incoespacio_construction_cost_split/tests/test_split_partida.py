from odoo.exceptions import UserError
from odoo.tests.common import Form, TransactionCase


class TestSplitPartida(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        expense = cls.env["account.account"].search(
            [
                ("account_type", "=", "expense"),
                ("company_id", "=", cls.env.company.id),
            ],
            limit=1,
        )
        cls.customer = cls.env["res.partner"].create({"name": "Cliente reparto"})
        cls.supplier = cls.env["res.partner"].create({"name": "Proveedor reparto"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Partida reparto",
                "type": "service",
                "taxes_id": [(5, 0, 0)],
                "supplier_taxes_id": [(5, 0, 0)],
                "property_account_expense_id": expense.id if expense else False,
            }
        )

        def partida(name):
            return (
                0,
                0,
                {
                    "name": name,
                    "product_id": cls.product.id,
                    "product_uom_qty": 1,
                    "price_unit": 100,
                    "tax_id": [(6, 0, [])],
                },
            )

        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "bc3": True,
                "order_line": [
                    (0, 0, {"display_type": "line_section", "name": "[C01] Obra"}),
                    partida("[UO01] Tabique"),
                    partida("[UO02] Techo"),
                ],
            }
        )
        cls.order.action_confirm()
        cls.uo1, cls.uo2 = cls.order.order_line.filtered(
            lambda line: not line.display_type
        )

    def _bill(self):
        return self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.supplier.id,
                "invoice_date": "2026-01-15",
                "project_id": self.order.project_id.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": "Material",
                            "quantity": 2,
                            "price_unit": 50,
                            "tax_ids": [(6, 0, [])],
                        },
                    )
                ],
            }
        )

    def _split(self, line, amounts):
        return self.env["construction.cost.split.wizard"].create(
            {
                "line_id": line.id,
                "split_line_ids": [
                    (0, 0, {"construction_line_id": partida.id, "amount": amount})
                    for partida, amount in amounts
                ],
            }
        )

    def test_split_keeps_total_and_assigns_partidas(self):
        bill = self._bill()
        line = bill.invoice_line_ids
        wizard = self._split(line, [(self.uo1, 60), (self.uo2, 40)])
        self.assertEqual(wizard.amount_remaining, 0)
        wizard.action_apply()
        lines = bill.invoice_line_ids
        self.assertEqual(len(lines), 2)
        self.assertAlmostEqual(sum(lines.mapped("price_subtotal")), 100)
        by_partida = {item.construction_line_id: item.price_subtotal for item in lines}
        self.assertAlmostEqual(by_partida[self.uo1], 60)
        self.assertAlmostEqual(by_partida[self.uo2], 40)

    def test_remaining_and_wrong_total(self):
        line = self._bill().invoice_line_ids
        wizard = self._split(line, [(self.uo1, 60), (self.uo2, 30)])
        self.assertEqual(wizard.amount_remaining, 10)
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_needs_two_partidas(self):
        line = self._bill().invoice_line_ids
        with self.assertRaises(UserError):
            self._split(line, [(self.uo1, 100)]).action_apply()

    def test_only_draft(self):
        bill = self._bill()
        bill.action_post()
        wizard = self._split(bill.invoice_line_ids, [(self.uo1, 60), (self.uo2, 40)])
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_assign_wizard_sets_partida(self):
        bill = self._bill()
        line = bill.invoice_line_ids
        action = bill.action_assign_partida()
        form = Form(
            self.env["construction.cost.assign.wizard"].with_context(
                **action["context"]
            )
        )
        wizard = form.save()
        self.assertEqual(wizard.line_ids.move_line_id, line)
        with self.assertRaises(UserError):
            wizard.action_apply()
        wizard.line_ids.construction_line_id = self.uo2
        wizard.action_apply()
        self.assertEqual(line.construction_line_id, self.uo2)
