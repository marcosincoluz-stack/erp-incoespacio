# Incoespacio: Relación valorada cobrada en varias facturas

A veces el proveedor factura una relación valorada en dos veces (una factura a cuenta y otra con el resto).

- La primera sale con el aviso de que no cobra el importe de la relación. Si el jefe de obra le da el visto bueno y se publica, **la relación sigue abierta**: solo queda facturada cuando lo publicado llega a su importe (con el mismo margen fijo de 1 €).
- La segunda, la que completa el importe, ya no sale como «ya la cobra la factura…» ni como importe distinto: si cuadra con lo medido, se aprueba sola.
- Una factura que vuelve a cobrar la relación entera sigue bloqueada como repetida.

Depende de `incoespacio_invoice_bill_purchase_match`.
