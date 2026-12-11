# Incoespacio: Medir por zonas en el móvil

En la pantalla «Medir hoy», cada partida se puede medir por zonas en vez de con un solo número.

- **Medir por zonas** abre el desglose de la partida: zonas en texto libre («Planta baja – Salón») y, dentro, una línea por tabique o paño, cada una con su nota.
- Cada línea vale **Uds × Largo × Ancho × Alto × % hecho**. Las casillas vacías no cuentan, como en Presto. Una línea con solo el % es ese % de lo contratado.
- Todas las partidas tienen las mismas casillas (Uds, Largo, Ancho, Alto y %): el BC3 trae como «Unidades» partidas que se miden en metros. En una de unidades basta con poner las Uds.
- El desglose es a origen y se queda para el mes siguiente. El total de la partida lo calcula el servidor al guardar, no el móvil.
- Cada medición guarda una foto de su desglose (campo «Desglose» en el historial), porque las mediciones no se cambian.
- Si solo se tocan zonas o notas, se guarda sin medir ni enviar nada.

Pasa a la certificación al cliente con `incoespacio_construction_certification_measure_breakdown`.
- El desglose se guarda solo en el servidor (`measure_app_save_breakdown`) poco después de dejar de escribir y al salir de la pantalla. No mide ni envía nada: eso sigue siendo «Enviar».
