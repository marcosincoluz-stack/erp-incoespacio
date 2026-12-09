from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestClientShare(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        income = cls.env["account.account"].search(
            [("account_type", "=", "income"), ("company_id", "=", company.id)],
            limit=1,
        )
        cls.tax = cls.env["account.tax"].create(
            {"name": "IVA 21 test", "amount": 21, "type_tax_use": "sale"}
        )
        Partner = cls.env["res.partner"]
        cls.ana = Partner.create({"name": "Ana Promotora", "vat": "ESA00000000"})
        cls.bea = Partner.create({"name": "Bea Promotora"})
        cls.carla = Partner.create({"name": "Carla Promotora"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Partida reparto",
                "type": "service",
                "invoice_policy": "order",
                "taxes_id": [(5, 0, 0)],
                "property_account_income_id": income.id if income else False,
            }
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.ana.id,
                "bc3": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 10,
                            "price_unit": 33.33,
                            "tax_id": [Command.set(cls.tax.ids)],
                        }
                    ),
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 7,
                            "price_unit": 101,
                            "tax_id": [Command.set(cls.tax.ids)],
                        }
                    ),
                ],
            }
        )
        cls.order.action_confirm()

    def _shares(self, *pairs):
        self.order.client_share_ids = [Command.clear()] + [
            Command.create({"partner_id": p.id, "percent": pct}) for p, pct in pairs
        ]

    def _cert(self, qtys=(3, 1), retention=5.0):
        action = self.order.action_create_certification()
        cert = self.env["construction.certification"].browse(action["res_id"])
        cert.retention_rate = retention
        for line, qty in zip(
            cert.line_ids.filtered(lambda l: not l.display_type), qtys
        ):
            line.qty_period = qty
        return cert

    def _invoice(self, cert):
        cert.action_confirm()
        cert.action_create_invoice()
        return cert.share_invoice_ids

    # -- Reparto ------------------------------------------------------------

    def test_share_set_validation(self):
        with self.assertRaises(ValidationError):
            self._shares((self.ana, 50), (self.bea, 40))
        with self.assertRaises(ValidationError):
            self._shares((self.bea, 50), (self.carla, 50))
        with self.assertRaises(ValidationError):
            self._shares((self.ana, 50), (self.ana, 50))

    def test_principal_takes_the_rest_in_form(self):
        """Añadir otro cliente sin % y luego ponérselo: el principal se ajusta solo."""
        order = self.env["sale.order"].create({"partner_id": self.ana.id})
        form = Form(order)
        with form.client_share_ids.new() as row:
            row.partner_id = self.bea
        with form.client_share_ids.edit(0) as row:
            self.assertEqual(row.partner_id, self.bea)
            row.percent = 40
        form.save()
        by_partner = {s.partner_id: s.percent for s in order.client_share_ids}
        self.assertEqual(by_partner, {self.ana: 60.0, self.bea: 40.0})

    def test_split_equally(self):
        self._shares((self.ana, 10), (self.bea, 10), (self.carla, 80))
        self.order.action_split_equally()
        self.assertEqual(
            self.order.client_share_ids.mapped("percent"), [33.33, 33.33, 33.34]
        )

    def test_certification_copies_shares(self):
        self._shares((self.ana, 60), (self.bea, 40))
        cert = self._cert()
        self.assertEqual(cert.share_ids.partner_id, self.ana | self.bea)
        self.assertEqual(cert.share_ids.mapped("percent"), [60, 40])

    # -- Facturar -----------------------------------------------------------

    def test_without_shares_single_invoice(self):
        cert = self._cert()
        moves = self._invoice(cert)
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves.partner_id, self.ana)

    def test_fifty_fifty_invoices(self):
        self._shares((self.ana, 50), (self.bea, 50))
        cert = self._cert(qtys=(3, 1))
        moves = self._invoice(cert)
        self.assertEqual(len(moves), 2)
        self.assertEqual(moves.partner_id, self.ana | self.bea)
        self.assertEqual(cert.state, "invoiced")
        self.assertIn(cert.invoice_id, moves)
        for line in cert.line_ids.filtered(lambda l: not l.display_type):
            invoiced = moves.invoice_line_ids.filtered(
                lambda aml, sol=line.sale_order_line_id: sol in aml.sale_line_ids
            )
            self.assertAlmostEqual(sum(invoiced.mapped("quantity")), line.qty_period)
        retention = sum(
            -aml.price_subtotal
            for aml in moves.invoice_line_ids
            if aml.price_subtotal < 0
        )
        self.assertAlmostEqual(retention, cert.amount_retention, places=2)
        # Lo de cada factura es lo que dice su parte (y lo que imprime el PDF).
        for share in cert.share_ids:
            self.assertEqual(share.invoice_id.partner_id, share.partner_id)
            self.assertAlmostEqual(
                share.invoice_id.amount_untaxed,
                share.amount_untaxed - share.amount_retention,
            )
            self.assertAlmostEqual(share.invoice_id.amount_total, share.amount_total)

    def test_odd_split_keeps_every_cent(self):
        self._shares((self.ana, 33.33), (self.bea, 33.33), (self.carla, 33.34))
        cert = self._cert(qtys=(1, 1))
        split = cert._split_by_share()
        for line in cert.line_ids.filtered("qty_period"):
            self.assertAlmostEqual(
                sum(part["qty"][line] for part in split.values()), line.qty_period
            )
        self.assertAlmostEqual(
            sum(part["retention"] for part in split.values()),
            cert.amount_retention,
            places=2,
        )
        # Redondear por línea y cliente puede mover céntimos, nunca más de uno por línea y parte.
        untaxed = sum(part["untaxed"] for part in split.values())
        self.assertLessEqual(abs(untaxed - cert.amount_period_untaxed), 0.01 * 2 * 3)

    def test_draft_and_cancel_blocked_with_live_invoice(self):
        self._shares((self.ana, 50), (self.bea, 50))
        cert = self._cert()
        moves = self._invoice(cert)
        moves.filtered(lambda m: m.state == "posted").button_draft()
        moves[:1].button_cancel()
        with self.assertRaises(UserError):
            cert.action_draft()
        with self.assertRaises(UserError):
            cert.action_cancel()
        moves[1:].button_cancel()
        cert.action_draft()
        self.assertEqual(cert.state, "draft")

    def test_invoice_points_back_to_certification(self):
        self._shares((self.ana, 50), (self.bea, 50))
        cert = self._cert()
        moves = self._invoice(cert)
        for move in moves:
            self.assertEqual(move.invoice_certification_id, cert)

    # -- Retención ----------------------------------------------------------

    def test_retention_return_per_client(self):
        self._shares((self.ana, 70), (self.bea, 30))
        cert = self._cert()
        self._invoice(cert)
        self.order.action_return_retention()
        returns = self.order.retention_return_invoice_ids
        self.assertEqual(returns.partner_id, self.ana | self.bea)
        by_partner = {m.partner_id: m.amount_untaxed for m in returns}
        for share in cert.share_ids:
            self.assertAlmostEqual(by_partner[share.partner_id], share.amount_retention)
        self.assertAlmostEqual(self.order.amount_retention_to_return, 0.0)

    # -- PDF ----------------------------------------------------------------

    def _pdf_html(self, xmlid, record, **ctx):
        report = self.env.ref(xmlid).with_context(**ctx)
        html, _fmt = report._render_qweb_html(report.report_name, record.ids)
        return html.decode()

    def test_certification_pdf_one_copy_per_client(self):
        self._shares((self.ana, 50), (self.bea, 50))
        cert = self._cert()
        xmlid = "incoespacio_construction_certification.action_report_construction_certification"
        html = self._pdf_html(xmlid, cert)
        self.assertIn("Bea Promotora", html)
        self.assertEqual(html.count("Corresponde a"), 2)
        only = self._pdf_html(xmlid, cert, report_share_id=cert.share_ids[1].id)
        self.assertEqual(only.count("Corresponde a"), 1)
        self.assertIn("Corresponde a Bea Promotora", " ".join(only.split()))

    def test_budget_pdf_one_copy_per_client(self):
        self._shares((self.ana, 50), (self.bea, 50))
        html = self._pdf_html("sale.action_report_saleorder", self.order)
        self.assertEqual(html.count("Corresponde a"), 2)
        self.assertIn("Bea Promotora", html)
        html = self._pdf_html(
            "incoespacio_construction_print_layout.action_report_saleorder_custom",
            self.order,
        )
        self.assertIn("Bea Promotora", html)

    def test_pdf_without_shares_unchanged(self):
        cert = self._cert()
        xmlid = "incoespacio_construction_certification.action_report_construction_certification"
        self.assertNotIn("Corresponde a", self._pdf_html(xmlid, cert))
