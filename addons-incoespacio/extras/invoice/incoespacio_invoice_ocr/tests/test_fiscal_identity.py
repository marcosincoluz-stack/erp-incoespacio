from odoo.tests.common import TransactionCase

SUPPLIER = {"cif": "B12345678", "nombre": "Proveedor OCR"}


class TestFiscalIdentity(TransactionCase):
    """Facturas de proveedor dirigidas a quien no es nuestra empresa."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"vat": "B25962432", "name": "Incoespacio, S.L."})
        cls.sister = cls.env["res.company"].create(
            {"name": "Hermana Grupo SL", "vat": "B87654321"}
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "Proveedor OCR", "is_company": True, "vat": "B12345678"}
        )

    def _check(self, receptor):
        move = self.env["account.move"].new(
            {"move_type": "in_invoice", "company_id": self.env.company.id}
        )
        return move._check_fiscal_identity(SUPPLIER, receptor)

    def test_receptor_is_us(self):
        self.assertFalse(self._check({"cif": "ESB25962432", "nombre": "X"})[0])

    def test_receptor_name_without_punctuation(self):
        self.assertFalse(self._check({"nombre": "INCOESPACIO SL"})[0])

    def test_receptor_missing(self):
        self.assertFalse(self._check({})[0])

    def test_receptor_sister_company(self):
        mismatch, details = self._check({"cif": "B87654321"})
        self.assertTrue(mismatch)
        self.assertIn("Hermana Grupo SL", details["title"])
        self.assertIn("selector superior", details["hint"])

    def test_receptor_foreign_cif(self):
        mismatch, details = self._check(
            {"cif": "B99999999", "nombre": "Construcciones Ajenas SA"}
        )
        self.assertTrue(mismatch)
        self.assertEqual(details["title"], "Factura dirigida a otra empresa")
        self.assertIn("Construcciones Ajenas SA", details["msg"])
        self.assertIn("devuélvesela", details["hint"])

    def test_receptor_foreign_name_only_passes(self):
        # Sin CIF no se para: el OCR lee mal los nombres.
        self.assertFalse(self._check({"nombre": "Fulanito Pérez"})[0])

    def test_foreign_receptor_stops_ocr(self):
        move = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.partner.id}
        )
        move._apply_ai_extracted_data(
            {
                "factura": {"numero": "F-AJENA", "total": 100},
                "emisor": SUPPLIER,
                "receptor": {"cif": "B99999999", "nombre": "Ajena SA"},
                "lineas": [
                    {
                        "descripcion": "No es nuestra",
                        "cantidad": 1,
                        "precio_unitario": 100,
                    }
                ],
                "pago": {},
            }
        )
        self.assertEqual(move.ocr_status, "mismatch")
        self.assertIn("Ajena SA", move.ocr_mismatch_details)
        self.assertFalse(
            move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        )
