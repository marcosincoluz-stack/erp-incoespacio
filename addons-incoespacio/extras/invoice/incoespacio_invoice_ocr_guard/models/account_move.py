from markupsafe import Markup

from odoo import _, fields, models
from odoo.tools import formatLang

from odoo.addons.incoespacio_ai_guard.guard import detect

# docs/asistente-ia-inyeccion.md, sprint 3. Después de que el OCR rellene el
# borrador, se comprueba lo que ha leído. No bloquea: marca y avisa, y quien
# revisa decide.
MAX_REASONS = 5


def _strings(data, where=""):
    """(dónde, texto) de cada texto que ha leído el OCR."""
    if isinstance(data, dict):
        for key, value in data.items():
            yield from _strings(value, "%s.%s" % (where, key) if where else key)
    elif isinstance(data, list):
        for index, value in enumerate(data, start=1):
            yield from _strings(value, "%s %d" % (where, index))
    elif isinstance(data, str):
        yield where, data


SECTIONS = {"lineas": "línea", "factura": "factura", "emisor": "proveedor"}
KEYS = {"descripcion": "concepto", "numero": "número", "nombre": "nombre"}


def _place(where):
    """«lineas 3.descripcion» → «línea 3 (concepto)»."""
    head, _dot, key = where.partition(".")
    name, _space, number = head.partition(" ")
    head = ("%s %s" % (SECTIONS.get(name, name), number)).strip()
    key = key.split(".")[-1]
    return "%s (%s)" % (head, KEYS.get(key, key)) if key else head


class AccountMove(models.Model):
    _inherit = "account.move"

    ocr_review_needed = fields.Boolean(
        string="Revisar a mano", copy=False, tracking=True
    )
    ocr_review_reason = fields.Text(string="Por qué revisarla", copy=False)

    def _apply_ai_extracted_data(self, data, force=False):
        result = super()._apply_ai_extracted_data(data, force=force)
        if result:
            reasons = self._ocr_review_reasons(data)
            self.write(
                {
                    "ocr_review_needed": bool(reasons),
                    "ocr_review_reason": "\n".join(reasons) or False,
                }
            )
            if reasons:
                self.message_post(
                    body=Markup(
                        "<div class='alert alert-danger'><b>%s</b><br/>%s</div>"
                    )
                    % (
                        _("Revisar a mano lo que ha leído el OCR:"),
                        Markup("<br/>").join(reasons),
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        return result

    def _ocr_review_reasons(self, data):
        reasons = []
        for where, text in _strings(data):
            reason = detect(text)
            if reason:
                reasons.append(
                    _("Texto sospechoso (%s) en %s") % (reason, _place(where))
                )
        total = float((data.get("factura") or {}).get("total") or 0.0)
        lines = self.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        if total and lines:
            # Las líneas que ha creado, con su IVA, tienen que dar el total que
            # pone la factura (un margen de redondeo de céntimos).
            gap = abs(self.amount_total - total)
            if gap > max(0.05, total * 0.005):
                lines_txt = formatLang(
                    self.env, self.amount_total, currency_obj=self.currency_id
                )
                total_txt = formatLang(self.env, total, currency_obj=self.currency_id)
                reasons.append(
                    _(
                        "Las líneas suman %(lines)s y el total de la factura es %(total)s"
                    )
                    % {"lines": lines_txt, "total": total_txt}
                )
        return reasons[:MAX_REASONS]

    def action_ocr_reviewed(self):
        """Quien la ha revisado quita la marca: el aviso se tacha."""
        for move in self:
            move.message_post(
                body=_("Revisada a mano por %s.") % self.env.user.name,
                subtype_xmlid="mail.mt_note",
            )
        self.write({"ocr_review_needed": False})
        self.env["assistant.alert"]._recheck_later(self)
        return True
