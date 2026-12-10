import json

from odoo.exceptions import ValidationError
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

    def _ocr(
        self,
        qty,
        price=12.0,
        numero="F-1",
        text="Pintura paredes",
        subtotal=None,
        refs=None,
    ):
        move = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.painter.id}
        )
        move._apply_ai_extracted_data(
            {
                "factura": {
                    "numero": numero,
                    "fecha_emision": "2026-11-26",
                    "referencias": refs or [],
                },
                "emisor": {"cif": "B11111111", "nombre": "Pinturas García"},
                "receptor": {"cif": "B25962432", "nombre": "Incoespacio SL"},
                "lineas": [
                    {
                        "descripcion": text,
                        "cantidad": qty,
                        "precio_unitario": price,
                        "porcentaje_iva": 0,
                        "subtotal": qty * price if subtotal is None else subtotal,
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
        # Certifica desde Ventas y ve todas las obras, también las de otros.
        self.assertTrue(self.jefe.has_group("sales_team.group_sale_salesman_all_leads"))
        # Hace el presupuesto BC3 de sus obras y lo sube él.
        self.assertTrue(self.jefe.has_group("bc3_importer.group_bc3_user"))
        self.assertTrue(self.jefe.has_group("base.group_partner_manager"))
        other = new_test_user(self.env, login="otro_jefe", groups=SITE_MANAGER)
        order3, _purchase3 = make_obra(self.env, other, self.painter)
        orders = self.order1 | order3
        found = (
            self.env["sale.order"]
            .with_user(self.jefe)
            .search([("id", "in", orders.ids)])
        )
        self.assertEqual(found, orders)
        action = order3.with_user(self.jefe).action_create_certification()
        self.assertTrue(action["res_id"])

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

    def test_other_price_says_the_price_not_out_of_contract(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        bill = self._ocr(300, price=12.3, numero=valuation.name)
        self.assertEqual(bill.bill_purchase_id, self.purchase1)
        self.assertIn("precio 12.30, pactado 12.00", bill.bill_check_reasons)
        self.assertNotIn("fuera de contrato", bill.bill_check_reasons)
        self.assertEqual(bill.bill_review_state, "pending")

    def test_reference_read_by_the_ocr_finds_the_purchase(self):
        """«Su referencia: relación valorada RV/…» llega en factura.referencias,
        no en las líneas: con otro precio, solo la referencia la enlaza."""
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        refs = ["relación valorada %s" % valuation.name]
        bill = self._ocr(300, price=12.3, numero="PI-7", refs=refs)
        self.assertEqual(bill.bill_valuation_id, valuation)
        self.assertIn("precio 12.30, pactado 12.00", bill.bill_check_reasons)
        # «Buscar compra» a mano relee lo que guardó el OCR.
        bill.write({"bill_purchase_id": False, "bill_valuation_id": False})
        bill.ocr_raw_extracted_json = json.dumps({"factura": {"referencias": refs}})
        bill.action_bill_purchase_match()
        self.assertEqual(bill.bill_valuation_id, valuation)

    def test_other_price_picks_the_closest_of_similar_lines(self):
        line = self.purchase1.order_line
        line.copy({"order_id": self.purchase1.id, "name": "Pintura techos"})
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        bill = self._ocr(300, price=12.3, numero=valuation.name)
        self.assertEqual(bill.invoice_line_ids.purchase_line_id, line)
        self.assertIn("precio 12.30, pactado 12.00", bill.bill_check_reasons)

    def test_site_manager_accepts_other_price_valuation_invoiced(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        bill = self._ocr(300, price=12.3, numero=valuation.name)
        bill._bill_review_set("approved", "Subida pactada en obra")
        bill.action_post()
        self.assertEqual(valuation.state, "invoiced")

    def test_rejected_bill_does_not_hold_the_valuation(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        wrong = self._ocr(320, numero=valuation.name)
        wrong._bill_review_set("rejected", "Ha medido de más")
        right = self._ocr(300, numero=valuation.name + " R")
        self.assertNotIn("ya la cobra", right.bill_check_reasons or "")
        self.assertEqual(right.bill_review_state, "approved")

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

    # -- Facturas como las de verdad ------------------------------------------

    def _valuation(self, purchase, send=False):
        valuation = self.env["construction.purchase.valuation"].search(
            [("purchase_id", "=", purchase.id), ("state", "=", "draft")]
        )
        if send:
            self.painter.email = "pintor@example.com"
            valuation.action_send()
        return valuation

    def test_lines_without_reference_mark_the_sent_valuation_invoiced(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1, send=True)
        partial = self._ocr(200, numero="F-0")  # otro importe: no es esa relación
        self.assertFalse(partial.bill_valuation_id)
        partial.unlink()
        bill = self._ocr(300)
        self.assertEqual(bill.bill_valuation_id, valuation)  # cuadra por líneas
        bill.action_post()
        self.assertEqual(valuation.state, "invoiced")

    def test_discount_line_fits(self):
        self._measure(self.purchase1, 300)
        bill = self._ocr(300, price=15.0, subtotal=3600.0)  # 20 % de descuento
        self.assertEqual(bill.bill_purchase_id, self.purchase1)
        self.assertEqual(bill.bill_review_state, "approved")

    def test_rounding_within_tolerance_but_not_a_real_difference(self):
        self._measure(self.purchase1, 300)
        rounded = self._ocr(300, price=12.04)
        self.assertEqual(rounded.bill_review_state, "approved")
        self._measure(self.purchase2, 300)
        dearer = self._ocr(300, price=12.5, numero="F-CARA")
        self.assertEqual(dearer.bill_purchase_state, "unmatched")
        self.assertEqual(dearer.bill_review_state, "pending")

    def test_single_line_invoice_with_reference(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        bill = self._ocr(
            1, price=3600.0, numero=valuation.name, text="Certificación nº 1"
        )
        self.assertEqual(bill.bill_match_mode, "valuation")
        self.assertEqual(bill.bill_valuation_id, valuation)
        self.assertFalse(bill.invoice_line_ids.purchase_line_id)
        self.assertFalse(bill.bill_check_reasons)
        self.assertEqual(bill.bill_review_state, "approved")
        self.assertEqual(bill.bill_review_uid, self.jefe)
        bill.action_post()
        self.assertEqual(valuation.state, "invoiced")

    def test_single_line_invoice_without_reference(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1, send=True)
        bill = self._ocr(1, price=3600.0, text="Trabajos de pintura noviembre")
        self.assertEqual(bill.bill_valuation_id, valuation)
        self.assertEqual(bill.bill_review_state, "approved")

    def test_same_valuation_twice_is_blocked(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        first = self._ocr(1, price=3600.0, numero=valuation.name, text="Cert. 1")
        first.action_post()
        again = self._ocr(
            1, price=3600.0, numero=valuation.name + " bis", text="Cert. 1"
        )
        self.assertIn("ya la cobra", again.bill_check_reasons)
        self.assertEqual(again.bill_review_state, "pending")

    def test_after_a_valuation_bill_only_the_new_part_fits(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        self._ocr(1, price=3600.0, numero=valuation.name, text="Cert. 1").action_post()
        self._measure(self.purchase1, 450)
        whole = self._ocr(300, numero="F-OTRA")
        self.assertEqual(whole.bill_purchase_state, "unmatched")
        new_part = self._ocr(150, numero="F-NUEVA")
        self.assertEqual(new_part.bill_purchase_id, self.purchase1)
        self.assertEqual(new_part.bill_review_state, "approved")

    def test_two_drafts_with_the_same_valuation_neither_is_paid_alone(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        first = self._ocr(1, price=3600.0, numero=valuation.name, text="Cert. 1")
        self.assertEqual(first.bill_review_state, "approved")
        second = self._ocr(
            1, price=3600.0, numero=valuation.name + " bis", text="Cert. 1"
        )
        self.assertEqual(second.bill_review_state, "pending")
        self.assertIn("ya la cobra", second.bill_check_reasons)
        # Al publicar la primera se vuelve a comprobar: ve la segunda y se retira.
        first.action_post()
        self.assertEqual(first.bill_review_state, "pending")
        self.assertFalse(first.bill_auto_approved)

    def test_deleting_the_copy_clears_the_other(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        first = self._ocr(1, price=3600.0, numero=valuation.name, text="Cert. 1")
        copy = self._ocr(1, price=3600.0, numero=valuation.name, text="Cert. 1")
        self.assertIn("ya la cobra", copy.bill_check_reasons)
        first.unlink()
        self.assertNotIn("ya la cobra", copy.bill_check_reasons or "")

    def test_total_margin_is_fixed_not_a_percentage(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1)
        # 0,5 % de 3.600 serían 18 €: con margen fijo de 1 € no pasa.
        bill = self._ocr(1, price=3610.0, numero=valuation.name, text="Cert. 1")
        self.assertEqual(bill.bill_review_state, "pending")
        self.assertIn("relación valorada", bill.bill_check_reasons)

    def test_bill_with_purchase_cannot_be_marked_not_obra(self):
        self._measure(self.purchase1, 300)
        bill = self._ocr(300)
        with self.assertRaises(ValidationError):
            bill.construction_not_job = True
