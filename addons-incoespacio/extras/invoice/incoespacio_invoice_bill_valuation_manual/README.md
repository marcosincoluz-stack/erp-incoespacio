# Incoespacio: Facturación corrige la relación valorada de la factura

A veces el proveedor cita en la factura la relación valorada equivocada, por ejemplo la del mes anterior. El OCR la lee tal cual y la factura se queda con esa relación y con el aviso «Factura X sin IVA y la relación valorada … es de Y».

Con este módulo, Facturación puede cambiarla a mano en la factura en borrador (campo **Relación valorada**):

- Solo se ofrecen las relaciones enviadas o facturadas de la compra de la factura. Una de otra compra no se admite.
- Al cambiarla se vuelve a comprobar la factura. Si ahora cuadra, se aprueba sola como siempre.
- La que se elige a mano no la vuelve a cambiar el ERP, aunque se deje vacía.
- El cambio queda en el historial de la factura.
- Si se cambia la compra, se quita la relación de la compra anterior y se busca la de la nueva por el importe.

Depende de `incoespacio_invoice_bill_purchase_match`.
