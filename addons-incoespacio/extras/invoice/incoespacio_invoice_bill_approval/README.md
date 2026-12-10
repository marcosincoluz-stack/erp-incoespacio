# Incoespacio: Visto bueno de facturas de proveedor

Ninguna factura de proveedor se paga sin que la confirme quien sabe si el trabajo es real.

## Quién da el visto bueno

- **Factura de obra:** el jefe de esa obra (el responsable del proyecto).
- **Factura que no es de obra** (gestoría, oficina…): facturación.
- **Abonos:** no lo necesitan, porque bajan lo que se paga.

## Cómo se usa

- Cada factura nueva entra **esperando visto bueno** (recuadro amarillo). El jefe de obra recibe un aviso de IncoBot y tiene el menú **Proveedores → Facturas de mis obras**: amarillo lo que espera, verde lo aprobado, rojo lo rechazado.
- **Reconocer:** «este trabajo se ha hecho y el importe es el que toca». Si la factura tiene líneas ya facturadas antes (en rojo), hay que escribir por qué está bien.
- **Rechazar:** con el motivo. No se pagará, y facturación recibe aviso para reclamar al proveedor. También se puede rechazar una ya aprobada mientras no esté pagada.
- Se pueden marcar varias a la vez desde la lista.
- Si alguien cambia la factura después del visto bueno (proveedor, número, obra, «no es de obra», cuenta bancaria de destino, líneas o total), el visto bueno se anula.
- **Obra sin responsable:** nadie puede reconocer sus facturas; hay que asignar el responsable en el proyecto (o pagarla sin visto bueno, ver abajo).
- **«No es de obra»:** quien marca una factura como «no es de obra» no puede ser quien la apruebe; la aprueba otra persona de facturación.

## El pago

- **No se puede pagar** una factura que espera visto bueno o está rechazada: ni con «Registrar pago», ni en una remesa, ni casándola con el extracto del banco. Sí se puede casar con un abono del proveedor.
- **Urgencias:** el responsable de contabilidad (Administrador de contabilidad) puede usar **«Pagar sin visto bueno»** escribiendo el motivo. Queda en la factura, y el filtro «Pagadas sin visto bueno» las lista todas.

## Permiso para los jefes de obra

En *Ajustes → Usuarios*, a cada jefe de obra se le marca **«Obra: visto bueno de facturas»** (en el apartado de Proyecto). Con él:

- Ve solo las facturas de proveedor de las obras de las que es responsable. No ve las de otras obras ni las de clientes.
- Solo puede **Reconocer** o **Rechazar**. No puede editar la factura, publicarla ni pagarla.
- Tiene su propio menú, **«Facturas de obra»**, y una ficha sencilla de cada factura: proveedor, número, obra, importe, líneas (en rojo las ya facturadas) y el PDF en el historial.

No hace falta darle el permiso de facturación de Odoo. Si ya lo tiene porque hace otras cosas, puede tener los dos y sigue viéndolo todo.

## Al instalar

Las facturas ya publicadas quedan aprobadas («Anterior al visto bueno»), para no frenar pagos en curso. Los borradores pasan a esperar visto bueno.
