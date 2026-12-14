from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    make_obra,
)

# El módulo, no la clase: importar la clase haría correr aquí todos sus tests.
from odoo.addons.incoespacio_invoice_bill_purchase_match.tests import (
    test_purchase_match as base,
)


class TestPurchasePartner(TransactionCase):
    _measure = base.TestPurchaseMatch._measure
    _ocr = base.TestPurchaseMatch._ocr

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"vat": "B25962432", "name": "Incoespacio, S.L."})
        cls.jefe = new_test_user(cls.env, login="jefe_ficha", groups=base.SITE_MANAGER)
        # La ficha buena (la de la compra) y una repetida, con el CIF sin «ES».
        cls.good = cls.env["res.partner"].create(
            {"name": "Pinturas García SL", "is_company": True}
        )
        cls.painter = cls.env["res.partner"].create(
            {"name": "Pinturas García (vieja)", "is_company": True, "vat": "B11111111"}
        )
        # Hoy el CIF repetido no se deja crear: la ficha repetida viene de antes.
        cls.env.cr.execute(
            "UPDATE res_partner SET vat = 'ESB11111111' WHERE id = %s", [cls.good.id]
        )
        cls.good.invalidate_recordset(["vat"])
        cls.order1, cls.purchase1 = make_obra(cls.env, cls.jefe, cls.good)

    def test_bill_moves_to_the_purchase_supplier(self):
        self._measure(self.purchase1, 300)
        bill = self._ocr(300)  # el OCR la crea con la ficha repetida
        self.assertEqual(bill.bill_purchase_id, self.purchase1)
        self.assertEqual(bill.partner_id, self.good)
        self.assertIn("Proveedor cambiado", "".join(bill.message_ids.mapped("body")))
        self.assertEqual(bill.bill_review_state, "approved")
