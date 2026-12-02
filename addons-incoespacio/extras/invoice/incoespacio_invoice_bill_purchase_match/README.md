# Incoespacio: Factura de proveedor enlazada a su compra

Cuando llega una factura de proveedor, el ERP busca solo a qué compra (y por tanto a qué obra y partidas) corresponde, y la compara con lo medido.

## Cómo encuentra la compra

1. **La referencia escrita en la factura:** la de la relación valorada (`RV/2026/0001`, también escrita «RV-2026-0001») o el número de la compra.
2. **Lo medido sin facturar:** la compra del proveedor donde hay algo medido aún sin facturar que cuadra con las líneas (mismo precio, cantidad dentro de lo medido, concepto parecido). Como el proveedor manda una factura por obra y se mide antes, casi siempre cuadra una sola.
3. **El importe de la relación valorada:** si la factura viene en una sola línea («Certificación nº 3: 1.725 €») y su importe sin IVA coincide con la única relación enviada y sin facturar del proveedor (o con la que cita), cuadra por la relación. Las líneas del proveedor no se tocan.
4. Si cuadran varias, desempata el nombre de la obra escrito en la factura. Si sigue habiendo duda, **facturación elige** la compra en «Compra de la factura» entre las que cuadran.
5. Si no cuadra con nada medido, la factura se queda esperando el visto bueno con el aviso «No hay nada medido sin facturar a este proveedor que cuadre con esta factura». Es justo la factura que hay que mirar.

Al enlazarla, **la obra y la partida salen de la compra**: ya no se adivinan.

## Qué comprueba

- Precio distinto del pactado. Se compara el precio después del descuento, con un margen para redondeos: 0,5 % o 2 céntimos por unidad, lo que sea mayor (parámetro `incoespacio.bill_match_price_tolerance`, en %).
- Facturado a origen mayor que lo medido (el copia y pega de la factura anterior).
- Líneas que no están en la compra («fuera de contrato»).
- Total distinto del de la relación valorada que cita (margen fijo de 1 €, parámetro `incoespacio.bill_match_amount_tolerance`).
- Una relación valorada que ya cobra otra factura, publicada o en borrador (el copia y pega con referencia).

Si una factura que se aprobó sola tiene después un aviso (por ejemplo, llega otra que cobra la misma relación), al volver a comprobarla (al publicarla, al cambiarla) la aprobación se retira y vuelve a esperar al jefe de obra.

Una factura enlazada a la compra de una obra no puede marcarse «no es de obra».

## Aprobación sola

Si la factura está enlazada a su compra y no tiene ningún aviso, **queda aprobada sola** a nombre del jefe de obra que midió («Cuadra con lo medido el 25/11»): su visto bueno fue la medición. Al publicarla, la relación valorada pasa a «Facturada».

Botón **«Buscar compra»** para repetir la búsqueda a mano.

## Permiso «Jefe de obra»

Una sola casilla en *Ajustes → Usuarios* (apartado Proyecto) que incluye los dos permisos de obra: mediciones de proveedores y visto bueno de facturas.

Facturación (permiso «Validar y publicar facturas») puede ver las compras y relaciones valoradas de cada factura para elegir la buena cuando cuadra con varias.
