from . import models


def post_init_hook(env):
    # Los que ya miden entran directos a la pantalla de medir.
    env["res.users"].search([("share", "=", False)])._measure_home()
