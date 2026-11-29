# IncoBot: rendimiento con muchos datos

Plan 1 de 3 de las mejoras tras subir IncoBot a main (los otros dos: comparar
entre obras y aviso de desviación). Se hace en la rama `feat-incobot-rendimiento`.

## Por qué

Hoy la demo tiene 4 obras BC3 y unos cientos de líneas: todo va rápido. En
producción habrá decenas de obras, miles de partidas y miles de líneas de
factura. Hay tres sitios que pueden ir lentos:

1. **Lectura campo a campo.** `_rows` lee cada celda con `record.read([campo])`
   (`incoespacio_assistant_ai_data`, `_cell`), para que un campo sin permiso
   salga «sin permiso» sin tumbar la fila. Con 5.000 líneas × 10 campos son
   50.000 lecturas.
2. **Campos calculados recorriendo registros.** Ordenar, filtrar o sumar por un
   dato calculado (margen, desviación, capítulo) lee hasta el «scan» de la
   entrada (3.000 partidas, 5.000 gastos) y compara en Python. Los cálculos de
   márgenes miran certificaciones y compras de toda la obra, y el capítulo
   recorre el presupuesto entero.
3. **Sin límite total de tiempo.** Cada consulta SQL tiene 5 s, pero una
   herramienta puede lanzar miles y una pregunta hasta 8 herramientas. El cron
   contesta en fila: una pregunta lenta retrasa a las demás.

No se toca nada de la seguridad: misma lectura como el usuario, en solo
lectura, con el catálogo y la lista negra. Cada cambio pasa los tests de
permisos (`tests/gold.py` y los de «sin permiso»).

## Objetivo

Con datos del tamaño de producción × 3:

- Cada llamada a una herramienta: **menos de 2 s** (la mayoría, menos de 0,5 s).
- Una pregunta entera, Gemini incluido: **menos de 20 s**.
- Ninguna pregunta deja colgado el cron más de **60 s**.

## Sprint 1 — Medir (sin cambiar código del ERP)

- `scripts/assistant_demo_volume.py`: genera en `demo_asistente` datos de
  volumen con prefijo `VOL-`, para poder borrarlos:
  - 40 obras con presupuesto BC3 (de 50 a 3.000 partidas), con capítulos y
    subcapítulos;
  - de 3 a 10 certificaciones por obra;
  - 5.000 líneas de factura de proveedor (con y sin partida) y 2.000 líneas
    de compra;
  - 1.500 facturas de cliente y 500 contactos.
- `scripts/assistant_bench.py`: lanza sin Gemini las consultas típicas
  (las de la batería, pasadas a llamadas a `consultar`), como un usuario con
  Facturación y otro sin ella. Mide tiempo y número de consultas SQL de cada
  una y saca una tabla.
- Se mide también una pregunta entera con Gemini para cinco preguntas de la
  batería, incluidas dos de «¿por qué?».

**Entregable:** tabla de tiempos de partida, en este documento, con lo que pasa
del objetivo marcado. Si todo cumple, los sprints 2 y 3 se quedan en lo que
la tabla diga que hace falta.

### Resultado (2026-11-29)

Datos: 40 obras `VOL` (13.810 partidas; la grande, 3.000 partidas y 6
certificaciones = 18.000 líneas certificadas), unas 5.000 líneas de factura de
proveedor, 2.000 de compra, 1.500 facturas de cliente con cobros y 515
contactos. Cargarlos tardó 18 minutos.

Herramientas, con caché fría. «Dirección» tiene Facturación; «jefe» es un jefe
de obra sin ella (los errores «sin permiso» son lo correcto):

