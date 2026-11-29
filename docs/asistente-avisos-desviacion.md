# IncoBot: aviso de obra que se desvía

Plan 3 de 3 de las mejoras tras subir IncoBot a main. Los otros dos están
hechos: rendimiento (`docs/asistente-ia-rendimiento.md`) y comparar entre obras
(`docs/asistente-ia-comparar-obras.md`). Se hace en la rama
`feat-incobot-aviso-desviacion`.

## Qué queremos

Que IncoBot avise **cuando una obra empieza a desviarse, antes de que sea
tarde**, igual que ya avisa de las certificaciones sin facturar o de las
facturas sin obra: en el chat, en el resumen de «Buenos días», tachado cuando
se arregla, y con «¿por qué?» que la IA ya sabe contestar.

Hoy eso solo se ve si alguien abre la pestaña Márgenes de cada obra.

## Lo que ya hay

- **Avisos por reglas** (`incoespacio_assistant`): cada tipo de aviso tiene un
  colector, días de margen, roles que lo reciben y «también al responsable del
  registro». Los recibe solo quien puede abrir el registro. Se tachan solos
  cuando dejan de cumplirse, también al momento de guardar (ganchos de
  `incoespacio_assistant_done` y `incoespacio_assistant_construction`).
- **Datos de la desviación**, por partida y por obra (pestaña Márgenes):
  objetivo ejecutado, coste, desviación, coste adelantado sin avance y
  previsión de coste y margen a fin de obra.
- **La IA explica el porqué** de una obra o partida (plan de márgenes) y
  compara con otras obras (plan 2).

## Decisiones (2026-11-29: las tres propuestas, aceptadas)

### 1. ¿Avisa por obra o por partida?

**Propuesta: un aviso por obra**, que en su texto nombra sus 3 peores partidas.
Uno por partida inundaría el chat: una obra que va mal suele tener 10 o 20
partidas desviadas a la vez.

> Obra Vivienda Mayor · se desvía −2.169 € (−32 %) · peores: Pavimento
> porcelánico −730 €, Lijado y barnizado −1.450 € sin avance…

### 2. ¿Cuándo avisa?

**Propuesta: cuando se cumpla cualquiera de estas dos**, y con umbrales que se
pueden cambiar en IncoBot → Configuración → Tipos de aviso:

- **Se está desviando:** la desviación de lo ya ejecutado pasa del −10 % y de
  1.000 €, con al menos un 20 % de avance (antes hay pocos datos y saltaría por
  nada).
- **Va a perder dinero:** el margen previsto a fin de obra es negativo, aunque
  hoy todavía gane. Es el aviso «antes de que sea tarde».

Se tacha solo cuando la obra vuelve a estar por debajo de los umbrales (al
contabilizar facturas, certificar o cambiar el presupuesto) y vuelve a salir
si empeora otra vez.

### 3. ¿A quién?

- **Con cifras:** al jefe de obra de cada obra y a quien tenga el rol que se
  elija (dirección, administración). El jefe de obra **tendrá Facturación**,
  porque sube las facturas de proveedor, así que recibe el aviso completo.
- **Red de seguridad:** si alguien que lo recibe no tiene Facturación, le
  llega sin importes («la obra Vivienda Mayor se está desviando en Pavimento
  porcelánico y Lijado y barnizado; habla con administración»). Nunca le llega
  una cifra que no vería en pantalla.

## Sprints

### Sprint 1 — Calibrar con datos

- Con las obras de prueba (`MARG-` y `CMP-`) y las de volumen del plan 1,
  calcular qué obras avisarían con los umbrales propuestos y cuántas con
  umbrales más estrictos o más laxos. Una tabla para que decidas antes de
  programar: avisar de 2 obras de 20 sirve; avisar de 15 de 20, no.

### Resultado (2026-11-29)

`scripts/assistant_deviation_calibrate.py` (solo lee), con las 26 obras en
marcha de la demo:

