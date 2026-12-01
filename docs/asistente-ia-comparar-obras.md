# IncoBot: comparar entre obras

Plan 2 de 3 de las mejoras tras subir IncoBot a main (el 1, rendimiento, está
hecho: `docs/asistente-ia-rendimiento.md`; el 3 es el aviso de desviación). Se
hace en la rama `feat-incobot-comparar`.

## Qué queremos poder preguntar

- «¿En qué obras nos desviamos más en albañilería?»
- «¿La climatización suele salirnos cara?», «¿qué capítulos se nos desvían
  siempre?»
- «¿Qué proveedor nos sale más caro en pavimento?», «¿a cuánto pagamos el
  m² de alicatado en cada obra?»
- «¿Esta obra va mejor o peor que las parecidas?»
- «¿Qué margen sacamos de media en las reformas de local?»

Son preguntas para decidir: a quién comprar, qué partidas presupuestar más
caras y en qué obras fijarse antes.

## El problema real no es técnico

Cada obra trae su propio BC3, con sus códigos y sus nombres. En las 14 obras de
la demo ya se ve:

- «CLIMATIZACION», «CLIMA Y EXTRACCION» y «CLIMATIZACION DE SALA» son lo mismo.
- «SUELOS» y «PAVIMENTOS» son lo mismo.
- «CARPINTERIA Y PINTURA» mezcla dos especialidades.
- Los códigos no sirven para comparar: el capítulo 02 de una obra es albañilería
  y en otra es demoliciones.

Hoy la IA solo puede comparar filtrando por un texto («contiene alban»): se le
escapan los nombres distintos y mezcla lo que no toca. Y para comparar precios
de proveedor hace falta el mismo material y la misma unidad: 30 €/m² y 30 €/ud
no se comparan.

## Lo que ya hay

- `partidas` se puede filtrar por código o descripción en todas las obras, y
  el capítulo ya está guardado en la base de datos (plan 1).
- `gastos` tiene proveedor, partida, cantidad y precio de cada línea de
  factura.
- `obras` tiene presupuesto, certificado, coste y margen, pero no el margen en
  %, la desviación ni el avance.
- Agrupar y sumar, también datos calculados, recorriendo hasta 3.000 partidas
  en 1,2 s.

## Seguridad

No cambia: todo pasa por el catálogo, en solo lectura y con los permisos de
quien pregunta. Los costes, márgenes, desviaciones y precios de proveedor solo
los ve quien tiene Facturación, también agregados (una media de precios de
proveedor es un precio de proveedor). Cada campo nuevo lleva su test de «sin
permiso».

## Sprint 1 — Datos de prueba y preguntas

- **Datos:** un script de obras para comparar (ver resultado), con
  unas 12 obras pequeñas que repitan especialidades con
  nombres distintos (los de arriba) y con diferencias preparadas a propósito:
  - albañilería que se desvía en 3 obras de las 4 que la tienen;
  - un proveedor de pavimento un 25 % más caro que otro por m²;
  - climatización bien en locales y mal en viviendas;
  - una obra «parecida» a otra que va claramente peor.
- **Batería:** 8 preguntas de comparar en `scripts/assistant_eval.py`, con la
  respuesta esperada calculada en el propio script, como las de «¿por qué?».
- **Punto de partida:** pasar la batería con lo que hay hoy y apuntar qué
  contesta mal y por qué.

### Resultado (2026-11-29)

- **Datos:** `scripts/assistant_demo_compare.py` (prefijo `CMP-`; se borran con
  `CMP_BORRAR=1`), en un script propio en vez de un modo del de volumen, porque
  aquí importan los nombres y los escenarios, no el tamaño. Son 12 obras
  (6 locales y 6 viviendas) con los escenarios de arriba, más un capítulo de
  hostelería que no es de ninguna familia y uno mixto de carpintería y
  pintura. Se comprueba al cargar: Luna y Sol tienen el mismo certificado
  (9.027 €), pero Luna se desvía −1.884 € y Sol +507 €.
- **Batería:** 8 preguntas de comparar en `scripts/assistant_eval.py`
  (`EVAL_SOLO=comparar` para pasar solo esas).
