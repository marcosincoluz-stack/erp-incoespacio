from markupsafe import Markup

from odoo import _, fields, models

from odoo.addons.incoespacio_ai_guard.guard import detect

# docs/asistente-ia-inyeccion.md, sprint 3. Después de que el OCR rellene el
# borrador, se busca texto escrito para manipular a la IA en todo lo que ha
# leído. No bloquea: marca y avisa, y quien revisa decide. Que las líneas sumen
# el total ya lo comprueba incoespacio_invoice_ocr_product (estado «revisar»).
MAX_REASONS = 5
SECTIONS = {"lineas": "línea", "factura": "factura", "emisor": "proveedor"}
KEYS = {"descripcion": "concepto", "numero": "número", "nombre": "nombre"}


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


def _place(where):
    """«lineas 3.descripcion» → «línea 3 (concepto)»."""
    head, _dot, key = where.partition(".")
    name, _space, number = head.partition(" ")
    head = ("%s %s" % (SECTIONS.get(name, name), number)).strip()
    key = key.split(".")[-1]
    return "%s (%s)" % (head, KEYS.get(key, key)) if key else head


class AccountMove(models.Model):
    _inherit = "account.move"

    ocr_suspicious = fields.Boolean(
        string="Texto sospechoso (OCR)", copy=False, tracking=True
    )
    ocr_suspicious_reason = fields.Text(
        string="Dónde está el texto sospechoso", copy=False
    )

    def _apply_ai_extracted_data(self, data, force=False):
        result = super()._apply_ai_extracted_data(data, force=force)
        reasons = self._ocr_suspicious_reasons(data)
        self.write(
            {
                "ocr_suspicious": bool(reasons),
                "ocr_suspicious_reason": "\n".join(reasons) or False,
            }
        )
        if reasons:
            self.message_post(
                body=Markup("<div class='alert alert-danger'><b>%s</b><br/>%s</div>")
                % (
                    _("Revisar a mano: el OCR ha leído texto sospechoso."),
                    Markup("<br/>").join(reasons),
                ),
                subtype_xmlid="mail.mt_note",
            )
        return result

    def _ocr_suspicious_reasons(self, data):
        reasons = []
        for where, text in _strings(data):
            reason = detect(text)
            if reason:
                reasons.append(
                    _("Texto sospechoso (%s) en %s") % (reason, _place(where))
                )
        return reasons[:MAX_REASONS]

    def action_ocr_reviewed(self):
        """Quien la ha revisado quita la marca: el aviso se tacha."""
        for move in self:
            move.message_post(
                body=_("Revisada a mano por %s.") % self.env.user.name,
                subtype_xmlid="mail.mt_note",
            )
        self.write({"ocr_suspicious": False})
        self.env["assistant.alert"]._recheck_later(self)
        return True