| Umbrales | Obras que avisan |
|---|---|
| Estricto: desvío ≤ −15 %, ≥ 2.000 €, avance ≥ 30 %, o pérdida prevista | 4 de 26 |
| **Propuesto: ≤ −10 %, ≥ 1.000 €, avance ≥ 20 %, o pérdida prevista** | **4 de 26** |
| Laxo: ≤ −5 %, ≥ 500 €, avance ≥ 10 %, o pérdida prevista | 5 de 26 |

Avisan Local Calle Luna (−26 %), Vivienda Olivo (−26 %), Oficina diáfana
(−18 %, −3.246 €) y Vivienda Mayor. Esta última solo va −15 % hoy, pero **va a
perder 1.776 €** a fin de obra: es justo el aviso «antes de que sea tarde». Tres
de las cuatro van a perder dinero.

- **El propuesto avisa de 4 de 26 (15 %):** pocas, y todas las que van mal de
  verdad. Se queda como valor por defecto.
- **Lo que se queda fuera:** Vivienda Rosales va −15 % pero solo −887 €, por
  debajo de los 1.000 €. En la demo las obras son pequeñas (unos 7.000 €). Con
  obras de verdad, más grandes, 1.000 € es poco. Los euros mínimos se pueden
  cambiar en Configuración si hace falta.
- **12 obras de la demo no tienen coste objetivo** (desviación 0): con ellas
  solo puede saltar el de «va a perder dinero».

### Sprint 2 — El tipo de aviso

- Tipo «Obra que se desvía» en `incoespacio_assistant_construction`, con su
  colector. Usa los mismos datos que la pestaña Márgenes, sin recalcular nada
  aparte.
- Umbrales en el propio tipo de aviso (%, €, avance mínimo y «avisar si va a
  perder dinero»), editables en Configuración.
- Texto con la desviación, el % y las 3 peores partidas, y el enlace a la obra.
- Qué hacer, bajo el título: «Pregúntale a IncoBot por qué va mal la obra».

### Resultado (2026-11-29)

Módulo nuevo `incoespacio_assistant_construction_deviation`, añadido a la lista
de `docs/asistente-produccion.md`. Es aparte de `incoespacio_assistant_construction`
porque necesita los márgenes (`incoespacio_construction_margins_forecast`), y
los demás avisos de obra no.

- **Tipo «Obras que se desvían»:** se avisa al jefe de obra (el responsable del
  proyecto) y a los roles que se elijan. Umbrales en el propio tipo: desvío
  mínimo en % y en €, avance mínimo y «avisar si va a perder dinero». Solo se
  ven en ese tipo de aviso.
- **En la demo** avisa de las 4 obras de la calibración y el colector tarda
  0,22 s con 26 obras. Por ejemplo:

  > Vivienda Mayor · se desvía −532,13 € (−15 %) · va a perder 1.775,55 € al
  > acabar · peores: Lijado y barnizado de puerta de paso −1.450,00 € sin
  > avance, Pavimento porcelánico imitación madera −729,94 €

- **Sin Facturación** (red de seguridad, también hecha aquí): «Vivienda Mayor ·
  se está desviando en Lijado y barnizado de puerta de paso, Pavimento
  porcelánico imitación madera. Habla con administración.»
- **Datos recién leídos:** el colector vuelve a leer los costes de las obras
  en vez de usar lo que había en memoria. En la misma transacción, el coste de
  una partida podía seguir siendo el de antes de guardar una factura, y el
  aviso no se tachaba.
- **Por revisar en producción:** los importes salen con el formato del idioma
  con que corre el cron. En la demo solo hay inglés («1,775.55 €»), y los demás
  avisos salen igual. Con el español instalado debería salir «1.775,55 €».
- 5 tests: obra que se desvía, con sus peores partidas; obra sana, sin aviso;
  pérdida prevista aunque el desvío sea poco, y que se apaga con su casilla;
  sin Facturación, sin cifras; y se tacha en la siguiente vuelta al corregir la
  factura.

### Sprint 3 — Quién lo recibe y con qué cifras

- Solo con cifras a quien tenga Facturación (comprobado en el servidor, como el
  resto del catálogo).
- El jefe de obra sin Facturación, según lo que decidas: sin cifras o nada.
- Tests de que ningún aviso con importes llega a quien no los vería en
  pantalla.