- **Punto de partida: 3/8 y 2/8** en dos pasadas. Solo salen bien las que no
  necesitan familias: Luna frente a Sol y el margen total de los locales.

| Pregunta | Qué pasa hoy |
|---|---|
| Obras que más se desvían en albañilería | No encuentra la albañilería de todas las obras; mira otras |
| Climatización: ¿peor en viviendas o en locales? | «No lo puedo consultar» o se queda sin consultas |
| Proveedor de pavimento más caro por m² | Una vez bien, tras 7 consultas; otra se queda sin consultas |
| Precio medio del m² por proveedor | «No lo puedo consultar» |
| Especialidad que se desvía casi siempre | «No lo puedo consultar» |
| ¿Cuántas obras tienen climatización? | «Ninguna» (son 12) |

**Por qué falla:** los errores que recibe la IA son casi siempre «para consultar
partidas filtra por obra, presupuesto, código o descripción» (y lo mismo en
gastos). No hay forma de pedir «todas las partidas de climatización»: el
filtro por familia que añade el sprint 2 es justo lo que falta. Además, le
cuesta gastar 7 u 8 consultas en una pregunta de comparar, a unos 0,01–0,02 €
cada una, cuando debería bastar con una agrupada.

## Sprint 2 — Familias de capítulo

La pieza clave: una lista cerrada de **familias** (demoliciones, albañilería,
pavimentos, alicatados, carpintería, pintura, fontanería, electricidad,
climatización, falsos techos, cubiertas, estructura, seguridad y salud,
varios…), cada una con sus **palabras clave**.

La lista de partida no tiene por qué estar completa: lo que no encaje lo
clasifica Gemini, y si hace falta crea una familia nueva.

- **Modelos nuevos:**
  - `assistant.chapter.family`: nombre, palabras clave, orden y origen
    (de partida, creada por la IA o creada a mano), más la marca «nueva, por
    revisar».
  - `assistant.chapter.mapping`: cada nombre de capítulo distinto que ha
    salido, con su familia y de dónde viene (palabra clave, IA o corregido a
    mano).
- **Cómo se elige la familia de un capítulo, en este orden:**
  1. **Ya clasificado:** si ese nombre de capítulo ya salió antes, la misma
     familia. Lo que corrige un administrador manda siempre.
  2. **Palabras clave:** gratis, siempre da lo mismo y cubre la mayoría.
  3. **Gemini:** si no encaja en ninguna, se le pasa solo el nombre del
     capítulo, unas descripciones de sus partidas (sin precios, clientes ni
     importes) y la lista de familias. Responde una familia que ya existe, o
     una nueva. **Las nuevas se usan ya**, marcadas «nueva, por revisar».
     Se pregunta una vez por cada nombre de capítulo distinto: unos 0,001 €
     por BC3 importado.
- **Cuándo:** al importar un BC3 o crear capítulos, un cron clasifica en
  segundo plano los nombres que aún no tienen familia. Así la importación no
  espera a Gemini. Si Gemini falla o está apagado, el capítulo se queda «sin
  familia» y se reintenta en la siguiente vuelta.
- **Seguridad:** es una llamada aparte y acotada, no las herramientas de
  IncoBot. Gemini solo devuelve un nombre de familia, y el código lo comprueba:
  tiene que ser una familia que exista, o un nombre nuevo corto (hasta 40
  caracteres, solo letras, espacios y guiones). Lo único que se escribe es la
  familia: nunca facturas, obras ni importes.
- Cada partida guarda su **familia** (guardada, para filtrar y agrupar en la
  base de datos): la de su capítulo o, si no la tiene, la de su subcapítulo.
  Un capítulo con dos especialidades («CARPINTERIA Y PINTURA») toma la familia
  de cada partida por su descripción, con las mismas palabras clave.
- Entra en el catálogo de `partidas` como `familia`, para filtrar y agrupar.
- **Dónde se revisa (IncoBot → Configuración, solo administradores):**
  - **Familias de capítulo:** la lista, con su número de partidas y el filtro
    «Nuevas, por revisar». Se pueden renombrar, juntar dos en una (las
    partidas de una pasan a la otra), editar sus palabras clave y quitar la
    marca de «por revisar».
  - **Capítulos clasificados:** cada nombre de capítulo con su familia y de
    dónde viene (palabra clave, IA o a mano). Se corrige cambiando la familia,
    y la corrección se queda para siempre.
  - **Partidas sin familia:** lo que aún no se ha podido clasificar.