| Consulta | Dirección | Jefe | SQL | Nota |
|---|---|---|---|---|
| Obras: lista | 0,06 s | 0,05 s | 55 | |
| Obras: por margen | 0,08 s | — | 31 | jefe: sin permiso |
| Partidas de la obra de 3.000 (50 filas) | 0,24 s | 0,22 s | 51 | |
| Partidas de una obra de 800 | 0,13 s | 0,13 s | 29 | |
| **Partidas por desviación (recorre 3.000)** | **4,47 s** | — | 43 | **lento** |
| Partidas por capítulo, sumando coste y desviación | 1,19 s | — | 36 | |
| **Partidas de un capítulo (filtro calculado)** | **4,31 s** | **4,50 s** | 43 | **lento** |
| Misma partida entre obras | 0,65 s | — | 75 | |
| Gastos por proveedor | 0,01 s | — | 10 | |
| Gastos sin partida | 0,05 s | 0,08 s | 19 | |
| Compras por partida | 0,04 s | 0,04 s | 20 | |
| **Certificado por mes de la obra grande** | error | error | 9 | **no contesta**: 18.000 > 5.000 |
| Facturas vencidas por cliente | 0,01 s | 0,01 s | 10 | |
| **Contactos que más nos deben** | error | — | 14 | **no contesta**: 515 > 200 |
| resumen_obra | 0,05 s | 0,06 s | 31–35 | |
| mis_avisos | 0,06 s | 0,01 s | 18–30 | |
| Pestaña Márgenes de la obra de 3.000 | 1,04 s | | 35 | |

Preguntas enteras con Gemini (dirección):

| Pregunta | Tiempo | Coste |
|---|---|---|
| ¿Qué obra tiene más margen? | 1,4 s | 0,0028 € |
| ¿Cuánto llevamos gastado en la obra grande y con qué proveedores? | 2,2 s | 0,0043 € |
| ¿Qué capítulo va peor en la obra grande? | 11,6 s | 0,0099 € |
| ¿Por qué va mal su partida con más desviación? | 7,6 s | 0,0128 € |
| ¿Qué facturas de cliente están vencidas y cuánto suman? | 3,1 s | 0,0081 € |

**Conclusiones:**

1. **El lento es Python, no la base de datos:** como mucho 75 consultas SQL por
   llamada. No hacen falta índices ni guardar la obra de cada línea.
2. **Lo único que pasa del objetivo es recorrer 3.000 partidas** para ordenar o
   filtrar por un dato calculado: unos 4,4 s. Medido aparte, leer esas 3.000
   filas de golpe tarda 1,2 s frente a 4,0 s campo a campo. El sprint 2 lo
   arregla.
3. **Dos preguntas no se pueden contestar, aunque no sea por lentitud:**
   - El certificado por mes de una obra grande: la fecha de la certificación no
     está guardada en la línea y hay que recorrer 18.000.
   - «Quién nos debe más» por contactos: el saldo es calculado y solo se
     recorren 200 contactos. Con «facturas» agrupadas por empresa sí sale.
4. **Preguntas enteras: entre 1,4 y 11,6 s.** Cumplen los 20 s incluso con las
   llamadas lentas.
5. **La pestaña Márgenes** de una obra de 3.000 partidas tarda 1 s: no hace
   falta calcular los márgenes por lotes.
6. **Fuera de IncoBot:** importar y certificar una obra de 3.000 partidas es
   lo que más tarda en la carga, varios minutos. Queda apuntado para mirarlo
   aparte.

**Cambios en los sprints siguientes:** el sprint 2 se hace igual. El sprint 3
se queda en guardar la fecha y el estado de la certificación en cada línea, y
el capítulo (que también usa el plan 2), y en orientar a la IA a «facturas
por empresa» para las deudas. Fuera del sprint 3: márgenes por lotes y guardar
la obra.

## Sprint 2 — Leer de golpe

- `_rows` lee todas las filas y campos de una vez (`found.read(nombres)`), que
  aplica los permisos igual. Solo si da `AccessError` vuelve al campo a campo,
  y solo en los campos que fallan (los que salen «sin permiso»).
- Los nombres de los many2one y las etiquetas de las selecciones se sacan una
  vez por consulta, no por celda.
- Tests: mismo resultado que antes, fila por fila, con y sin Facturación, y el
  número de consultas SQL acotado (`assertQueryCount`) para que no vuelva a
  crecer.

### Resultado (2026-11-29)

