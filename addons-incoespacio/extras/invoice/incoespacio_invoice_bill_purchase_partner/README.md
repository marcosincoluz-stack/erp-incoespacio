# Incoespacio: La factura de proveedor va a la ficha de su compra

Si un proveedor tiene dos fichas con el mismo CIF (por ejemplo una con «ES» delante y otra sin él), el OCR puede quedarse con la que no es. La compra se encuentra igual, porque se busca entre todas las fichas con ese CIF, pero la factura se pagaría a la otra ficha.

Al enlazar la factura (en borrador) con su compra, si la ficha no es la de la compra **pasa al proveedor de la compra**. Los impuestos que leyó el OCR no se tocan y el cambio queda anotado en el historial de la factura.

Las fichas repetidas conviene fusionarlas igualmente.

Depende de `incoespacio_invoice_bill_purchase_match`.
