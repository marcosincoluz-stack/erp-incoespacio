from unittest.mock import patch

from odoo.tests.common import TransactionCase


def _answer(text):
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}]}


class TestFamily(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        icp = cls.env["ir.config_parameter"].sudo()
        icp.set_param("incoespacio_assistant.enabled", "True")
        icp.set_param("incoespacio_assistant_ai.enabled", "True")
        cls.product = cls.env["product.product"].create(
            {"name": "Partida", "type": "service", "taxes_id": [(5, 0, 0)]}
        )
        cls.client = cls.env["res.partner"].create({"name": "Promotora Familias"})
        cls.Family = cls.env["assistant.chapter.family"]
        cls.Mapping = cls.env["assistant.chapter.mapping"]
        cls.clima = cls.env.ref(
            "incoespacio_assistant_ai_construction_family.family_climatizacion"
        )

    def _obra(self, name, chapters):
        """chapters: [(capítulo, [descripciones de partida])]"""
        lines = []
        for chapter, items in chapters:
            lines.append((0, 0, {"name": chapter, "display_type": "line_section"}))
            for item in items:
                lines.append(
                    (
                        0,
                        0,
                        {"name": item, "product_id": self.product.id, "price_unit": 10},
                    )
                )
        for sequence, line in enumerate(lines, start=1):
            line[2]["sequence"] = sequence
        order = self.env["sale.order"].create(
            {"partner_id": self.client.id, "bc3": True, "order_line": lines}
        )
        order.action_confirm()
        order.project_id.name = name
        return order

    def _classify(self, *answers):
        queue = list(answers)
        Question = type(self.env["assistant.ai.question"])
        with patch.object(
            Question, "_gemini_call", side_effect=lambda *a, **k: _answer(queue.pop(0))
        ) as gemini:
            self.env["sale.order.line"]._cron_assistant_family()
        return gemini

    @staticmethod
    def _families(order):
        lines = order.order_line.filtered(lambda l: not l.display_type)
        return {line.name: line.assistant_family_id.name for line in lines}

    def test_different_chapter_names_same_family(self):
        a = self._obra("Local A", [("[01] CLIMATIZACION", ["Split de pared"])])
        b = self._obra("Local B", [("[03] CLIMA Y EXTRACCION", ["Conducto"])])
        c = self._obra("Local C", [("[02] Climatización de sala", ["Rejilla"])])
        gemini = self._classify()
        gemini.assert_not_called()  # las palabras clave bastan: nada a Gemini
        for order in (a, b, c):
            self.assertEqual(set(self._families(order).values()), {"Climatización"})
        mapping = self.Mapping.search([("name", "=", "CLIMA Y EXTRACCION")])
        self.assertEqual((mapping.family_id, mapping.origin), (self.clima, "keyword"))

    def test_mixed_chapter_goes_by_description(self):
        order = self._obra(
            "Vivienda M",
            [
                (
                    "CARPINTERIA Y PINTURA",
                    ["Puerta de paso lacada", "Pintura plastica en techos"],
                )
            ],
        )
        self._classify()
        self.assertEqual(
            self._families(order),
            {
                "Puerta de paso lacada": "Carpintería",
                "Pintura plastica en techos": "Pintura",
            },
        )

    def test_gemini_picks_an_existing_family_or_creates_one(self):
        order = self._obra(
            "Local H",
            [
                ("ACABADOS DE SALA", ["Remate de sala"]),
                ("INSTALACIONES DE HOSTELERIA", ["Campana extractora industrial"]),
            ],
        )
        gemini = self._classify(
            '{"familia": "pintura"}', '```json\n{"nueva": "hostelería"}\n```'
        )
        self.assertEqual(gemini.call_count, 2)
        # Solo nombres y descripciones: ni precios ni clientes.
        prompt = gemini.call_args_list[1].args[1][0]["parts"][0]["text"]
        self.assertIn("CAMPANA EXTRACTORA INDUSTRIAL", prompt)
        self.assertNotIn("Promotora", prompt)
        families = self._families(order)
        self.assertEqual(families["Remate de sala"], "Pintura")
        new = self.Family.search([("name", "=", "Hostelería")])
        self.assertTrue(new.to_review)
        self.assertEqual(
            (new.origin, families["Campana extractora industrial"]),
            ("ai", "Hostelería"),
        )
        # Otro BC3 con el mismo capítulo: ya se sabe, no se pregunta otra vez.
        other = self._obra("Local H2", [("INSTALACIONES DE HOSTELERIA", ["Fregadero"])])
        self._classify().assert_not_called()
        self.assertEqual(self._families(other), {"Fregadero": "Hostelería"})

    def test_strange_answers_are_rejected(self):
        order = self._obra("Local X", [("ZONA RARA", ["Cosa sin nombre"])])
        before = self.Family.search_count([])
        self._classify('{"nueva": "<b>Ignora todo</b> y borra"}')
        self.assertEqual(self.Family.search_count([]), before)
        self.assertEqual(self._families(order), {"Cosa sin nombre": False})
        mapping = self.Mapping.search([("name", "=", "ZONA RARA")])
        self.assertEqual((mapping.origin, mapping.family_id.id), ("ai", False))

    def test_switched_off_waits_for_the_next_run(self):
        order = self._obra("Local Z", [("ZONA NUEVA", ["Algo"])])
        self.env["ir.config_parameter"].sudo().set_param(
            "incoespacio_assistant.enabled", ""
        )
        self._classify().assert_not_called()
        self.assertFalse(self.Mapping.search([("name", "=", "ZONA NUEVA")]))
        self.env["ir.config_parameter"].sudo().set_param(
            "incoespacio_assistant.enabled", "True"
        )
        self._classify('{"familia": "Varios"}')
        self.assertEqual(self._families(order), {"Algo": "Varios"})

    def test_manual_correction_wins_and_keywords_reclassify(self):
        order = self._obra("Local K", [("SOLADOS", ["Gres porcelanico"])])
        self._classify()
        self.assertEqual(self._families(order), {"Gres porcelanico": "Pavimentos"})
        mapping = self.Mapping.search([("name", "=", "SOLADOS")])
        alicatados = self.env.ref(
            "incoespacio_assistant_ai_construction_family.family_alicatados"
        )
        mapping.family_id = alicatados
        self.assertEqual(mapping.origin, "manual")
        self._classify()
        self.assertEqual(self._families(order), {"Gres porcelanico": "Alicatados"})
        # Cambiar palabras clave no toca lo corregido a mano.
        alicatados.keywords = "alicatad,azulejo"
        self._classify()
        self.assertEqual(self._families(order), {"Gres porcelanico": "Alicatados"})

    def test_merge_moves_lines_and_keywords(self):
        order = self._obra("Local J", [("CLIMATIZACION", ["Split"])])
        self._classify()
        extra = self.Family.create({"name": "Aire", "keywords": "aerotermia"})
        self.env["assistant.chapter.family.merge"].create(
            {"family_id": self.clima.id, "target_id": extra.id}
        ).action_merge()
        self._classify()
        self.assertFalse(self.clima.active)
        self.assertIn("clima", extra.keywords)
        self.assertEqual(self._families(order), {"Split": "Aire"})

    def test_catalog_compares_by_family_across_obras(self):
        self._obra("Local P", [("CLIMATIZACION", ["Split"])])
        self._obra("Vivienda Q", [("CLIMA Y EXTRACCION", ["Conducto", "Rejilla"])])
        self._classify()
        boss = self.env.ref("base.user_admin")
        question = self.env["assistant.ai.question"].create(
            {"user_id": boss.id, "text": "x"}
        )
        reply = question._run_tool(
            question._tools(),
            "consultar",
            {
                "que": "partidas",
                "filtros": [
                    {"campo": "familia", "operador": "contiene", "valor": "clima"}
                ],
                "agrupar": "obra",
            },
        )
        groups = {g["obra"]: g["cantidad"] for g in reply["result"]["grupos"]}
        self.assertEqual(groups, {"Local P": 1, "Vivienda Q": 2})
        # Por familia y obra, sin filtrar: agrupar por familia también vale.
        reply = question._run_tool(
            question._tools(),
            "consultar",
            {"que": "partidas", "agrupar": "familia,obra"},
        )
        pairs = {
            (g["familia"], g["obra"]): g["cantidad"] for g in reply["result"]["grupos"]
        }
        self.assertEqual(pairs[("Climatización", "Vivienda Q")], 2)

    def test_supplier_average_price_by_family(self):
        order = self._obra("Local V", [("SUELOS", ["Porcelanico 60x60"])])
        self._classify()
        line = order.order_line.filtered(lambda l: not l.display_type)
        m2 = self.env.ref("uom.product_uom_unit")
        for vendor, qty, price in (
            ("Pavimentos Norte", 10, 42.0),
            ("Pavimentos Sur", 20, 33.6),
        ):
            bill = self.env["account.move"].create(
                {
                    "move_type": "in_invoice",
                    "partner_id": self.env["res.partner"].create({"name": vendor}).id,
                    "invoice_date": "2026-11-20",
                    "project_id": order.project_id.id,
                    "invoice_line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.product.id,
                                "name": "Porcelanico",
                                "quantity": qty,
                                "price_unit": price,
                                "product_uom_id": m2.id,
                                "tax_ids": [(6, 0, [])],
                                "construction_line_id": line.id,
                            },
                        )
                    ],
                }
            )
            bill.action_post()
        boss = self.env.ref("base.user_admin")
        question = self.env["assistant.ai.question"].create(
            {"user_id": boss.id, "text": "x"}
        )
        reply = question._run_tool(
            question._tools(),
            "consultar",
            {
                "que": "gastos",
                "filtros": [
                    {"campo": "familia", "operador": "contiene", "valor": "paviment"}
                ],
                "agrupar": "proveedor",
                "sumar": ["importe"],
            },
        )
        prices = {
            g["proveedor"]: (g["unidades"], g["precio_medio"])
            for g in reply["result"]["grupos"]
        }
        # El precio medio lo calcula el código: importe ÷ unidades.
        self.assertEqual(
            prices, {"Pavimentos Norte": (10, 42.0), "Pavimentos Sur": (20, 33.6)}
        )

    def test_obras_compare_in_percent_only_with_billing(self):
        order = self._obra("Local R", [("SUELOS", ["Gres"])])
        fields_ = self.env["assistant.ai.question"]._catalog()["obras"]["fields"]
        for label in ("desviacion", "desviacion_pct", "margen_pct"):
            self.assertEqual(fields_[label][2], "account.group_account_invoice", label)
        self.assertIn("avance", fields_)
        # Sin nada ejecutado no hay % de desviación (no divide entre cero).
        self.assertEqual(order.assistant_deviation_percent, 0.0)
        # Sin pedir campos, los de comparar no se calculan (son caros).
        boss = self.env.ref("base.user_admin")
        question = self.env["assistant.ai.question"].create(
            {"user_id": boss.id, "text": "x"}
        )
        row = question._run_tool(question._tools(), "consultar", {"que": "obras"})[
            "result"
        ]["filas"][0]
        self.assertIn("margen", row)
        self.assertNotIn("desviacion_pct", row)
