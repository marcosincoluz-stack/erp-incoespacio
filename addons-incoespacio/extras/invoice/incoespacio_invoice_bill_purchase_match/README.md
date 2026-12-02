# Incoespacio: Factura de proveedor enlazada a su compra

Cuando llega una factura de proveedor, el ERP busca solo a qué compra (y por tanto a qué obra y partidas) corresponde, y la compara con lo medido.

## Cómo encuentra la compra

1. **La referencia escrita en la factura:** la de la relación valorada (`RV/2026/0001`, también escrita «RV-2026-0001») o el número de la compra.
2. **Lo medido sin facturar:** la compra del proveedor donde hay algo medido aún sin facturar que cuadra con las líneas (mismo precio, cantidad dentro de lo medido, concepto parecido). Como el proveedor manda una factura por obra y se mide antes, casi siempre cuadra una sola.
3. Si cuadran varias, desempata el nombre de la obra escrito en la factura. Si sigue habiendo duda, **facturación elige** la compra en «Compra de la factura» entre las que cuadran.
4. Si no cuadra con nada medido, la factura se queda esperando el visto bueno con el aviso «No hay nada medido sin facturar a este proveedor que cuadre con esta factura». Es justo la factura que hay que mirar.

Al enlazarla, **la obra y la partida salen de la compra**: ya no se adivinan.

## Qué comprueba

- Precio distinto del pactado.
- Facturado a origen mayor que lo medido (el copia y pega de la factura anterior).
- Líneas que no están en la compra («fuera de contrato»).
- Total distinto del de la relación valorada que cita.

## Aprobación sola

Si la factura está enlazada a su compra y no tiene ningún aviso, **queda aprobada sola** a nombre del jefe de obra que midió («Cuadra con lo medido el 25/11»): su visto bueno fue la medición. Al publicarla, la relación valorada pasa a «Facturada».

Botón **«Buscar compra»** para repetir la búsqueda a mano.

## Permiso «Jefe de obra»

Una sola casilla en *Ajustes → Usuarios* (apartado Proyecto) que incluye los dos permisos de obra: mediciones de proveedores y visto bueno de facturas.
