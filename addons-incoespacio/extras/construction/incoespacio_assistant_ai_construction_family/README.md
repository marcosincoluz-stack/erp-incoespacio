# Incoespacio: Asistente con IA, familias de capítulo

Para comparar obras entre sí (docs/asistente-ia-comparar-obras.md, sprint 2). Cada BC3 llama distinto a sus capítulos («Climatización», «Clima y extracción»): cada partida guarda su **familia** (la especialidad), y IncoBot filtra y agrupa por ella.

**Cómo se elige la familia de un capítulo**, una vez por nombre distinto, en un cron:

1. Si ya está en **Capítulos clasificados**, esa. Lo corregido a mano manda siempre.
2. Las **palabras clave** de cada familia.
3. Si no encaja en ninguna, **Gemini**: recibe solo el nombre del capítulo, sus subcapítulos y unas descripciones de partida (nunca precios ni clientes) y contesta una familia que existe, una nueva o «varias». Lo que contesta se comprueba: una familia que exista o un nombre nuevo corto, solo letras. Las nuevas se usan ya, marcadas «nueva, por revisar». Si IncoBot o la IA están apagados, o se ha llegado al gasto del mes, se espera a la siguiente vuelta.

Un capítulo con varias especialidades («Carpintería y pintura») clasifica cada partida por su subcapítulo o su descripción.

**Dónde se revisa** (IncoBot → Configuración, administradores): Familias de capítulo (filtro «Nuevas, por revisar», botón «Juntar con otra»), Capítulos clasificados (cambiar la familia la deja corregida a mano) y Partidas sin familia.
