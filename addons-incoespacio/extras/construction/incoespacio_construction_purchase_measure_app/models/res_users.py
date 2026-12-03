from odoo import api, models

ACTION = "incoespacio_construction_purchase_measure_app.action_measure_app"
MEASURER = "incoespacio_construction_purchase_measure.group_purchase_measurer"


class ResUsers(models.Model):
    _inherit = "res.users"

    def _measure_home(self):
        """Quien mide en obra entra directo a la pantalla de medir, salvo que
        ya tenga otra pantalla de inicio elegida."""
        action = self.env.ref(ACTION, raise_if_not_found=False)
        users = self.filtered(
            lambda u: not u.share and not u.action_id and u.has_group(MEASURER)
        )
        if action and users:
            # sudo justificado: solo se pone la pantalla de inicio de quien mide.
            users.sudo().write({"action_id": action.id})

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users._measure_home()
        return users

    def write(self, vals):
        res = super().write(vals)
        if any(
            k == "groups_id" or k.startswith(("in_group_", "sel_groups_")) for k in vals
        ):
            self._measure_home()
        return res
