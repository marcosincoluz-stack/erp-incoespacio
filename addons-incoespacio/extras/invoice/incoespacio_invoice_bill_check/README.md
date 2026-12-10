# Incoespacio: Comprobaciones de facturas de proveedor

Revisa cada factura de proveedor en cuanto llega (por correo y OCR, por XML o metida a mano), sin que nadie tenga que hacer nada.

## Qué avisa

Arriba de la factura sale un recuadro amarillo, «Revisa esta factura», con los motivos:

- **Líneas ya facturadas.** Una línea con el mismo concepto, cantidad y precio que otra que ese proveedor ya facturó (en la misma obra, en los últimos 18 meses). Es el copia y pega de la factura del mes anterior. La línea sale **en rojo** y la columna «Ya facturada en» dice en qué factura salió.
  - Si esa línea ya salió igual en dos o más facturas publicadas (un alquiler, una cuota mensual), se entiende que se repite cada mes: sale **en gris** y no cuenta como aviso.
- **Cuenta bancaria distinta** de la que tiene el proveedor.
- **Receptor dudoso:** la factura no dice a quién va dirigida, o va a un nombre que no parece tu empresa. Si trae el CIF de otra empresa, ya la para el OCR.
- **Primera factura** de ese proveedor en esa obra.

## Lo único que bloquea

**Una factura repetida no se puede publicar.** Lo es si el mismo proveedor (aunque esté dado de alta dos veces con el mismo CIF) ya mandó una con el mismo número, escrito igual o distinto («F-0012» = «F12»), o si el PDF es el mismo.

- Sale un recuadro rojo con la factura de la que parece repetida.
- Si no lo es, facturación pulsa **«No es duplicada»** y explica por qué. Queda escrito en la factura.
- Si después cambian el proveedor o el número, hay que volver a confirmarlo.

Filtros en la lista de facturas: «Parecen repetidas» y «Con líneas ya facturadas».