- Leer de golpe: recorrer 3.000 partidas pasa de **4,4 s a 1,2 s**.
- Al medirlo salió otra cosa: al calcular un importe, Odoo pedía la moneda
  línea a línea (2.209 consultas en 3.000 partidas). Ahora se carga antes, de
  golpe. Agrupar partidas por capítulo pasa de **1,2 s a 0,8 s** y de 2.245 a
  37 consultas SQL.
- **Ninguna consulta pasa ya de 2 s.** Las que recorren 3.000 partidas se
  quedan en 1,2 s, y las demás por debajo de 0,5 s.
- Mismos resultados que antes, con y sin Facturación: pasan los 70 tests de
  IncoBot IA, incluidos los de «sin permiso», y un test nuevo que comprueba que
  se hacen las mismas consultas SQL para 2 filas que para 20.

## Sprint 3 — Datos calculados más baratos

Según lo que salga en el sprint 1. Lo previsto:

- **Capítulo y subcapítulo guardados** en la línea de presupuesto (`store=True`,
  calculados al importar o al cambiar el BC3). Así se filtra y se agrupa en la
  base de datos, sin recorrer partidas. También lo necesita el plan 2 (comparar
  capítulos entre obras).
- **La obra de cada línea guardada e indexada** (`assistant_project_id` en
  partidas, gastos, compras y certificaciones) si filtrar por obra sale lento.
- **Márgenes por lotes:** que el cálculo de 3.000 partidas lea las
  certificaciones y compras de la obra una vez, no por cada partida. Va en
  `incoespacio_construction_margins_forecast`, sin tocar el módulo de márgenes
  (está en el tope de líneas), y la pestaña Márgenes también lo nota.
- Si un «scan» se queda corto con datos reales, se sube, pero solo si la tabla
  dice que cabe en el tiempo.

### Resultado (2026-11-29)

- **Guardados en la base de datos:**
  - la fecha y el estado de la certificación en cada línea certificada;
  - el capítulo de cada partida, que se recalcula si cambian las secciones
    del presupuesto (hay un test que lo comprueba).
- **«Certificado por mes» de la obra grande** ya contesta: **0,02 s** (antes
  daba error, con 18.000 > 5.000).
- **Partidas de un capítulo:** **0,10 s** (antes 1,2 s), porque se filtra en
  la base de datos.
- **«Contactos que más nos deben»** ya contesta: **0,07 s**. Se pueden recorrer
  hasta 2.000 contactos, porque el saldo sale de una sola consulta para
  todos, y la ayuda le indica a la IA que «facturas por empresa» también sirve.
- Filtrar un texto con «=» ya no distingue mayúsculas, ni para el capítulo ni
  para ningún otro texto.
- Actualizar el módulo en la demo (14.000 partidas, 25.000 líneas certificadas)
  tardó 21 s. Cambiar el nombre de una partida o de un capítulo en la obra de
  3.000 partidas tarda menos de 0,1 s.
- Pasan los 71 tests de IncoBot IA.

## Sprint 4 — Límites y vigilancia

- **Tiempo total por herramienta** (10 s) y **por pregunta** (60 s). Al pasarse,
  la IA recibe «la consulta es demasiado grande: filtra más (por obra, fecha…)»
  y lo dice, en vez de quedarse colgada.
- **El cron, de una en una:** contesta como mucho lo que quepa en 2 minutos y
  vuelve a lanzarse para el resto, así una pregunta lenta no bloquea las otras.
- **Duración guardada** en cada pregunta (total y la herramienta más lenta),
  visible en la lista de preguntas de IncoBot (solo administradores), con
  filtro «Lentas (> 15 s)». Así vemos en producción si algo empeora, sin
  esperar a que se quejen.

### Resultado (2026-11-29)

Módulo nuevo `incoespacio_assistant_ai_limits`: se instala solo con el de
valoraciones y va añadido a la lista de `docs/asistente-produccion.md`.

- **Pregunta:** pasados 60 s, Gemini ya no puede pedir más consultas y
  contesta con lo que tiene. Cada llamada a Gemini espera como mucho 30 s
  (antes, 60).
