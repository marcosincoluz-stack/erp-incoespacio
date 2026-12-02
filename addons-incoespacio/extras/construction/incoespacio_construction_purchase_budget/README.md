# Incoespacio: Compras de obra desde el presupuesto

Las compras a proveedores de una obra salen del propio presupuesto (BC3), sin teclearlas a mano.

## Mientras se prepara el presupuesto

- Cada partida tiene dos columnas nuevas: **Proveedor** y **Precio pactado**. El precio sale relleno con el coste objetivo (precio de venta menos el margen objetivo); solo se cambia si con el proveedor se ha pactado otro.
- Si lo contratado en una partida supera su coste objetivo, sale **en rojo**: se pierde margen antes de empezar.
- **Varias empresas en una partida** (dos pintores, o el pintor y la tienda que pone la pintura): botón con el icono de personas al final de la línea. Cada una con su cantidad, unidad y precio. La cantidad sale por defecto con lo que queda de la partida.

## Cuando se confirma la obra

- Botón **«Crear compras»**: una compra (en borrador) por proveedor, con todas sus partidas. Cada línea de compra lleva su partida, así que las facturas que se enlacen a ella van a la partida correcta.
- Se puede repetir: solo crea lo nuevo. Si el proveedor ya tiene una compra en borrador de esa obra, añade las líneas a esa.
- Una vez en una compra, la partida ya no se cambia desde el presupuesto: la compra es el contrato.
- Mientras queden partidas sin proveedor, el presupuesto lo dice y IncoBot avisa al jefe de la obra («Partidas sin proveedor»). Solo para obras confirmadas desde que se instala.