- Tests: nombres distintos que acaban en la misma familia; un capítulo mixto;
  Gemini (simulado) que elige una familia existente, que crea una nueva y que
  devuelve algo raro (se rechaza); una corrección a mano que manda; y que se
  recalcula al editar las palabras clave.

### Resultado (2026-11-29)

Módulo nuevo `incoespacio_assistant_ai_construction_family`, añadido a la lista
de `docs/asistente-produccion.md`, con 14 familias de partida.

- **En la demo:** se clasifican las 226 partidas de las 26 obras en 5 s.
  - 25 nombres de capítulo distintos por palabra clave.
  - 7 por Gemini. Por ejemplo, «ACTUACIONES PREVIAS» y «ADECUACION PREVIA» van
    a Demoliciones, e «INSTALACIONES DE HOSTELERIA» crea la familia nueva
    **Hostelería**, marcada por revisar.
  - Los mixtos («CARPINTERIA Y PINTURA», «PARTICIONES Y TECHOS»), partida a
    partida por su descripción.
  - Ninguna partida queda sin familia.
- **Ajustes tras verlo con datos:**
  - Gemini decía «varias» para hostelería en vez de crear la familia: ahora
    «varias» es solo para mezclas de especialidades que ya existen.
  - Las partidas sin capítulo ya no se le preguntan: van por su descripción.
  - Palabras clave: «partición» para albañilería y «mampara» para carpintería.
    Se quita «laminado» de pavimentos, porque una mampara de vidrio laminado
    caía ahí.
- **Revisar:** IncoBot → Configuración → Familias de capítulo (filtro
  «Nuevas, por revisar» y botón «Juntar con otra»), Capítulos clasificados y
  Partidas sin familia. Solo administradores.
- **Coste de Gemini:** una llamada por nombre de capítulo nuevo, unos 0,0003 €
  cada una. No cuenta en la lista de preguntas, pero respeta el interruptor,
  la IA activada y el gasto máximo del mes.
- **Batería de comparar: 5/8 en las dos pasadas** (antes 3/8 y 2/8). Ya salen:
  cuántas obras tienen climatización (antes decía «ninguna»), en qué obras se
  desvía más la albañilería y si la climatización va peor en viviendas o en
  locales. Siguen fallando las de precios de proveedor (sprint 4) y «qué
  especialidad se desvía en casi todas las obras», que necesita agrupar por
  familia y obra a la vez (sprint 3).
- 8 tests nuevos: nombres distintos en la misma familia, capítulo mixto,
  Gemini simulado (elige una existente, crea una nueva, respuesta rara
  rechazada, IA apagada), corrección a mano, juntar familias y consulta por
  familia entre obras.

## Sprint 3 — Comparar obras

- **`obras`**, campos nuevos: objetivo, desviación, margen en %, desviación en
  % sobre lo ejecutado y avance. Los de coste, con Facturación.
- **Partidas por familia y obra:** agrupar `partidas` por `obra` filtrando por
  `familia` y sumando desviación y objetivo ejecutado. Como recorre partidas de
  muchas obras, se sube el «scan» de `partidas` al agrupar si la medida lo
  permite: con el plan 1, unas 6.000 partidas caben en unos 2,5 s.
- **Porcentajes calculados aquí, no por la IA:** al agrupar, si se suman
  desviación y objetivo ejecutado, cada grupo trae además la desviación en %.
  Así no tiene que dividir ella y no se equivoca.
- **Ayuda de comparar** en el catálogo: comparar en %, no en euros (una obra
  grande siempre tiene más euros); decir con cuántas obras compara («en 3 de 4
  obras»); con menos de 3 obras, avisar de que es poco para sacar una regla.

### Resultado (2026-11-29)

- **`obras`, campos nuevos:** avance, objetivo, objetivo ejecutado, desviación,
  desviación en % y margen en %. Los de coste, solo con Facturación (hay un
  test con un jefe de obra sin ella).
