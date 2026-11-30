from odoo.tests.common import TransactionCase


class TestSupplier(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env["product.product"].create(
            {"name": "Partida", "type": "service", "taxes_id": [(5, 0, 0)]}
        )
        cls.client = cls.env["res.partner"].create({"name": "Promotora Proveedores"})
        cls.good = cls.env["res.partner"].create({"name": "Proveedor Bueno"})
        cls.bad = cls.env["res.partner"].create({"name": "Proveedor Caro"})
        cls.boss = cls.env.ref("base.user_admin")

    def _obra(self):
        """Tabique y Techo, 10 ud a 100 € (objetivo 80 €), certificadas al 50 %:
        objetivo ejecutado 400 € cada una."""
        lines = [(0, 0, {"name": "ALBANILERIA", "display_type": "line_section"})]
        for item in ("Tabique de ladrillo", "Techo de ladrillo"):
            lines.append(
                (
                    0,
                    0,
                    {
                        "name": item,
                        "product_id": self.product.id,
                        "product_uom_qty": 10,
                        "price_unit": 100,
                    },
                )
            )
        order = self.env["sale.order"].create(
            {
                "partner_id": self.client.id,
                "bc3": True,
                "planned_percent": 20.0,
                "order_line": lines,
            }
        )
        order.action_confirm()
        order.project_id.name = "Obra Proveedores"
        action = order.action_create_certification()
        cert = self.env["construction.certification"].browse(action["res_id"])
        for cline in cert.line_ids.filtered(lambda l: not l.display_type):
            cline.qty_origin = 5
        cert.action_confirm()
        cert.action_create_invoice()
        return order, order.order_line.filtered(lambda l: not l.display_type)

    def _bill(self, order, vendor, partida, amount, refund=False):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_refund" if refund else "in_invoice",
                "partner_id": vendor.id,
                "invoice_date": "2026-11-20",
                "project_id": order.project_id.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": partida.name,
                            "quantity": 1,
                            "price_unit": amount,
                            "tax_ids": [(6, 0, [])],
                            "construction_line_id": partida.id,
                        },
                    )
                ],
            }
        )
        bill.action_post()
        return bill.invoice_line_ids

    def _ask(self, user, **args):
        question = self.env["assistant.ai.question"].create(
            {"user_id": user.id, "text": "x"}
        )
        return question._run_tool(
            question._tools(), "consultar", dict(args, que="gastos")
        )

    def test_objective_is_shared_by_what_each_one_billed(self):
        order, (tabique, techo) = self._obra()
        # Tabique: 300 el bueno y 300 el caro → 200 de objetivo para cada uno.
        good_line = self._bill(order, self.good, tabique, 300)
        bad_line = self._bill(order, self.bad, tabique, 300)
        # Techo: solo el caro, 600 frente a 400 de objetivo.
        self._bill(order, self.bad, techo, 600)
        self.assertAlmostEqual(good_line.assistant_objective, 200)
        self.assertAlmostEqual(bad_line.assistant_objective, 200)
        reply = self._ask(
            self.boss,
            filtros=[
                {"campo": "obra", "operador": "contiene", "valor": "Obra Proveedores"}
            ],
            agrupar="proveedor",
            sumar=["importe"],
        )["result"]
        rows = {g["proveedor"]: g for g in reply["grupos"]}
        # Bueno: 300 de 200 → +50 %. Caro: 900 de 600 → +50 % también:
        # en el tabique comparten la desviación; el techo lo pone igual.
        self.assertAlmostEqual(rows["Proveedor Bueno"]["objetivo"], 200)
        self.assertAlmostEqual(rows["Proveedor Caro"]["objetivo"], 600)
        self.assertEqual(rows["Proveedor Bueno"]["vs_objetivo_pct"], 50.0)
        # Cuántas obras y partidas hay detrás de cada uno (sprint 4).
        self.assertEqual(
            (rows["Proveedor Caro"]["obras"], rows["Proveedor Caro"]["partidas"]),
            (1, 2),
        )
        self.assertEqual(rows["Proveedor Bueno"]["partidas"], 1)

    def test_measured_lines(self):
        order, (tabique, _techo) = self._obra()
        lump = self._bill(order, self.good, tabique, 300)  # 1 × 300 con objetivo 80/ud
        self.assertFalse(lump.assistant_measured)
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.good.id,
                "invoice_date": "2026-11-20",
                "project_id": order.project_id.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": "Tabique",
                            "quantity": 5,
                            "price_unit": 85,
                            "tax_ids": [(6, 0, [])],
                            "construction_line_id": tabique.id,
                        },
                    )
                ],
            }
        )
        bill.action_post()
        self.assertTrue(bill.invoice_line_ids.assistant_measured)
        reply = self._ask(
            self.boss,
            filtros=[
                {"campo": "con_medicion", "operador": "=", "valor": "si"},
                {"campo": "proveedor", "operador": "contiene", "valor": "Bueno"},
            ],
            agrupar="proveedor",
            sumar=["importe"],
        )["result"]
        self.assertEqual(reply["grupos"][0]["precio_medio"], 85.0)

    def test_refunds_subtract(self):
        order, (tabique, _techo) = self._obra()
        self._bill(order, self.good, tabique, 500)
        self._bill(order, self.good, tabique, 200, refund=True)
        reply = self._ask(
            self.boss,
            filtros=[{"campo": "proveedor", "operador": "contiene", "valor": "Bueno"}],
            agrupar="proveedor",
            sumar=["importe"],
        )["result"]
        row = reply["grupos"][0]
        # 500 − 200 = 300 frente a 400 de objetivo: −25 %, nos sale bien.
        self.assertAlmostEqual(row["importe"], 300)
        self.assertAlmostEqual(row["objetivo"], 400)
        self.assertEqual(row["vs_objetivo_pct"], -25.0)

    def test_only_with_billing(self):
        order, (tabique, _techo) = self._obra()
        self._bill(order, self.good, tabique, 300)
        plain = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Sin facturación proveedores",
                    "login": "sin.facturacion.proveedores",
                    "groups_id": [
                        (
                            6,
                            0,
                            [
                                self.env.ref("base.group_user").id,
                                self.env.ref("sales_team.group_sale_manager").id,
                            ],
                        )
                    ],
                }
            )
        )
        reply = self._ask(
            plain,
            filtros=[{"campo": "proveedor", "operador": "contiene", "valor": "Bueno"}],
            agrupar="proveedor",
            sumar=["objetivo"],
        )
        self.assertIn("error", reply)

    def test_zone_is_the_city_of_the_delivery_address(self):
        order, (tabique, _techo) = self._obra()
        # Sin dirección propia: la del cliente, y se dice.
        self.client.city = "Valencia"
        self.assertEqual(
            (order.assistant_city, order.assistant_city_source), ("Valencia", "cliente")
        )
        castellon = self.env["res.country.state"].search(
            [("country_id.code", "=", "ES"), ("code", "=", "CS")], limit=1
        )
        site = self.env["res.partner"].create(
            {
                "name": "Obra Burriana",
                "type": "delivery",
                "parent_id": self.client.id,
                "city": "Burriana",
                "state_id": castellon.id,
            }
        )
        order.partner_shipping_id = site
        self.assertEqual(
            (order.assistant_city, order.assistant_city_source), ("Burriana", "obra")
        )
        self.assertEqual(order.assistant_province, castellon.name)
        # Los proveedores por ciudad: el gasto lleva la ciudad de su obra.
        self._bill(order, self.good, tabique, 300)
        reply = self._ask(
            self.boss,
            filtros=[{"campo": "ciudad", "operador": "=", "valor": "burriana"}],
            agrupar="proveedor",
            sumar=["importe"],
        )["result"]
        self.assertEqual([g["proveedor"] for g in reply["grupos"]], ["Proveedor Bueno"])

    def test_lines_without_progress_are_neutral(self):
        # Facturar antes de certificar no hace malo al proveedor.
        order, (tabique, techo) = self._obra()
        techo_line = self._bill(order, self.good, techo, 300)
        no_progress = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "name": "Pintura",
                "product_id": self.product.id,
                "product_uom_qty": 10,
                "price_unit": 50,
            }
        )
        ahead = self._bill(order, self.good, no_progress, 900)
        self.assertAlmostEqual(ahead.assistant_objective, 900)
        self.assertAlmostEqual(techo_line.assistant_objective, 400)
        reply = self._ask(
            self.boss,
            filtros=[
                {"campo": "proveedor", "operador": "!=", "valor": "vacio"},
                {"campo": "obra", "operador": "contiene", "valor": "Obra Proveedores"},
            ],
            agrupar="proveedor",
            sumar=["importe"],
        )["result"]
        row = reply["grupos"][0]
        # 300 + 900 frente a 400 + 900: −7,69 %, no +200 %.
        self.assertEqual(row["vs_objetivo_pct"], -7.69)

    def test_prices_are_not_summed_and_progress_is_a_ratio(self):
        order, _partidas = self._obra()
        question = self.env["assistant.ai.question"].create(
            {"user_id": self.boss.id, "text": "x"}
        )
        obra = [{"campo": "obra", "operador": "contiene", "valor": "Obra Proveedores"}]
        reply = question._run_tool(
            question._tools(),
            "consultar",
            {
                "que": "partidas",
                "filtros": obra,
                "agrupar": "obra",
                "sumar": ["precio"],
            },
        )
        self.assertIn("no se suma", reply["error"])
        group = question._run_tool(
            question._tools(),
            "consultar",
            {
                "que": "partidas",
                "filtros": obra,
                "agrupar": "obra",
                "sumar": ["avance"],
            },
        )["result"]["grupos"][0]
        # 500 + 500 certificado de 2.000 de venta: 50 %, no 50 + 50.
        self.assertEqual(group["avance"], 50.0)
