from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)
from odoo.addons.incoespacio_construction_purchase_measure_breakdown.tests.test_breakdown import (
    wall,
)

ZONE = "PB – Salón"


class TestCertBreakdown(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_cert_desglose", groups=MEASURER)
        painter = cls.env["res.partner"].create(
            {"name": "Pinturas García", "email": "pintor@example.com"}
        )
        cls.order, purchase = make_obra(cls.env, cls.jefe, painter)
        cls.line = purchase.order_line
        cls.Project = cls.env["project.project"].with_user(cls.jefe)

    def _measure(self, rows):
        self.Project.measure_app_save(
            self.order.project_id.id, {}, False, False, False, {str(self.line.id): rows}
        )

    def _filled(self):
        action = self.order.action_create_certification()
        cert = self.env["construction.certification"].browse(action["res_id"])
        cert.action_fill_from_measures()
        return cert, cert.line_ids.filtered(lambda l: not l.display_type)

    def _first(self):
        self._measure([wall(ZONE, "T1", 5, 2.7), wall(ZONE, "T2", 4, 2.7, 50)])
        cert, line = self._filled()
        cert.action_confirm()
        rows = [item._as_row() for item in self.line.measure_item_ids]
        rows[1]["percent"] = 100
        self._measure(rows)
        return cert, line

    def test_first_cert_brings_one_row_per_line(self):
        self._measure([wall(ZONE, "T1", 5, 2.7), wall(ZONE, "T2", 4, 2.7, 50)])
        _cert, line = self._filled()
        comments = [row["comment"] for row in line.bc3_cert_measures]
        self.assertEqual(comments, [ZONE + " · T1", ZONE + " · T2 (50 %)"])
        self.assertAlmostEqual(line.qty_origin, 18.9)

    def test_next_cert_brings_only_the_advance(self):
        self._first()
        _cert, line = self._filled()
        self.assertEqual(len(line.bc3_cert_measures), 1)
        row = line.bc3_cert_measures[0]
        self.assertEqual(row["comment"], ZONE + " · T2 (50 % → 100 %)")
        self.assertAlmostEqual(row["units"], 0.5)
        self.assertAlmostEqual(line.qty_previous, 18.9)
        self.assertAlmostEqual(line.qty_origin, 24.3)

    def test_a_cancelled_cert_does_not_count(self):
        first, _line = self._first()
        first.action_cancel()
        _cert, line = self._filled()
        self.assertEqual(len(line.bc3_cert_measures), 2)
        self.assertAlmostEqual(line.qty_origin, 24.3)
