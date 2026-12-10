from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, new_test_user

PERIOD = "odoo.addons.incoespacio_construction_purchase_measure.models.alert_type._period_start"
MEASURER = (
    "base.group_user,incoespacio_construction_purchase_measure.group_purchase_measurer"
)


def make_obra(env, jefe, partner, qty=850.0, price=15.0, confirm_purchase=True):
    """Obra BC3 confirmada con una partida contratada a «partner»."""
    m2 = env.ref("uom.uom_square_meter")
    product = env["product.product"].create(
        {"name": "Partida m2", "type": "service", "uom_id": m2.id, "uom_po_id": m2.id}
    )
    customer = env["res.partner"].create({"name": "Cliente obra"})
    order = env["sale.order"].create(
        {
            "partner_id": customer.id,
            "bc3": True,
            "planned_percent": 20,
            "order_line": [
                (
                    0,
                    0,
                    {
                        "product_id": product.id,
                        "name": "Pintura paredes",
                        "product_uom_qty": qty,
                        "product_uom": m2.id,
                        "price_unit": price,
                        "tax_id": [(6, 0, [])],
                    },
                )
            ],
        }
    )
    order.order_line.supply_partner_id = partner
    order.action_confirm()
    order.project_id.user_id = jefe
    action = order.action_create_supply_purchases()
    purchase = env["purchase.order"].search(action["domain"])
    if confirm_purchase:
        purchase.button_confirm()
    return order, purchase


class TestPurchaseMeasure(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_mide", groups=MEASURER)
        cls.painter = cls.env["res.partner"].create({"name": "Pinturas García"})
        cls.order, cls.purchase = make_obra(cls.env, cls.jefe, cls.painter)
        cls.line = cls.purchase.order_line

    def test_jefe_measures_from_his_list(self):
        line = self.line.with_user(self.jefe)
        line.measure_qty_origin = 300
        self.assertEqual(self.line.qty_received, 300)
        line.measure_qty_origin = 450
        first, second = self.line.measure_ids.sorted("id")
        self.assertEqual((first.qty_previous, first.qty_period), (0, 300))
        self.assertEqual((second.qty_previous, second.qty_period), (300, 150))
        self.assertEqual(second.user_id, self.jefe)
        self.assertEqual(self.line.qty_received, 450)

    def test_jefe_cannot_touch_the_contract_or_other_obras(self):
        with self.assertRaises(AccessError):
            self.line.with_user(self.jefe).price_unit = 1
        other_jefe = new_test_user(self.env, login="otro_mide", groups=MEASURER)
        _order, other = make_obra(self.env, other_jefe, self.painter)
        found = (
            self.env["purchase.order.line"]
            .with_user(self.jefe)
            .search([("id", "in", (self.line | other.order_line).ids)])
        )
        self.assertEqual(found, self.line)

    def test_jefe_confirms_his_obra_and_creates_its_purchases(self):
        jefe = new_test_user(
            self.env,
            login="jefe_compra",
            groups=MEASURER + ",sales_team.group_sale_salesman_all_leads",
        )
        order, _purchase = make_obra(self.env, jefe, self.painter)
        draft = order.copy()
        draft.order_line.supply_partner_id = self.painter
        draft.with_user(jefe).action_confirm()
        self.assertEqual(draft.project_id.user_id, jefe)
        draft.with_user(jefe).action_create_supply_purchases()
        purchase = draft.sudo()._supply_purchases()
        self.assertEqual(purchase.state, "purchase")  # ya confirmada
        self.assertEqual(purchase.with_user(jefe).read(["name"])[0]["id"], purchase.id)
        with self.assertRaises(AccessError):  # en obra ajena no
            order.with_user(self.jefe).action_create_supply_purchases()

    def test_only_confirmed_purchases_and_no_less_than_invoiced(self):
        _order, draft = make_obra(
            self.env, self.jefe, self.painter, confirm_purchase=False
        )
        with self.assertRaises(UserError):
            draft.order_line.with_user(self.jefe).measure_qty_origin = 10
        self.line.measure_qty_origin = 300
        action = self.purchase.action_create_invoice()
        bill = self.env["account.move"].browse(action["res_id"])
        self.assertEqual(self.line.qty_invoiced, 300)
        # Un borrador todavía no es facturado: se puede medir menos.
        self.assertEqual(self.line._qty_billed(), 0)
        bill.invoice_date = "2026-01-31"
        bill.action_post()
        self.assertEqual(self.line._qty_billed(), 300)
        with self.assertRaises(UserError):
            self.line.measure_qty_origin = 200
        self.env["construction.purchase.measure"].create(
            {
                "purchase_line_id": self.line.id,
                "qty_origin": 200,
                "note": "Se midió de más el mes pasado",
            }
        )
        self.assertEqual(self.line.qty_received, 200)

    def test_alert_for_started_work_not_measured_again(self):
        atype = self.env.ref(
            "incoespacio_construction_purchase_measure.alert_type_purchase_unmeasured"
        )
        atype.since_date = False
        # Sin empezar: no avisa todavía.
        self.assertNotIn(self.purchase, [row[0] for row in atype._collect()])
        self.line.with_user(self.jefe).measure_qty_origin = 100
        self.assertNotIn(self.purchase, [row[0] for row in atype._collect()])
        # Pasa el día 25 sin volver a medir lo empezado: avisa al jefe.
        future = fields.Date.add(fields.Date.today(), days=1)
        with patch(PERIOD, return_value=future):
            rows = {row[0]: row for row in atype._collect()}
            self.assertEqual(rows[self.purchase][1], self.jefe)
