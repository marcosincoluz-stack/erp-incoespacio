from odoo.tests.common import TransactionCase


class TestPartnerFlags(TransactionCase):
    def test_flags_follow_ranks(self):
        partner = self.env["res.partner"].create({"name": "Contacto rangos"})
        self.assertFalse(partner.is_customer)
        self.assertFalse(partner.is_supplier)
        partner.supplier_rank = 3
        self.assertTrue(partner.is_supplier)
        self.assertFalse(partner.is_customer)

    def test_inverse_sets_and_clears_ranks(self):
        partner = self.env["res.partner"].create({"name": "Contacto marcas"})
        partner.is_customer = True
        self.assertEqual(partner.customer_rank, 1)
        partner.customer_rank = 5
        partner.is_customer = True
        self.assertEqual(partner.customer_rank, 5)
        partner.is_supplier = True
        self.assertEqual(partner.supplier_rank, 1)
        partner.is_customer = False
        partner.is_supplier = False
        self.assertEqual(partner.customer_rank, 0)
        self.assertEqual(partner.supplier_rank, 0)

    def test_spanish_vat_shows_es_without_dash(self):
        partner = self.env["res.partner"].create(
            {"name": "Pintura Prueba SL", "vat": "B44444444", "is_company": True}
        )
        shown = partner.with_context(show_vat=True, show_address=1).display_name
        self.assertTrue(shown.endswith(" ESB44444444"))
        self.assertNotIn("\u2012", shown)

    def test_foreign_vat_keeps_separator(self):
        partner = self.env["res.partner"].create(
            {"name": "Haus GmbH", "vat": "99FOREIGN", "is_company": True}
        )
        shown = partner.with_context(show_vat=True).display_name
        self.assertIn("\u2012 99FOREIGN", shown)
