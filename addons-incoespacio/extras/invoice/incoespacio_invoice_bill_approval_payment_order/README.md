# Incoespacio: Visto bueno y remesas de pago

Pieza «puente» entre el visto bueno de facturas de proveedor y las remesas de pago SEPA (módulo de OCA «Órdenes de pago»). Se instala sola donde estén los dos.

## Por qué hace falta

En una remesa, la factura se da por pagada al final, después de generar el fichero para el banco. El bloqueo general del pago actuaría entonces, cuando el fichero ya está en el banco. Esta pieza adelanta el control:

- **Al meter facturas en una remesa** (botón «Añadir a orden de pago» de la factura, asistente «Crear líneas de pago» o a mano), las que esperan visto bueno o están rechazadas no entran. El asistente ni siquiera las propone.
- **Al confirmar la remesa**, antes de generar el fichero, se comprueba otra vez, por si una factura volvió a esperar visto bueno después de meterla.

Las que facturación paga con «Pagar sin visto bueno» sí entran.
