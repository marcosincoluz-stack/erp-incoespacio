from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.incoespacio_construction_purchase_measure.tests.test_purchase_measure import (
    MEASURER,
    make_obra,
)


def wall(zone, name, length, height, percent=100, **extra):
    return dict(
        zone=zone, name=name, length=length, height=height, percent=percent, **extra
    )


class TestBreakdown(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefe = new_test_user(cls.env, login="jefe_desglose", groups=MEASURER)
        painter = cls.env["res.partner"].create(
            {"name": "Pinturas García", "email": "pintor@example.com"}
        )
        cls.order, purchase = make_obra(cls.env, cls.jefe, painter)
        cls.line = purchase.order_line
        cls.project = cls.order.project_id
        cls.Project = cls.env["project.project"].with_user(cls.jefe)

    def _save(self, rows, values=None, user=None):
        Project = self.Project.with_user(user) if user else self.Project
        breakdown = {str(self.line.id): rows}
        return Project.measure_app_save(
            self.project.id, values or {}, False, False, False, breakdown
        )

    def test_qty_from_dimensions_percent_and_contract(self):
        self._save(
            [
                wall("Planta baja – Salón", "T1", 5, 2.7),
                wall("Planta baja – Salón", "T2", 4, 2.7, 50),
                {"zone": "Cocina", "name": "Resto", "percent": 10},
            ]
        )
        items = self.line.measure_item_ids
        self.assertEqual([round(q, 4) for q in items.mapped("qty")], [13.5, 5.4, 85.0])
        self.assertAlmostEqual(self.line.qty_received, 103.9)
        measure = self.line.measure_ids[:1]
        self.assertEqual(len(measure.breakdown), 3)
        self.assertIn(
            "Planta baja – Salón · T2: 4 × 2,7 × 50 % = 5,4", measure.breakdown_text
        )

    def test_server_ignores_the_phone_total(self):
        self._save([wall("Z", "T1", 5, 2)], values={str(self.line.id): 999})
        self.assertEqual(self.line.qty_received, 10)

    def test_rows_keep_their_id_and_come_back(self):
        self._save([wall("Z", "T1", 5, 2, 50)])
        item = self.line.measure_item_ids
        data = self.Project.measure_app_lines(self.project.id)
        line = data["groups"][0]["lines"][0]
        self.assertEqual(line["kind"], "surface")
        row = dict(line["items"][0], percent=100)
        self._save([row])
        self.assertEqual(self.line.measure_item_ids, item)
        self.assertEqual(self.line.qty_received, 10)
        self.assertEqual(len(self.line.measure_ids), 2)

    def test_only_notes_saves_without_measuring(self):
        self._save([wall("Z", "T1", 5, 2)])
        row = dict(self.line.measure_item_ids._as_row(), note="Falta el remate")
        result = self._save([row])
        self.assertEqual(result["message"], "Desglose guardado.")
        self.assertEqual(len(self.line.measure_ids), 1)
        self.assertEqual(self.line.measure_item_ids.note, "Falta el remate")

    def test_other_jefe_cannot_see_or_touch_it(self):
        self._save([wall("Z", "T1", 5, 2)])
        stranger = new_test_user(self.env, login="otro_desglose", groups=MEASURER)
        Item = self.env["construction.purchase.measure.item"].with_user(stranger)
        self.assertFalse(Item.search([]))
        with self.assertRaises(AccessError):
            self._save([wall("Z", "T1", 1, 1)], user=stranger)
