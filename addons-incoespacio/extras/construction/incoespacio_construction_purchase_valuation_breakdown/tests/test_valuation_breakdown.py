from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)
from odoo.addons.incoespacio_construction_purchase_measure_breakdown.tests.test_breakdown import (
    wall,
)


class TestValuationBreakdown(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_rv_desglose", groups=MEASURER)
        painter = cls.env["res.partner"].create(
            {"name": "Pinturas García", "email": "pintor@example.com"}
        )
        order, purchase = make_obra(cls.env, cls.jefe, painter)
        cls.line = purchase.order_line
        cls.project = order.project_id
        cls.Project = cls.env["project.project"].with_user(cls.jefe)

    def _save(self, rows):
        breakdown = {str(self.line.id): rows}
        self.Project.measure_app_save(
            self.project.id, {}, False, False, False, breakdown
        )

    def test_valuation_shows_what_each_line_advanced(self):
        self._save([wall("Z", "T1", 5, 2), wall("Z", "T2", 4, 2, 50)])
        first = self.line.measure_ids[:1].valuation_id
        first.state = "sent"  # la de este mes, ya enviada
        rows = [item._as_row() for item in self.line.measure_item_ids]
        rows[1]["percent"] = 100
        rows[1]["note"] = "Terminado"
        self._save(rows)
        line = self.line.measure_ids[:1].valuation_id.line_ids
        report = line._breakdown_rows()
        self.assertEqual([r["label"] for r in report], ["Z · T2"])
        self.assertEqual((report[0]["previous"], report[0]["origin"]), (4.0, 8.0))
        self.assertEqual(line.breakdown_text, "Z · T2: 4 (Terminado)")
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html(
                "incoespacio_construction_purchase_valuation.report_valuation",
                line.valuation_id.ids,
            )[0]
            .decode()
        )
        self.assertIn("Z · T2", html)
        self.assertIn("Nota: Terminado", html)

    def test_valuation_adjusts_when_sent_without_breakdown(self):
        self.Project.measure_app_save(self.project.id, {str(self.line.id): 3})
        self.line.measure_ids[:1].valuation_id.state = "sent"
        self._save([wall("Z", "T1", 5, 2)])
        report = self.line.measure_ids[:1].valuation_id.line_ids._breakdown_rows()
        self.assertEqual(
            [(r["label"], r["period"]) for r in report],
            [("Z · T1", 10.0), ("Ajuste con lo enviado antes", -3.0)],
        )
