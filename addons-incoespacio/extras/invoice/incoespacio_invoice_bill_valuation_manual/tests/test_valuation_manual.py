from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, new_test_user

# El módulo, no la clase: importar la clase haría correr aquí todos sus tests.
from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    make_obra,
)
from odoo.addons.incoespacio_invoice_bill_purchase_match.tests import (
    test_purchase_match as base,
)


class TestValuationManual(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"vat": "B25962432", "name": "Incoespacio, S.L."})
        cls.jefe = new_test_user(cls.env, login="jefe_rv", groups=base.SITE_MANAGER)
        cls.painter = cls.env["res.partner"].create(
            {"name": "Pinturas García", "is_company": True, "vat": "B11111111"}
        )
        cls.order1, cls.purchase1 = make_obra(cls.env, cls.jefe, cls.painter)
        cls.order2, cls.purchase2 = make_obra(cls.env, cls.jefe, cls.painter)

    _measure = base.TestPurchaseMatch._measure
    _ocr = base.TestPurchaseMatch._ocr
    _valuation = base.TestPurchaseMatch._valuation

    def test_facturacion_corrects_the_valuation_cited(self):
        self._measure(self.purchase1, 300)
        november = self._valuation(self.purchase1, send=True)
        self._ocr(300, numero="F-NOV").action_post()
        self._measure(self.purchase1, 450)
        december = self._valuation(self.purchase1, send=True)
        # El proveedor copia la referencia del mes anterior.
        bill = self._ocr(150, numero="F-DIC", refs=[november.name])
        self.assertEqual(bill.bill_valuation_id, november)
        self.assertEqual(bill.bill_review_state, "pending")
        bill.bill_valuation_id = december
        self.assertFalse(bill.bill_check_reasons)
        self.assertEqual(bill.bill_review_state, "approved")
        bill.action_post()
        self.assertEqual(december.state, "invoiced")

    def test_valuation_of_another_purchase_is_refused(self):
        self._measure(self.purchase1, 300)
        self._valuation(self.purchase1, send=True)
        bill = self._ocr(300, numero="F-1")
        self._measure(self.purchase2, 100)
        other = self._valuation(self.purchase2, send=True)
        with self.assertRaises(ValidationError):
            bill.bill_valuation_id = other

    def test_cleared_valuation_stays_cleared(self):
        self._measure(self.purchase1, 300)
        self._valuation(self.purchase1, send=True)
        bill = self._ocr(300, numero="F-1")
        self.assertTrue(bill.bill_valuation_id)
        bill.bill_valuation_id = False
        self.assertFalse(bill.bill_valuation_id)
        self.assertEqual(bill.bill_purchase_id, self.purchase1)
