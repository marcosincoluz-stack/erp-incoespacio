from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    make_obra,
)

# El módulo, no la clase: importar la clase haría correr aquí todos sus tests.
from odoo.addons.incoespacio_invoice_bill_purchase_match.tests import (
    test_purchase_match as base,
)


class TestValuationPartial(TransactionCase):
    _measure = base.TestPurchaseMatch._measure
    _ocr = base.TestPurchaseMatch._ocr
    _valuation = base.TestPurchaseMatch._valuation

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"vat": "B25962432", "name": "Incoespacio, S.L."})
        cls.jefe = new_test_user(cls.env, login="jefe_parte", groups=base.SITE_MANAGER)
        cls.painter = cls.env["res.partner"].create(
            {"name": "Pinturas García", "is_company": True, "vat": "B11111111"}
        )
        cls.order1, cls.purchase1 = make_obra(cls.env, cls.jefe, cls.painter)

    def test_valuation_paid_in_two_bills(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1, send=True)
        first = self._ocr(150, numero="F-1", refs=[valuation.name])
        self.assertIn("relación valorada", first.bill_check_reasons)
        first._bill_review_set("approved", "A cuenta", user=self.jefe)
        first.action_post()
        self.assertEqual(valuation.state, "sent")  # falta la otra mitad
        second = self._ocr(150, numero="F-2", refs=[valuation.name])
        self.assertFalse(second.bill_check_reasons)
        self.assertEqual(second.bill_review_state, "approved")
        second.action_post()
        self.assertEqual(valuation.state, "invoiced")

    def test_copy_of_the_whole_valuation_is_still_blocked(self):
        self._measure(self.purchase1, 300)
        valuation = self._valuation(self.purchase1, send=True)
        self._ocr(300, numero="F-1", refs=[valuation.name]).action_post()
        self.assertEqual(valuation.state, "invoiced")
        copy = self._ocr(300, numero="F-1 bis", refs=[valuation.name])
        self.assertIn("ya la cobra", copy.bill_check_reasons)
        self.assertEqual(copy.bill_review_state, "pending")
