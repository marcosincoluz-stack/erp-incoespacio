# Incoespacio: Medición de proveedores en obra

El día 25 el jefe de obra mide con cada proveedor lo que han hecho. Esa medición se apunta en el ERP, y es lo que el proveedor puede facturar.

## Cómo se apunta

- Menú **«Mediciones de obra»** (o *Compras → Mediciones de proveedores*). Sale una fila por partida contratada en sus obras, agrupada por proveedor, con: contratado, medido hasta ahora, **medido a origen** (la única columna que se escribe), facturado y fecha de la última medición.
- Se escribe lo hecho **desde el principio** (a origen), no lo de este mes: si el mes pasado iban 300 m² y hoy van 450, se escribe 450.
- Cada medición queda en el historial (icono del reloj): fecha, quién, medido antes, a origen y del periodo. Una medición no se cambia: si hay un error, se apunta otra.
- Si se mide menos de lo que el proveedor ya ha facturado, hay que hacerlo desde el historial con una nota que lo explique.
- Solo se mide sobre compras confirmadas.

## Permiso para los jefes de obra

En *Ajustes → Usuarios*, apartado Proyecto: **«Obra: mediciones de proveedores»**. Con él ven solo las compras de sus obras y solo pueden apuntar lo medido: no cambian la compra. Quien ya tiene permiso de Compras lo sigue viendo todo.

## Aviso

IncoBot avisa al jefe de obra de las compras de sus obras con trabajo ya empezado y sin volver a medir desde el último día 25. Lo terminado y lo que aún no ha empezado no avisan (solo compras confirmadas desde que se instala).

Cada medición guarda si se midió más de lo contratado («Más de lo contratado»), para que compras amplíe la compra o se revise.

Para medir desde el móvil, ver `incoespacio_construction_purchase_measure_mobile`.