### Sprint 4 — Que se tache solo

- Ganchos para volver a comprobar la obra al contabilizar o cambiar una factura
  de proveedor imputada, al confirmar un pedido de compra y al certificar
  (este último ya existe).
- Tests: el aviso sale, se tacha al corregir la imputación y vuelve si
  empeora.

### Resultado (2026-11-29)

- **Sprint 3** quedó hecho dentro del 2: cifras solo con Facturación, y sin
  importes para quien no la tiene.
- **Ganchos** en el módulo del aviso (`models/hooks.py`): al guardar o borrar
  una factura de proveedor o una de sus líneas, al cambiar su partida (la de
  antes y la de después) y al crear, cambiar o confirmar un pedido de compra,
  se vuelve a mirar el aviso de sus obras. Las obras salen de la partida de cada
  línea y de la obra del documento. Lo de certificar ya estaba.
- **Al momento:** se comprueba justo antes de guardar (`_recheck_later`, el
  mismo mecanismo que los demás avisos). Si la obra ya no se desvía, se tacha
  en el chat con el nombre de quien guardó. Solo cuesta algo si esa obra tiene
  el aviso abierto.
- **Que vuelva a salir** si empeora lo hace la revisión diaria. Al guardar solo
  se tacha: así, un cambio a medias no llena el chat de avisos.
- 1 test nuevo: se tacha al corregir la factura, sin esperar a la revisión, y
  vuelve si empeora. Pasan los 24 tests de avisos de facturas y de obra.

### Sprint 5 — Cerrar

- Pregunta nueva en la batería: «¿Qué obras se están desviando?» (con
  `mis_avisos` o comparando).
- Medir el colector con los datos de volumen: el cron de avisos no debe tardar
  más de unos segundos con 60 obras.
- Página de wiki, documentación de producción, CI completa.

### Resultado (2026-11-29)

- **Con 66 obras** (las de volumen del plan 1):
  - Revisar todas las obras, en la revisión diaria: **4,45 s**. El cron de
    avisos completo, con todos los tipos, 9,1 s.
  - **Al guardar una factura: 0,03 s.** Al comprobar al guardar, el sistema
    pasaba por todas las obras (4,45 s en cada guardado). Ahora
    `_still_matching` le pasa al colector las obras con aviso abierto
    (`assistant_only_ids`) y el del desvío mira solo esas. Lo aprovecha
    también la pantalla de «Mis avisos».
  - Ninguna de las 40 obras de volumen avisó: sus desvíos aleatorios no llegan
    a los umbrales. Bien, porque son ruido.
- **En la demo, de verdad:** avisa de Vivienda Olivo, Local Calle Luna y
  Oficina diáfana (a Marta) y de Vivienda Mayor (a Pedro).
- **Batería:** pregunta nueva «¿Qué obras se están desviando más?»: OK, nombra
  Local Calle Luna y Vivienda Olivo. «¿Qué avisos tengo?» (Pedro), con el
  aviso de Vivienda Mayor incluido: OK.
- **De paso:** menú **IncoBot → Hablar con IncoBot** (`incoespacio_assistant_ai`).
  IncoBot no es un usuario, así que no salía al buscar a quién escribir, y su
  chat solo aparecía con el primer aviso: el admin, sin avisos, no podía
  hablarle. El menú crea el chat si hace falta y lo abre. Probado con el admin
  en la demo y con un test.
- **Wiki:** `docs/wiki/incobot/aviso-desviacion.md`. Tutorial de roles para
  producción: `docs/tutorial-roles-incobot.md`.
- **CI completa:** 370 tests, 0 fallos.

## Riesgos

- **Avisos de más:** si salta por todo, la gente deja de leerlos. Por eso se
  calibra antes (sprint 1), hay avance mínimo y euros mínimos, y es un aviso
  por obra.
- **Obras sin coste objetivo:** no hay desviación (sale 0). Solo puede saltar
  el de «va a perder dinero».
- **Datos mal imputados:** una factura en la partida equivocada puede disparar
  el aviso. Es útil igualmente: obliga a mirarlo, y al corregir la imputación
  se tacha solo.