- **Agrupar por dos campos** («familia,obra»), solo recorriendo partidas, en
  `incoespacio_assistant_ai_catalog_calc`: todos los pares en orden, hasta 150.
- **Porcentajes y cocientes calculados por el código**, con `ratios` en la
  entrada del catálogo. En partidas, `desviacion_pct` = desviación ÷ objetivo
  ejecutado × 100. Si la IA suma la desviación, el código suma también el
  objetivo ejecutado y añade el %. Sale vacío si no hay objetivo ejecutado. Sirve
  igual para el precio medio del sprint 4.
- **Agrupar por un campo obligatorio también vale** como filtro: «por familia»
  en todas las obras ya no pide filtrar por obra. Al agrupar se recorren hasta
  6.000 partidas (`group_scan`).
- **Pautas de comparar en la ayuda de partidas:** comparar en %, decir en
  cuántas obras de cuántas pasa, y avisar si son menos de 3.
- **Batería de comparar: 7/8 en las dos pasadas** (antes 5/8). Ya sale «qué
  especialidad se desvía en casi todas las obras». Falla, alternando, una de
  las dos de precio de proveedor (sprint 4): se queda sin consultas buscando
  cómo sacar el precio por m².
- Pasan los 83 tests de IncoBot IA, con 1 test nuevo en obras y una prueba más en
  el de familias.

## Sprint 4 — Precios de proveedor

- **`gastos`**, campos nuevos: unidad, código y familia de la partida.
- **Precio medio al agrupar:** si se suman importe y cantidad, cada grupo trae
  el precio medio ponderado (importe ÷ cantidad), calculado aquí.
- **Ayuda:** comparar precios solo con la misma familia y la misma unidad, y
  decir de cuántas facturas sale cada precio.
- Lo mismo en `compras_partidas`, para comparar lo pedido además de lo
  facturado.

### Resultado (2026-11-29)

- **`gastos` y `compras_partidas`, campos nuevos:** unidad, código (en gastos)
  y familia. `cantidad` pasa a llamarse `unidades`, porque chocaba con el
  «cantidad» de cada grupo (el número de líneas) y al agrupar se mezclaban los
  dos.
- **La unidad es la de la partida (la del BC3)**, no la de la línea de factura.
  Al probarlo se vio que la de la factura es la del producto genérico
  («Unidades»): filtrar por m² no encontraba nada, y sin filtro se mezclaban
  el pavimento (m²) y el rodapié (m).
- **Precio medio calculado por el código:** al agrupar sumando importe, el
  código suma también las unidades y cada grupo trae `precio_medio` = importe
  ÷ unidades (con los mismos `ratios` del sprint 3). Solo con Facturación.
- **Pautas:** comparar solo la misma unidad y la misma partida, concepto o
  familia, y decir de cuántas líneas sale cada precio. En las de familia:
  «casi siempre» se mide en proporción (obras con sobrecoste ÷ obras con esa
  familia), no en número de obras.
- **Respuesta típica:** «Pavimentos Norte, 42,00 €/m² (3 líneas), frente a
  Pavimentos Sur, 33,60 €/m² (4 líneas)», en 1 o 2 consultas.
- **Batería de comparar:** 7/8, 8/8, 7/8, 5/8, 7/8 y 6/8 en las pasadas de este
  sprint. Cada pregunta sale bien en la mayoría, pero siempre falla alguna, y
  no siempre la misma: es la variación de Gemini que ya vimos en el plan 1.
  Una de las «fallidas» estaba bien contestada («Sol va mejor que Luna»),
  porque la batería exigía la palabra «peor». Ahora comprueba la cifra.
- **Tope de líneas:** el módulo de obras de IncoBot pasó de 500. Los campos de
  obras comparables del sprint 3 (avance, desviación, % de margen y de
  desviación) se pasan al módulo de familias, que es el de comparar.
- 2 tests nuevos (precio medio por proveedor y familia, obras en % solo con
  Facturación); pasan los 85 de IncoBot IA.

## Sprint 5 — Cerrar

- Batería completa: las 26 de siempre y las 8 nuevas de comparar. Dos pasadas,
  porque Gemini varía entre pasadas (lo vimos en el plan 1).
