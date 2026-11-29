from odoo.tests.common import TransactionCase

TODAY = "2026-11-25"  # miércoles: el cron de avisos no corre en fin de semana


class TestDeviation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param(
            "incoespacio_assistant.enabled", "True"
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Partida", "type": "service", "taxes_id": [(5, 0, 0)]}
        )
        cls.client = cls.env["res.partner"].create({"name": "Promotora Desvíos"})
        cls.vendor = cls.env["res.partner"].create({"name": "Proveedor Desvíos"})
        sales = cls.env.ref("sales_team.group_sale_manager").id
        billing = cls.env.ref("account.group_account_invoice").id
        cls.jefe = cls._user("Jefe Desvíos", [sales, billing])
        cls.encargado = cls._user("Encargado sin facturación", [sales])
        cls.atype = cls.env.ref(
            "incoespacio_assistant_construction_deviation.alert_type_obra_deviation"
        )
        cls.atype.write(
            {
                "deviation_percent": 10,
                "deviation_amount": 100,
                "deviation_min_progress": 20,
            }
        )

    @classmethod
    def _user(cls, name, groups):
        return (
            cls.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": name,
                    "login": name.lower().replace(" ", "."),
                    "groups_id": [(6, 0, [cls.env.ref("base.group_user").id] + groups)],
                }
            )
        )

    def _obra(self, name, costs):
        """Obra de 3 partidas (10 ud a 100 €, objetivo 80 €) certificada al 50 %;
        costs: coste imputado a cada partida."""
        lines = [(0, 0, {"name": "Capítulo", "display_type": "line_section"})]
        for item in ("Tabique", "Techo", "Pintura"):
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
        order.project_id.write({"name": name, "user_id": self.jefe.id})
        action = order.action_create_certification()
        cert = self.env["construction.certification"].browse(action["res_id"])
        for cline in cert.line_ids.filtered(lambda l: not l.display_type):
            cline.qty_origin = 5
        cert.action_confirm()
        cert.action_create_invoice()  # el avance cuenta lo certificado y facturado
        partidas = order.order_line.filtered(lambda l: not l.display_type)
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.vendor.id,
                "invoice_date": TODAY,
                "project_id": order.project_id.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": p.name,
                            "quantity": 1,
                            "price_unit": cost,
                            "tax_ids": [(6, 0, [])],
                            "construction_line_id": p.id,
                        },
                    )
                    for p, cost in zip(partidas, costs)
                    if cost
                ],
            }
        )
        bill.action_post()
        return order

    def _alerts(self, order):
        self.env["assistant.alert"].with_context(assistant_today=TODAY)._cron_run()
        return self.env["assistant.alert"].search(
            [
                ("type_id", "=", self.atype.id),
                ("res_model", "=", "sale.order"),
                ("res_id", "=", order.id),
                ("state", "in", ("new", "open")),
            ]
        )

    def test_drifting_obra_alerts_with_its_worst_lines(self):
        # Objetivo ejecutado 3 × 5 × 80 = 1.200; coste 1.500: −300 (−25 %).
        order = self._obra("Obra Desviada", [900, 400, 200])
        alerts = self._alerts(order)
        self.assertEqual(alerts.user_id, self.jefe)
        message = alerts.message
        self.assertTrue(message.startswith("Obra Desviada · se desvía"), message)
        self.assertIn("-25 %", message)
        self.assertIn("peores: Tabique", message)
        self.assertNotIn("Pintura", message)  # va por debajo del objetivo

    def test_healthy_obra_does_not_alert(self):
        order = self._obra("Obra Sana", [380, 380, 380])  # 1.140 de 1.200
        self.assertFalse(self._alerts(order))

    def test_forecast_loss_alerts_even_if_drift_is_small(self):
        self.atype.deviation_percent = 500  # el desvío (−217 %) no basta…
        # …pero 3.000 € de coste en 3.000 € de venta: va a perder al acabar.
        order = self._obra("Obra Ruina", [3000, 0, 0])
        message = self._alerts(order).message
        self.assertIn("va a perder", message)
        self.atype.deviation_forecast_loss = False
        self.assertFalse(self._alerts(order))

    def test_without_billing_no_figures(self):
        role = self.env["res.users.role"].create({"name": "Encargados desvíos"})
        self.env["res.users.role.line"].create(
            {"role_id": role.id, "user_id": self.encargado.id}
        )
        self.atype.role_ids = role
        order = self._obra("Obra Callada", [900, 400, 200])
        alerts = self._alerts(order)
        plain = alerts.filtered(lambda a: a.user_id == self.encargado).message
        self.assertIn("se está desviando en Tabique", plain)
        self.assertNotIn("€", plain)
        self.assertNotIn("%", plain)
        full = alerts.filtered(lambda a: a.user_id == self.jefe).message
        self.assertIn("€", full)

    def test_fixed_obra_is_struck(self):
        order = self._obra("Obra Arreglada", [900, 400, 200])
        alert = self._alerts(order)
        self.assertTrue(alert)
        # La factura del tabique iba a otra partida: se corrige la imputación.
        line = self.env["account.move.line"].search(
            [("construction_line_id.order_id", "=", order.id), ("price_unit", "=", 900)]
        )
        bill = line.move_id
        bill.button_draft()
        line.price_unit = 400
        bill.action_post()
        self.assertFalse(self._alerts(order))
        self.assertEqual(alert.state, "resolved")

    def test_struck_as_soon_as_the_bill_is_fixed(self):
        # Sin esperar a la revisión diaria: al guardar la factura, antes del commit.
        order = self._obra("Obra Al Momento", [900, 400, 200])
        alert = self._alerts(order)
        line = self.env["account.move.line"].search(
            [("construction_line_id.order_id", "=", order.id), ("price_unit", "=", 900)]
        )
        bill = line.move_id
        bill.button_draft()
        line.price_unit = 400
        bill.action_post()
        self.env.flush_all()
        self.env.cr.precommit.run()  # lo que hace el commit
        self.assertEqual(alert.state, "resolved")
        # Si empeora otra vez, la revisión diaria lo vuelve a sacar.
        bill.button_draft()
        line.price_unit = 1500
        bill.action_post()
        self.assertEqual(self._alerts(order), alert)
        self.assertIn(alert.state, ("new", "open"))  # ya avisado en el chat: abierto
