import base64
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)

PERIOD = "odoo.addons.incoespacio_construction_purchase_measure_mobile.models.project._period_start"


def second_supplier(env, order, partner, qty=100.0, price=10.0):
    """Otra compra en la misma obra (p. ej. la tienda que pone material)."""
    purchase = env["purchase.order"].create(
        {
            "partner_id": partner.id,
            "project_id": order.project_id.id,
            "order_line": [
                (
                    0,
                    0,
                    {
                        "product_id": env.ref(
                            "incoespacio_construction_purchase_budget.product_obra_work"
                        ).id,
                        "name": "Material de pintura",
                        "product_qty": qty,
                        "price_unit": price,
                        "construction_line_id": order.order_line[:1].id,
                    },
                )
            ],
        }
    )
    purchase.button_confirm()
    return purchase


class TestMeasureWizard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_movil", groups=MEASURER)
        cls.painter = cls.env["res.partner"].create({"name": "Pinturas García"})
        cls.shop = cls.env["res.partner"].create({"name": "Tienda de pinturas"})
        cls.order, cls.purchase = make_obra(cls.env, cls.jefe, cls.painter)
        cls.shop_purchase = second_supplier(cls.env, cls.order, cls.shop)
        cls.project = cls.order.project_id

    def _wizard(self, user=None):
        project = self.project.with_user(user or self.jefe)
        action = project.action_open_measure_wizard()
        return (
            self.env[action["res_model"]]
            .with_user(user or self.jefe)
            .browse(action["res_id"])
        )

    def _line(self, wizard, purchase):
        return wizard.line_ids.filtered(
            lambda l: l.purchase_line_id.order_id == purchase
        )

    def test_wizard_lists_every_supplier_of_the_obra(self):
        wizard = self._wizard()
        self.assertEqual(wizard.line_ids.partner_id, self.painter | self.shop)
        self.assertEqual(self._line(wizard, self.purchase).qty_previous, 0)

    def test_only_touched_lines_are_measured(self):
        wizard = self._wizard()
        self._line(wizard, self.purchase).qty_origin = 300
        wizard.note = "Medido con el encargado"
        wizard.action_save()
        self.assertEqual(self.purchase.order_line.qty_received, 300)
        self.assertEqual(
            self.purchase.order_line.measure_ids.note, "Medido con el encargado"
        )
        self.assertFalse(self.shop_purchase.order_line.measure_ids)
        with self.assertRaises(UserError):
            self._wizard().action_save()  # nada cambiado

    def test_more_than_contracted_is_saved_and_flagged(self):
        wizard = self._wizard()
        line = self._line(wizard, self.purchase)
        line.qty_origin = 900
        self.assertIn("850", line.warning)
        self.assertIn("900", line.warning)
        wizard.action_save()
        self.assertTrue(self.purchase.order_line.measure_ids.over_contract)

    def test_photo_is_attached_to_the_measured_purchase(self):
        wizard = self._wizard()
        self._line(wizard, self.purchase).qty_origin = 100
        wizard.photo = base64.b64encode(b"foto de la obra")
        wizard.photo_name = "zona.jpg"
        wizard.action_save()
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "purchase.order"), ("res_id", "=", self.purchase.id)]
        )
        self.assertIn("zona.jpg", attachments.mapped("name"))

    def test_obra_green_until_started_work_is_not_measured_again(self):
        # Nada empezado: nadie pendiente.
        self.assertEqual(self.project.measure_pending_count, 0)
        wizard = self._wizard()
        self._line(wizard, self.purchase).qty_origin = 100
        wizard.action_save()
        self.project.invalidate_recordset()
        self.assertTrue(self.project.measure_done_period)
        # Pasa el día 25 sin volver a medir: el pintor (empezado) queda
        # pendiente; la tienda, sin empezar, no.
        future = fields.Date.add(fields.Date.today(), days=1)
        with patch(PERIOD, return_value=future):
            self.project.invalidate_recordset()
            self.assertEqual(self.project.measure_pending_count, 1)
            self.assertFalse(self.project.measure_done_period)

    def test_only_own_obras_in_medir_hoy(self):
        other = new_test_user(self.env, login="otro_movil", groups=MEASURER)
        domain = [("user_id", "=", other.id), ("measure_open", "=", True)]
        self.assertNotIn(
            self.project, self.env["project.project"].with_user(other).search(domain)
        )
        mine = [("user_id", "=", self.jefe.id), ("measure_open", "=", True)]
        self.assertIn(
            self.project, self.env["project.project"].with_user(self.jefe).search(mine)
        )

    def test_sends_only_to_measured_suppliers(self):
        self.painter.email = "pintor@example.com"
        self.shop.email = "tienda@example.com"
        wizard = self._wizard()
        self._line(wizard, self.purchase).qty_origin = 300
        result = wizard.action_save()
        Valuation = self.env["construction.purchase.valuation"]
        painter_rv = Valuation.search([("purchase_id", "=", self.purchase.id)])
        self.assertEqual(painter_rv.state, "sent")
        self.assertFalse(
            Valuation.search([("purchase_id", "=", self.shop_purchase.id)])
        )
        self.assertIn("Pinturas García", result["params"]["message"])

    def test_without_email_saves_and_warns(self):
        wizard = self._wizard()
        self._line(wizard, self.purchase).qty_origin = 200
        result = wizard.action_save()
        self.assertEqual(self.purchase.order_line.qty_received, 200)
        self.assertEqual(result["params"]["type"], "warning")
        self.assertIn("falta su correo", result["params"]["message"])
