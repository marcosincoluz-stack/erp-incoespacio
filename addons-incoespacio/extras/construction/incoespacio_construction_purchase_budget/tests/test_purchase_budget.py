from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestPurchaseBudget(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "Cliente obra"})
        cls.painter = cls.env["res.partner"].create({"name": "Pinturas García"})
        cls.shop = cls.env["res.partner"].create({"name": "Tienda de pinturas"})
        m2 = cls.env.ref("uom.uom_square_meter")
        cls.product = cls.env["product.product"].create(
            {
                "name": "Partida m2",
                "type": "service",
                "uom_id": m2.id,
                "uom_po_id": m2.id,
            }
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "bc3": True,
                "planned_percent": 20,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "name": "Pintura paredes",
                            "product_uom_qty": 850,
                            "product_uom": m2.id,
                            "price_unit": 15,
                            "tax_id": [(6, 0, [])],
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "name": "Pintura techos",
                            "product_uom_qty": 420,
                            "product_uom": m2.id,
                            "price_unit": 10,
                            "tax_id": [(6, 0, [])],
                        },
                    ),
                ],
            }
        )
        cls.walls, cls.ceilings = cls.order.order_line

    def _chapters(self):
        """Capítulo y subcapítulo sobre las partidas, como el importador BC3."""
        Line = self.env["sale.order.line"]
        for seq, (name, level) in enumerate(
            [("[C01] Acabados", 0), ("[C01.1] Pintura", 1)]
        ):
            Line.create(
                {
                    "order_id": self.order.id,
                    "display_type": "line_section",
                    "name": name,
                    "bc3_level": level,
                    "sequence": seq,
                }
            )
        self.walls.sequence, self.ceilings.sequence = 5, 6

    def test_supplier_on_the_line_takes_target_cost(self):
        self.walls.supply_partner_id = self.painter
        supply = self.walls.supply_ids
        self.assertEqual(supply.partner_id, self.painter)
        self.assertEqual(supply.product_qty, 850)
        self.assertAlmostEqual(supply.price_agreed, 12.0)  # 15 × 80 %
        self.assertFalse(self.walls.supply_missing)
        self.assertFalse(self.walls.supply_over_target)
        self.walls.supply_price = 12.5
        self.assertAlmostEqual(supply.price_agreed, 12.5)
        self.assertTrue(self.walls.supply_over_target)
        self.walls.supply_partner_id = False
        self.assertFalse(self.walls.supply_ids)

    def test_several_suppliers_on_one_partida(self):
        self.walls.supply_partner_id = self.painter
        self.walls.supply_ids.write({"product_qty": 500, "price_agreed": 5.9})
        second = (
            self.env["construction.supply"]
            .with_context(default_sale_line_id=self.walls.id)
            .create({"partner_id": self.shop.id, "price_agreed": 6.1})
        )
        self.assertEqual(second.product_qty, 350)  # lo que queda de la partida
        self.assertEqual(self.walls.supply_count, 2)
        self.assertFalse(self.walls.supply_partner_id)
        with self.assertRaises(UserError):
            self.walls.supply_partner_id = self.shop

    def test_create_purchases_once_per_supplier(self):
        with self.assertRaises(UserError):
            self.order.action_create_supply_purchases()  # obra sin confirmar
        self.walls.supply_partner_id = self.painter
        self.ceilings.supply_partner_id = self.painter
        self.order.action_confirm()
        self.assertTrue(self.order.project_id)
        action = self.order.action_create_supply_purchases()
        purchase = self.env["purchase.order"].search(action["domain"])
        self.assertEqual(len(purchase), 1)
        self.assertEqual(purchase.partner_id, self.painter)
        self.assertEqual(purchase.project_id, self.order.project_id)
        self.assertEqual(purchase.state, "draft")
        line = purchase.order_line.filtered(
            lambda l: l.construction_line_id == self.walls
        )
        self.assertEqual(line.product_qty, 850)
        self.assertAlmostEqual(line.price_unit, 12.0)
        self.assertEqual(line.product_uom, self.walls.product_uom)
        self.assertEqual(self.walls.supply_ids.purchase_id, purchase)
        # Ya es el contrato: se cambia en la compra.
        with self.assertRaises(UserError):
            self.walls.supply_ids.price_agreed = 99
        with self.assertRaises(UserError):
            self.order.action_create_supply_purchases()  # nada nuevo
        # Un proveedor contratado después: va a su propia compra.
        self.env["construction.supply"].with_context(
            default_sale_line_id=self.ceilings.id
        ).create({"partner_id": self.shop.id, "product_qty": 60, "price_agreed": 8})
        action = self.order.action_create_supply_purchases()
        shop_po = self.env["purchase.order"].search(action["domain"])
        self.assertEqual(shop_po.partner_id, self.shop)
        self.assertEqual(len(purchase.order_line), 2)
        # Desde la obra se llega a sus compras, con sus partidas a la vista.
        self.assertEqual(self.order.supply_purchase_count, 2)
        found = self.order.action_open_supply_purchases()["domain"][0][2]
        self.assertEqual(set(found), set((purchase | shop_po).ids))
        self.assertEqual(purchase.supply_partidas, "Pintura paredes; Pintura techos")

    def test_alert_lists_obras_with_partidas_without_supplier(self):
        atype = self.env.ref(
            "incoespacio_construction_purchase_budget.alert_type_partidas_sin_contratar"
        )
        atype.since_date = False
        self.order.action_confirm()
        rows = {row[0]: row for row in atype._collect()}
        self.assertIn("2 partidas sin proveedor", rows[self.order][2])
        self.walls.supply_partner_id = self.painter
        self.ceilings.supply_partner_id = self.painter
        self.assertNotIn(self.order, [row[0] for row in atype._collect()])

    def test_purchase_follows_the_budget_tree(self):
        self._chapters()
        self.ceilings.supply_partner_id = self.painter
        self.order.action_confirm()
        action = self.order.action_create_supply_purchases()
        purchase = self.env["purchase.order"].search(action["domain"])
        # Una partida añadida después se pone en su sitio, sin repetir capítulos.
        self.walls.supply_partner_id = self.painter
        self.order.action_create_supply_purchases()
        lines = purchase.order_line.sorted(lambda l: (l.sequence, l.id))
        self.assertEqual(
            [(l.display_type, l.name) for l in lines],
            [
                ("line_section", "[C01] Acabados"),
                ("line_section", "[C01.1] Pintura"),
                (False, "Pintura paredes"),
                (False, "Pintura techos"),
            ],
        )
        self.assertEqual(lines[2].supply_chapter, "[C01] Acabados › [C01.1] Pintura")
        self.assertEqual(purchase.supply_partidas, "Pintura paredes; Pintura techos")

    def test_cancelled_purchase_frees_its_partidas(self):
        self.walls.supply_partner_id = self.painter
        self.order.action_confirm()
        action = self.order.action_create_supply_purchases()
        purchase = self.env["purchase.order"].search(action["domain"])
        purchase.button_cancel()
        self.assertFalse(self.walls.supply_ids.purchase_line_id)
        self.walls.supply_partner_id = self.shop  # proveedor equivocado
        action = self.order.action_create_supply_purchases()
        new = self.env["purchase.order"].search(action["domain"])
        self.assertEqual(new.partner_id, self.shop)
