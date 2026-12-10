from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)
from odoo.addons.incoespacio_construction_purchase_measure_mobile.tests.test_measure_wizard import (
    second_supplier,
)


class TestMeasureApp(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_app", groups=MEASURER)
        cls.painter = cls.env["res.partner"].create(
            {"name": "Pinturas García", "email": "pintor@example.com"}
        )
        cls.shop = cls.env["res.partner"].create({"name": "Tienda de pinturas"})
        cls.order, cls.purchase = make_obra(cls.env, cls.jefe, cls.painter)
        cls.shop_purchase = second_supplier(cls.env, cls.order, cls.shop)
        cls.project = cls.order.project_id
        cls.Project = cls.env["project.project"].with_user(cls.jefe)

    def _save(self, qty, note=False, user=None):
        Project = self.Project.with_user(user) if user else self.Project
        values = {str(self.purchase.order_line.id): qty}
        return Project.measure_app_save(self.project.id, values, note)

    def test_projects_show_new_obras_and_pending_first(self):
        _order, other = make_obra(self.env, self.jefe, self.painter)
        other.order_line.with_user(self.jefe).measure_qty_origin = 10
        rows = self.Project.measure_app_projects()
        self.assertEqual([r["state"] for r in rows], ["new", "done"])
        self.assertEqual(rows[0]["id"], self.project.id)  # sin empezar: se ve
        stranger = new_test_user(self.env, login="otro_app", groups=MEASURER)
        self.assertFalse(self.Project.with_user(stranger).measure_app_projects())

    def test_lines_grouped_by_supplier(self):
        data = self.Project.measure_app_lines(self.project.id)
        self.assertEqual(
            [g["name"] for g in data["groups"]],
            ["Pinturas García", "Tienda de pinturas"],
        )
        line = data["groups"][0]["lines"][0]
        self.assertEqual((line["contracted"], line["previous"]), (850, 0))
        self.assertFalse(data["groups"][0]["done"])

    def test_finished_this_month_stays_to_fix_it(self):
        self._save(850)  # todo lo contratado: «Terminada»
        group = self.Project.measure_app_lines(self.project.id)["groups"][0]
        line = group["lines"][0]
        self.assertTrue(line["finished"])
        self.assertEqual(group["done_count"], 1)
        self._save(800, note="Se marcó terminada sin estarlo")
        self.assertEqual(self.purchase.order_line.qty_received, 800)

    def test_save_measures_only_what_changed_and_sends(self):
        result = self._save(300)
        self.assertEqual(self.purchase.order_line.qty_received, 300)
        self.assertFalse(self.shop_purchase.order_line.measure_ids)
        self.assertEqual(result["kind"], "success")
        self.assertIn("Pinturas García", result["message"])
        data = self.Project.measure_app_lines(self.project.id)
        self.assertTrue(data["groups"][0]["done"])

    def test_rules_still_apply(self):
        self._save(300)
        action = self.purchase.action_create_invoice()
        bill = self.env["account.move"].browse(action["res_id"])
        self._save(250)  # un borrador aún no es facturado
        bill.write({"invoice_date": "2026-01-31"})
        bill.action_post()
        with self.assertRaises(UserError):
            self._save(200)  # menos de lo facturado, sin nota
        self._save(200, note="Se midió de más")
        self.assertEqual(self.purchase.order_line.qty_received, 200)
        stranger = new_test_user(self.env, login="ajeno_app", groups=MEASURER)
        with self.assertRaises(AccessError):
            self._save(100, user=stranger)
        with self.assertRaises(AccessError):
            self.Project.with_user(stranger).measure_app_lines(self.project.id)

    def test_measure_screen_is_not_a_fixed_home(self):
        # En el PC el jefe entra como cualquiera: lo de abrir «Medir hoy» en
        # el móvil lo decide el navegador (mobile_home.js).
        self.assertFalse(self.jefe.action_id)

    def test_supplier_asks_on_site_for_another_email(self):
        _order, other = make_obra(self.env, self.jefe, self.painter)
        set_email = self.Project.measure_app_set_email
        email = set_email(self.project.id, self.painter.id, "encargado@example.com")
        self.assertEqual(self.purchase.valuation_email, email)
        self.assertFalse(other.valuation_email)  # solo esta obra
        self.assertEqual(self.painter.email, "pintor@example.com")  # ficha intacta
        group = self.Project.measure_app_lines(self.project.id)["groups"][0]
        self.assertEqual(
            (group["email"], group["site_email"]), ("pintor@example.com", email)
        )
        stranger = new_test_user(self.env, login="correo_app", groups=MEASURER)
        with self.assertRaises(AccessError):
            self.Project.with_user(stranger).measure_app_set_email(
                self.project.id, self.painter.id, "x@example.com"
            )
        self.assertFalse(set_email(self.project.id, self.painter.id, ""))