- **Herramienta:** no se puede cortar a mitad sin riesgo, así que la protegen
  los topes de lo que se recorre (3.000–5.000 líneas, que ya caben en 1,3 s),
  y cada consulta SQL tiene un máximo de 5 s.
- **Cron:** guarda cada respuesta en cuanto la tiene y, si lleva más de 90 s,
  deja el resto para otra vuelta. Además arregla un riesgo que no estaba en el
  plan: en producción Odoo corta un proceso que gasta más de 60 s de CPU
  (`limit_time_cpu`). Antes se perdía todo lo contestado en esa vuelta y la
  misma pregunta lo volvía a tumbar en la siguiente.
- **Vigilancia:** cada pregunta guarda su tiempo total y la consulta más lenta.
  En «Preguntas a la IA» hay columna de tiempo y el filtro «Lentas (más de
  15 s)».
- 3 tests nuevos; pasan los 74 de IncoBot IA.

## Sprint 5 — Cerrar

- Repetir la tabla del sprint 1 con los mismos datos: antes y después.
- Batería completa con Gemini (26 preguntas): mismas respuestas, sin fallos
  nuevos.
- CI completa, lint y tope de líneas. Los datos `VOL-` se borran de la demo
  con el mismo script (`--borrar`).
- Actualizar `docs/asistente-produccion.md` con los límites nuevos.

### Resultado (2026-11-29)

Mismos datos de volumen que en el sprint 1, antes y después:

| Consulta | Antes | Después |
|---|---|---|
| Partidas por desviación (recorre 3.000) | 4,47 s | **1,23 s** |
| Partidas de un capítulo | 4,31 s | **0,10 s** |
| Partidas por capítulo, sumando coste y desviación | 1,19 s | **0,74 s** |
| Partidas de la obra de 3.000 (50 filas) | 0,24 s | **0,15 s** |
| Certificado por mes de la obra grande | error | **0,03 s** |
| Contactos que más nos deben | error | **0,07 s** |
| El resto | ≤ 0,65 s | ≤ 0,43 s |
| Llamadas de más de 2 s | 3 | **0** |

Preguntas enteras con Gemini: entre **2,4 y 5,9 s** (antes, entre 1,4 y 11,6 s).

- **Batería (26 preguntas, sin los datos de volumen):** 25/26 y 24/26 en dos
  pasadas. Ninguna pregunta falla en las dos: es variación de Gemini, no de
  estos cambios. Lo que se ha visto:
  - Una vez llamó a una herramienta que no existe. Ahora el error le dice
    cuáles hay, para que se corrija sola.
  - Una vez buscó la obra por el número de presupuesto.
  - Una vez ordenó al revés («la más cara»).
  - Una vez dijo «el capítulo que va peor» mirando el coste. Ahora la ayuda de
    partidas dice que eso se mide por desviación o margen.
- **CI completa:** 352 tests, 0 fallos. Lint y tope de líneas en verde.
- **Datos `VOL` borrados de la demo** con `VOL_BORRAR=1`: 40 obras, 2.016
  facturas, 215 pedidos, 525 cobros y 500 contactos, que se archivan.
- **`docs/asistente-produccion.md`** incluye el módulo nuevo en la lista de
  instalación.

**Pendiente, fuera de este plan:** que la batería salga 26/26 de forma estable,
sin variación entre pasadas. Para eso habría que repetir cada pregunta varias
veces y afinar las instrucciones de lo que más falle.

## Riesgos

- **Leer de golpe y los permisos:** un campo calculado puede dar `AccessError`
  solo en algunas filas. Por eso la vuelta al campo a campo es por campo y se
  prueba con usuarios sin Facturación.
- **Guardar el capítulo:** al cambiar las secciones del presupuesto hay que
  recalcularlo. Lo cubren las dependencias del campo y un test que reordena
  capítulos.
- **Datos de volumen en la demo:** van con prefijo y se borran. Nunca se
  generan en producción.

## Fuera de este plan

- Caché de respuestas: los datos cambian y la regla es consultar siempre.
- Cambiar de modelo de Gemini por velocidad: ya se elige en Ajustes.
