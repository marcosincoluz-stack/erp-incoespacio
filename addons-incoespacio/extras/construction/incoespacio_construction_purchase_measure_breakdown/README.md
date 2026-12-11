# Incoespacio: Medir por zonas en el móvil

En la pantalla «Medir hoy», cada partida se puede medir por zonas en vez de con un solo número.

- **Medir por zonas** abre el desglose de la partida: zonas en texto libre («Planta baja – Salón») y, dentro, una línea por tabique o paño, cada una con su nota.
- Cada línea vale **Uds × Largo × Ancho × Alto × % hecho**. Las casillas vacías no cuentan, como en Presto. Una línea con solo el % es ese % de lo contratado.
- Las casillas dependen de la unidad: m² y m³ todas, metros Uds y largo, el resto Uds. Siempre se pide el %. La unidad se reconoce por el nombre, porque el BC3 mete los m² en la categoría de longitud.
- El desglose es a origen y se queda para el mes siguiente. El total de la partida lo calcula el servidor al guardar, no el móvil.
- Cada medición guarda una foto de su desglose (campo «Desglose» en el historial), porque las mediciones no se cambian.
- Si solo se tocan zonas o notas, se guarda sin medir ni enviar nada.

Pasa a la certificación al cliente con `incoespacio_construction_certification_measure_breakdown`.
