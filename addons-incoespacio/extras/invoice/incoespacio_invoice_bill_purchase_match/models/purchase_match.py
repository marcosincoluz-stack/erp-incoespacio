"""Buscar la compra de una factura de proveedor.

Por orden: la referencia de la relación valorada (RV/2026/0001) o de la compra
escrita en la factura; si no, la compra del proveedor con algo medido aún sin
facturar que cuadra con las líneas (precio neto dentro de la tolerancia,
cantidad dentro de lo pendiente, concepto parecido); y si las líneas no casan
(factura de una sola línea), la única relación valorada enviada y sin facturar
cuyo importe coincide con el de la factura.
"""

import json
import re

from odoo import models
from odoo.tools import float_compare

from odoo.addons.incoespacio_invoice_ocr_product.models.account_move import (
    _score,
    _words,
)

_RV = re.compile(r"RV[\s/\-_.]*(\d{4})[\s/\-_.]*(\d{1,6})", re.IGNORECASE)
_MIN_SCORE = 0.5
# Tolerancia de precio e importe: el mayor de estos dos.
_TOLERANCE_PARAM = "incoespacio.bill_match_price_tolerance"
_TOLERANCE_PCT = 0.5
_TOLERANCE_MIN = 0.02
# El total, con margen fijo: un porcentaje dejaría pasar cientos de euros en
# una relación grande.
_AMOUNT_PARAM = "incoespacio.bill_match_amount_tolerance"
_AMOUNT_TOLERANCE = 1.0


def _net_price(line):
    """Precio unitario después del descuento (lo que de verdad se cobra)."""
    if line.quantity:
        return line.price_subtotal / line.quantity
    return line.price_unit


class AccountMove(models.Model):
    _inherit = "account.move"

    def _bill_param(self, key, default):
        return float(self.env["ir.config_parameter"].sudo().get_param(key, default))

    def _bill_close_enough(self, value, target):
        """¿value vale lo mismo que target, salvo redondeos del proveedor?"""
        pct = self._bill_param(_TOLERANCE_PARAM, _TOLERANCE_PCT)
        tolerance = max(_TOLERANCE_MIN, abs(target) * pct / 100.0)
        return abs(value - target) <= tolerance + 1e-9

    def _bill_amount_close(self, value, target):
        """¿El total de la factura es el de la relación, salvo céntimos?"""
        tolerance = self._bill_param(_AMOUNT_PARAM, _AMOUNT_TOLERANCE)
        return abs(value - target) <= tolerance + 1e-9

    def _bill_match_text(self, data=None):
        raw = json.dumps(data, ensure_ascii=False) if data else None  # o lo guardado
        bits = [raw or self.ocr_raw_extracted_json or "", self.ref or ""]
        bits += self.invoice_line_ids.mapped("name")
        return " ".join(b for b in bits if b).upper()

    def _bill_open_purchases(self):
        self.ensure_one()
        if not self.commercial_partner_id:
            return self.env["purchase.order"]
        return self.env["purchase.order"].search(
            [
                ("partner_id.commercial_partner_id", "in", self._bill_supplier_ids()),
                ("state", "in", ("purchase", "done")),
                ("project_id", "!=", False),
            ]
        )

    def _bill_pending(self, pline, own=0.0):
        """Lo medido de una línea de compra que aún no se ha facturado. Cuenta
        también lo facturado por relación valorada, sin líneas enlazadas."""
        valued = max(
            self.env["construction.purchase.valuation.line"]
            .search(
                [
                    ("purchase_line_id", "=", pline.id),
                    ("valuation_id.state", "=", "invoiced"),
                ]
            )
            .mapped("qty_origin"),
            default=0.0,
        )
        return pline.qty_received - max(pline.qty_invoiced - own, valued)

    def _bill_fit(self, purchase, strict=True):
        """Casa cada línea de la factura con una de la compra. Devuelve
        {línea factura: línea compra}. strict: solo si cuadran todas y sin
        pasar de lo medido (para elegir la compra); sin strict, la compra ya
        está elegida y se enlaza lo que se pueda, aunque se pase de lo medido,
        para que el aviso diga cuánto."""
        self.ensure_one()
        mine = self.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        pending = {}
        for pline in purchase.order_line.filtered(lambda l: not l.display_type):
            # Lo de esta misma factura no cuenta como ya facturado.
            own = sum(line.quantity for line in mine if line.purchase_line_id == pline)
            pending[pline] = self._bill_pending(pline, own)
        fit = {}
        for line in mine:
            words = _words(line.name)
            options = [
                pline
                for pline, left in pending.items()
                if self._bill_close_enough(_net_price(line), pline.price_unit)
                and (
                    not strict
                    or float_compare(line.quantity, left, precision_digits=4) <= 0
                )
            ]
            if not options and not strict:  # otro precio: el concepto más parecido
                score = {p: _score(words, _words(p.name)) for p in pending}
                top = max(score.values(), default=0)
                options = [p for p, s in score.items() if s == top >= _MIN_SCORE]
            if len(options) > 1:
                options = [
                    pline
                    for pline in options
                    if _score(words, _words(pline.name)) >= _MIN_SCORE
                ]
            if len(options) != 1:
                if strict:
                    return {}
                continue
            fit[line] = options[0]
            pending[options[0]] -= line.quantity
        return fit

    def _bill_valuation_fits(self, valuation):
        """La factura cobra justo lo de la relación valorada."""
        return valuation and self._bill_amount_close(
            self.amount_untaxed, valuation.amount_total
        )

    def _bill_find_purchase(self, data=None):
        """(compra, relación valorada, candidatas, estado)."""
        self.ensure_one()
        Valuation = self.env["construction.purchase.valuation"]
        purchases = self._bill_open_purchases()
        if not purchases:
            return purchases, Valuation, purchases, "no_purchase"
        text = self._bill_match_text(data)
        for year, number in _RV.findall(text):
            name = "RV/%s/%04d" % (year, int(number))
            valuation = Valuation.search(
                [("name", "=", name), ("purchase_id", "in", purchases.ids)], limit=1
            )
            if valuation:
                return valuation.purchase_id, valuation, purchases.browse(), "matched"
        named = purchases.filtered(lambda p: p.name.upper() in text)
        if len(named) == 1:
            return named, Valuation, purchases.browse(), "matched"
        fitting = purchases.filtered(lambda p: self._bill_fit(p))
        if len(fitting) > 1:
            # Desempate: el nombre de la obra escrito en la factura.
            by_name = fitting.filtered(
                lambda p: p.project_id.name and p.project_id.name.upper() in text
            )
            fitting = by_name if len(by_name) == 1 else fitting
        if len(fitting) == 1:
            return fitting, Valuation, purchases.browse(), "matched"
        if fitting:
            return purchases.browse(), Valuation, fitting, "ambiguous"
        # Una sola línea («Certificación nº 3»): por el importe de la relación.
        open_ones = Valuation.search(
            [("purchase_id", "in", purchases.ids), ("state", "=", "sent")]
        ).filtered(self._bill_valuation_fits)
        if len(open_ones) == 1:
            return open_ones.purchase_id, open_ones, purchases.browse(), "matched"
        return purchases.browse(), Valuation, purchases.browse(), "unmatched"