- Medir con los datos de volumen del plan 1, ninguna llamada por encima de 2 s.
- CI completa, lint y tope de líneas. Borrar los datos de prueba.
- Actualizar la wiki o los documentos de IncoBot con ejemplos de preguntas de
  comparar.

### Resultado (2026-11-29)

**Batería completa (26 de siempre + 8 de comparar = 34):** 32, 31, 32 y 32 en
cuatro pasadas. Ninguna pregunta falla siempre: lo que falla cambia de una
pasada a otra (variación de Gemini). Al revisarlo se arreglaron también:

- **Dos comprobaciones de la batería** que las obras de prueba hacían falsas:
  «cuánto nos debe [DEMO] Cliente obras» sumaba lo pendiente de todos los
  clientes, y «facturas vencidas» exigía nombrar las 33. Ahora comprueba el
  número.
- **Ordenar sin decir el sentido:** los números van ahora de mayor a menor
  («la más cara», «el que más debe»). Antes iban de menor a mayor y «la factura
  más cara de noviembre» salía la más barata. Las fechas siguen de la más
  reciente a la más antigua.

**Con los datos de volumen del plan 1 (66 obras, 14.036 partidas):**

| Consulta | Tiempo |
|---|---|
| Una familia en todas las obras, por obra (2.093 partidas) | 0,97 s |
| Precios de proveedor de una familia | 0,03 s |
| **Familia × obra en toda la empresa (14.036 partidas)** | **3,8 s** |
| **Obras ordenadas por % de desviación** | **3,7 s** |
| Lista de obras, también por margen | 0,05 s |

- **Listar obras se había puesto lento** (de 0,06 a 1,6–3,7 s): sin pedir campos
  concretos, se calculaban también los de comparar en las 66 obras. Ahora cada
  entrada puede tener campos `default`, y los de comparar solo se calculan si
  se piden. Hay un test que lo comprueba.
- **Las dos de 3,7–3,8 s se aceptan:** son análisis de toda la empresa, se harán
  pocas veces y caben de sobra en el tope de 60 s por pregunta. Para que la
  primera conteste, al agrupar se recorren hasta 15.000 partidas (antes,
  6.000) y se devuelven hasta 300 pares familia × obra.
- La clasificación de las 14.000 partidas nuevas por familia la hizo sola el
  cron mientras se cargaban los datos.

**CI completa:** 363 tests, 0 fallos, también después de los últimos ajustes.
Datos `VOL` borrados de la demo. Las 12 obras `CMP` se quedan para
probar las preguntas de comparar; se borran con `CMP_BORRAR=1`.

**Wiki:** página nueva `docs/wiki/incobot/comparar-obras.md`, con qué se le
puede preguntar a IncoBot y cómo se revisan las familias. IncoBot la usa al
contestar «¿cómo se hace…?».

## Decisiones (2026-11-29)

1. **La lista de familias:** la de arriba es solo para empezar. Lo que no
   encaje lo clasifica Gemini, que puede crear familias nuevas.
2. **Las familias nuevas de Gemini se usan ya**, marcadas «nueva, por
   revisar», sin esperar a que nadie las apruebe.
3. **Revisar y corregir:** solo administradores, en IncoBot → Configuración.

## Riesgos

- **Familias mal puestas:** si una partida cae en la familia equivocada, las
  comparaciones engañan. Por eso existen las listas de «nuevas, por revisar»,
  de capítulos clasificados y de «sin familia», las correcciones a mano mandan
  siempre, y la IA dice con cuántas obras compara.
- **Gemini crea demasiadas familias** (una por cada nombre raro): en la
  pregunta se le pide que prefiera una existente, y un administrador puede
  juntar dos en una con un botón.
- **Pocos datos:** al principio habrá pocas obras con costes imputados. La IA
  tiene que decir que es poco para sacar conclusiones, no inventar tendencias.
- **Tope de líneas:** los cambios de agrupar van en
  `incoespacio_assistant_ai_catalog_calc` (158 líneas), porque
  `incoespacio_assistant_ai_catalog` está casi en el tope. Las familias van en
  un módulo propio.

## Fuera de este plan

- Comparar con precios de mercado o bases de precios externas.
- Agrupar obras por tipo (local, vivienda, oficina) de forma automática: de
  momento la IA filtra por el nombre de la obra o del cliente.
