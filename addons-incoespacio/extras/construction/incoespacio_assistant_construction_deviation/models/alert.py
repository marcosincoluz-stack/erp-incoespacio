from odoo import models

from .alert_type import CODE, FULL_COST


class AssistantAlert(models.Model):
    _inherit = "assistant.alert"

    def _touch(self, atype, user, record, message, responsible, today, since=None):
        # Nunca una cifra que no vería en pantalla: sin Facturación, sin importes.
        if atype.code == CODE and not user.has_group(FULL_COST):
            message = atype._deviation_text_plain(record)
        return super()._touch(atype, user, record, message, responsible, today, since)
