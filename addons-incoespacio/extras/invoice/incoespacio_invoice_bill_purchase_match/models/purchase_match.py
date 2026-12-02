"""Buscar la compra de una factura de proveedor.

Por orden: la referencia de la relación valorada (RV/2026/0001) o de la compra
escrita en la factura; si no, la compra del proveedor con algo medido aún sin
facturar que cuadra con las líneas (mismo precio, cantidad dentro de lo
pendiente, concepto parecido). Un proveedor manda una factura por obra y se
mide antes de que facture, así que casi siempre cuadra una sola.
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


def _same_price(a, b):
    return float_compare(a, b, precision_digits=2) == 0


class AccountMove(models.Model):
    _inherit = "account.move"

    def _bill_match_text(self, data=None):
        bits = [json.dumps(data or {}, ensure_ascii=False), self.ref or ""]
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
            pending[pline] = pline.qty_received - pline.qty_invoiced + own
        fit = {}
        for line in mine:
            words = _words(line.name)
            options = [
                pline
                for pline, left in pending.items()
                if _same_price(line.price_unit, pline.price_unit)
                and (
                    not strict
                    or float_compare(line.quantity, left, precision_digits=4) <= 0
                )
            ]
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
        return purchases.browse(), Valuation, purchases.browse(), "unmatched"
