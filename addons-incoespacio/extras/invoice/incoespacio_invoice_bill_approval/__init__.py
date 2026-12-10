from . import models
from . import wizard


def post_init_hook(env):
    # Lo ya publicado sigue pudiéndose pagar: se aprobó como hasta ahora.
    # Los borradores y los abonos entran en el circuito nuevo.
    env.cr.execute(
        """
        UPDATE account_move
           SET bill_review_state = CASE
                   WHEN move_type = 'in_refund' OR state = 'posted' THEN 'approved'
                   ELSE 'pending'
               END,
               bill_review_note = CASE
                   WHEN move_type = 'in_invoice' AND state = 'posted'
                   THEN 'Anterior al visto bueno'
               END
         WHERE move_type IN ('in_invoice', 'in_refund')
           AND state != 'cancel'
           AND bill_review_state IS NULL
        """
    )
