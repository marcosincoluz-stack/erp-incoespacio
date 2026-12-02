from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    make_obra,
)

SITE_MANAGER = (
    "base.group_user,incoespacio_invoice_bill_purchase_match.group_site_manager"
)


class TestPurchaseMatch(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"vat": "B25962432", "name": "Incoespacio, S.L."})
        cls.jefe = new_test_user(cls.env, login="jefe_match", groups=SITE_MANAGER)
        cls.painter = cls.env["res.partner"].create(
            {"name": "Pinturas García", "is_company": True, "vat": "B11111111"}
        )
        cls.order1, cls.purchase1 = make_obra(cls.env, cls.jefe, cls.painter)
        cls.order2, cls.purchase2 = make_obra(cls.env, cls.jefe, cls.painter)
        cls.order2.project_id.name = "Calle Sol"

    def _measure(self, purchase, qty):
        purchase.order_line.with_user(self.jefe).measure_qty_origin = qty

    def _ocr(self, qty, price=12.0, numero="F-1", text="Pintura paredes"):
        move = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.painter.id}
        )
        move._apply_ai_extracted_data(
            {
                "factura": {"numero": numero, "fecha_emision": "2026-11-26"},
                "emisor": {"cif": "B11111111", "nombre": "Pinturas García"},
                "receptor": {"cif": "B25962432", "nombre": "Incoespacio SL"},
                "lineas": [
                    {
                        "descripcion": text,
                        "cantidad": qty,
                        "precio_unitario": price,
                        "porcentaje_iva": 0,
                        "subtotal": qty * price,
                    }
                ],
                "pago": {},
            },
            force=True,
        )
        return move

    def test_site_manager_has_both_permissions(self):
        self.assertTrue(
            self.jefe.has_group("incoespacio_invoice_bill_approval.group_bill_reviewer")
        )
        self.assertTrue(
            self.jefe.has_group(
                "incoespacio_construction_purchase_measure.group_purchase_measurer"
            )
        )

    def test_bill_finds_the_measured_obra_and_is_approved(self):
        self._measure(self.purchase1, 300)
        bill = self._ocr(300)
        self.assertEqual(bill.bill_purchase_state, "matched")
        self.assertEqual(bill.bill_purchase_id, self.purchase1)
        self.assertEqual(bill.project_id, self.order1.project_id)
        line = bill.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        self.assertEqual(line.purchase_line_id, self.purchase1.order_line)
        self.assertEqual(line.construction_line_id, self.order1.order_line)
        self.assertFalse(bill.bill_check_reasons)
        self.assertEqual(bill.bill_review_state, "approved")
        self.assertEqual(bill.bill_review_uid, self.jefe)

    def test_copy_of_last_month_is_blocked(self):
        self._measure(self.purchase1, 300)
        first = self._ocr(300)
        first.action_post()
        copy = self._ocr(300, numero="F-2")
        self.assertEqual(copy.bill_purchase_state, "unmatched")
        self.assertEqual(copy.bill_review_state, "pending")
        self.assertIn("No hay nada medido", copy.bill_check_reasons)

    def test_valuation_reference_and_differences(self):
        self._measure(self.purchase1, 300)
        valuation = self.env["construction.purchase.valuation"].search(
            [("purchase_id", "=", self.purchase1.id)]
        )
        bill = self._ocr(
            400, text="Pintura paredes %s" % valuation.name.replace("/", "-")
        )
        self.assertEqual(bill.bill_purchase_id, self.purchase1)
        self.assertEqual(bill.bill_valuation_id, valuation)
        self.assertIn("relación valorada", bill.bill_check_reasons)
        self.assertIn("facturado a origen 400", bill.bill_check_reasons)
        self.assertEqual(bill.bill_review_state, "pending")

    def test_right_amount_with_reference_marks_valuation_invoiced(self):
        self._measure(self.purchase1, 300)
        valuation = self.env["construction.purchase.valuation"].search(
            [("purchase_id", "=", self.purchase1.id)]
        )
        bill = self._ocr(300, numero=valuation.name)
        self.assertEqual(bill.bill_review_state, "approved")
        bill.action_post()
        self.assertEqual(valuation.state, "invoiced")

    def test_two_obras_fit_and_facturacion_chooses(self):
        self._measure(self.purchase1, 300)
        self._measure(self.purchase2, 300)
        bill = self._ocr(300)
        self.assertEqual(bill.bill_purchase_state, "ambiguous")
        self.assertEqual(
            bill.bill_purchase_candidate_ids, self.purchase1 | self.purchase2
        )
        self.assertEqual(bill.bill_review_state, "pending")
        bill.bill_purchase_id = self.purchase2
        self.assertEqual(bill.project_id, self.order2.project_id)
        self.assertEqual(bill.bill_review_state, "approved")

    def test_obra_name_in_the_invoice_breaks_the_tie(self):
        self._measure(self.purchase1, 300)
        self._measure(self.purchase2, 300)
        bill = self._ocr(300, text="Pintura paredes obra Calle Sol")
        self.assertEqual(bill.bill_purchase_id, self.purchase2)
