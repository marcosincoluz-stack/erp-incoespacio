def migrate(cr, version):
    # «Medir hoy» deja de ser la pantalla de inicio: en el móvil se abre sola y
    # en el PC el jefe de obra entra como cualquiera.
    cr.execute(
        """UPDATE res_users SET action_id = NULL WHERE action_id = (
            SELECT res_id FROM ir_model_data WHERE module = %s AND name = %s)""",
        ("incoespacio_construction_purchase_measure_app", "action_measure_app"),
    )
