import json

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestBillCheck(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"vat": "B25962432", "name": "Incoespacio, S.L."})
        cls.partner = cls.env["res.partner"].create(
            {"name": "Pinturas García", "is_company": True, "vat": "B11111111"}
        )
        cls.project = cls.env["project.project"].create({"name": "Calle Mayor"})
        cls.other_project = cls.env["project.project"].create({"name": "Otra obra"})

    def _bill(self, lines, ref=False, partner=None, project=None, post=False):
        vals = {
            "move_type": "in_invoice",
            "partner_id": (partner or self.partner).id,
            "invoice_date": "2026-11-25",
            "ref": ref,
            "invoice_line_ids": [
                (
                    0,
                    0,
                    {
                        "name": name,
                        "quantity": qty,
                        "price_unit": price,
                        "tax_ids": [(6, 0, [])],
                    },
                )
                for name, qty, price in lines
            ],
        }
        if project is False:
            vals["construction_not_job"] = True
        else:
            vals["project_id"] = (project or self.project).id
        move = self.env["account.move"].create(vals)
        if post:
            move.action_post()
        return move

    def test_copied_line_is_marked(self):
        first = self._bill([("Pintura plástica paredes planta 1", 300, 5.9)], post=True)
        copy = self._bill(
            [
                ("Pintura plástica paredes planta 1", 300, 5.9),
                ("Pintura techos", 100, 7.2),
            ]
        )
        repeated = copy.invoice_line_ids.filtered("bill_repeat_line_id")
        self.assertEqual(len(repeated), 1)
        self.assertEqual(repeated.bill_repeat_move_id, first)
        self.assertFalse(repeated.bill_repeat_recurrent)
        self.assertEqual(copy.bill_repeat_count, 1)
        self.assertIn("ya facturada", copy.bill_check_reasons)

    def test_other_quantity_or_obra_is_not_marked(self):
        self._bill([("Pintura paredes", 300, 5.9)], post=True)
        more = self._bill([("Pintura paredes", 150, 5.9)])
        elsewhere = self._bill(
            [("Pintura paredes", 300, 5.9)], project=self.other_project
        )
        self.assertFalse(more.invoice_line_ids.bill_repeat_line_id)
        self.assertFalse(elsewhere.invoice_line_ids.bill_repeat_line_id)

    def test_monthly_line_is_recurrent(self):
        for _month in range(2):
            self._bill([("Alquiler andamio mensual", 1, 450)], post=True)
        third = self._bill([("Alquiler andamio mensual", 1, 450)])
        line = third.invoice_line_ids
        self.assertTrue(line.bill_repeat_line_id)
        self.assertTrue(line.bill_repeat_recurrent)
        self.assertEqual(third.bill_repeat_count, 0)

    def test_repeated_number_blocks_post_until_confirmed(self):
        self._bill([("Obra mes 1", 1, 100)], ref="F-0012", post=True)
        again = self._bill([("Obra mes 2", 1, 120)], ref="F12")
        self.assertTrue(again.bill_duplicate_blocked)
        with self.assertRaises(UserError):
            again.action_post()
        wizard = (
            self.env["bill.check.duplicate.wizard"]
            .with_context(**again.action_bill_not_duplicate()["context"])
            .create({"note": "Reinicia la numeración cada año"})
        )
        wizard.action_confirm()
        self.assertFalse(again.bill_duplicate_blocked)
        self.assertIn("Reinicia la numeración", again.bill_check_reasons)
        again.action_post()
        self.assertEqual(again.state, "posted")

    def test_duplicate_found_through_twin_contact(self):
        twin = self.env["res.partner"].create(
            {"name": "PINTURAS GARCIA SL", "is_company": True, "vat": "B-11111111"}
        )
        first = self._bill([("Obra", 1, 100)], ref="A/7", post=True)
        again = self._bill([("Obra", 1, 100)], ref="A-7", partner=twin)
        self.assertEqual(again.bill_duplicate_of_id, first)

    def test_only_the_later_one_is_blocked(self):
        older = self._bill([("Obra", 1, 100)], ref="F-9")
        newer = self._bill([("Obra", 1, 100)], ref="F-9")
        self.assertFalse(older.bill_duplicate_blocked)
        self.assertTrue(newer.bill_duplicate_blocked)

    def test_same_pdf_marks_the_later_and_clears_on_delete(self):
        older = self._bill([("Obra", 1, 100)], ref="F-9")
        newer = self._bill([("Obra", 1, 100)], ref="G-1")
        # El OCR marcó la primera como copia de la segunda (llegó antes a leer).
        older.write({"is_duplicate_detected": True, "duplicate_move_id": newer.id})
        newer._bill_check_run()
        self.assertFalse(older.bill_duplicate_of_id)
        self.assertEqual(newer.bill_duplicate_of_id, older)
        same = self._bill([("Obra", 1, 100)], ref="F-9")
        self.assertIn("mismo número, subida el", same.bill_check_reasons)
        older.unlink()
        self.assertFalse(newer.bill_duplicate_of_id)
        self.assertFalse(same.bill_duplicate_of_id)
        self.assertFalse(
            same.bill_check_reasons and "repetida" in same.bill_check_reasons
        )

    def test_other_company_bill_is_not_posted(self):
        bill = self._bill([("Obra", 1, 100)], ref="X-1")
        bill.write({"ocr_company_mismatch": True, "ocr_mismatch_details": "Otra SL"})
        with self.assertRaisesRegex(UserError, "otra empresa"):
            bill.action_post()

    def test_new_number_needs_new_confirmation(self):
        self._bill([("Obra", 1, 100)], ref="F-1", post=True)
        again = self._bill([("Obra 2", 1, 50)], ref="F-1")
        again.with_context(bill_check_skip=True).write(
            {"bill_duplicate_ok": True, "bill_duplicate_note": "x"}
        )
        again.ref = "F-01"
        self.assertFalse(again.bill_duplicate_ok)
        self.assertTrue(again.bill_duplicate_blocked)

    def test_first_bill_in_obra(self):
        first = self._bill([("Obra", 1, 100)])
        self.assertIn("Primera factura", first.bill_check_reasons)
        first.action_post()
        second = self._bill([("Otra cosa", 2, 30)])
        self.assertFalse(second.bill_check_reasons)

    def test_iban_and_receptor_signals(self):
        move = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.partner.id}
        )
        move._apply_ai_extracted_data(
            {
                "factura": {"numero": "F-OCR", "fecha_emision": "2026-11-25"},
                "emisor": {"cif": "B11111111", "nombre": "Pinturas García"},
                "receptor": {},
                "lineas": [
                    {
                        "descripcion": "Pintura",
                        "cantidad": 1,
                        "precio_unitario": 100,
                        "porcentaje_iva": 0,
                        "subtotal": 100,
                    }
                ],
                "pago": {},
            },
            force=True,
        )
        self.assertIn("no dice a quién va dirigida", move.bill_check_reasons)
        move.with_context(bill_check_skip=True).write(
            {"ocr_iban_status": "mismatch", "ocr_extracted_iban": "ES0000"}
        )
        move._bill_check_run()
        self.assertIn("cuenta bancaria", move.bill_check_reasons)
        self.assertEqual(move._bill_receptor_note({"nombre": "INCOESPACIO SL"}), False)
        self.assertIn(
            "no parece tu empresa", move._bill_receptor_note({"nombre": "Otro Señor"})
        )

    def test_pdf_total_with_retention_not_in_the_bill(self):
        move = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.partner.id}
        )
        data = {
            # Autónomo: 1.000 de base, 0 % de IVA aquí y 15 % de IRPF en el PDF.
            "factura": {"numero": "F-IRPF", "total": 850.0},
            "emisor": {"cif": "B11111111", "nombre": "Pinturas García"},
            "receptor": {"cif": "B25962432", "nombre": "Incoespacio SL"},
            "lineas": [
                {
                    "descripcion": "Pintura",
                    "cantidad": 1,
                    "precio_unitario": 1000,
                    "porcentaje_iva": 0,
                    "subtotal": 1000,
                }
            ],
            "pago": {},
        }
        move.ocr_raw_extracted_json = json.dumps(data)  # como al leer el PDF
        move._apply_ai_extracted_data(data, force=True)
        self.assertIn("El PDF dice total 850.00", move.bill_check_reasons)
        self.assertIn("Falta la fecha", move.bill_check_reasons)
        # Facturación mete la retención y la fecha: los avisos se van.
        line = move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        move.write(
            {
                "invoice_date": "2026-11-25",
                "invoice_line_ids": [(1, line.id, {"price_unit": 850})],
            }
        )
        self.assertNotIn("El PDF dice", move.bill_check_reasons or "")
        self.assertNotIn("Falta la fecha", move.bill_check_reasons or "")
