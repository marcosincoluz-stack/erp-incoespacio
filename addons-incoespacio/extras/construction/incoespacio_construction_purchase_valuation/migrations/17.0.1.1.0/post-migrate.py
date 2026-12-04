# La plantilla es noupdate: lleva a la base los nuevos destinatarios (correo
# de obra en email_to, la ficha en copia solo si tiene correo).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    template = env.ref(
        "incoespacio_construction_purchase_valuation.mail_template_valuation",
        raise_if_not_found=False,
    )
    if template:
        template.write(
            {
                "partner_to": "{{ object.partner_id.id if object.partner_id.email"
                " or not object.purchase_id.valuation_email else '' }}",
                "email_to": "{{ object.purchase_id.valuation_email or '' }}",
            }
        )
    # Las mediciones de antes, a la relación que recogió su cantidad a origen.
    cr.execute(
        """
        UPDATE construction_purchase_measure m
           SET valuation_id = l.valuation_id
          FROM construction_purchase_valuation_line l
         WHERE m.valuation_id IS NULL
           AND l.purchase_line_id = m.purchase_line_id
           AND l.qty_origin = m.qty_origin
        """
    )
