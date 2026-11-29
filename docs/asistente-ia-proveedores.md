# IncoBot: los proveedores que más nos hacen ganar

Plan 4, después de rendimiento, comparar entre obras y aviso de desviación. Se
hace en la rama `feat-incobot-proveedores`. Los gráficos se descartan por ahora.

## Qué queremos poder preguntar

- «¿En qué partidas vamos mejor en todas las obras, y qué proveedor hay detrás?»
- «¿Quién es nuestro mejor proveedor de albañilería?», «¿y el peor de
  climatización?»
- «¿Qué proveedores nos cobran por debajo del objetivo?»
- «¿Con qué proveedor de pavimento nos va mejor, por obra?»
- Más adelante: «¿quién es el mejor fontanero en la zona de Valencia?»

Es para decidir a quién comprar y a quién pedir presupuesto primero.

## Cómo se mide «buen proveedor»

**Lo que no sirve:** el precio por unidad del proveedor frente al precio
objetivo de la partida. En la demo esa relación va de 0,19 a 225 veces, porque
muchas facturas se meten como «1 × importe total», sin la medición real. Con
esas facturas, el precio por unidad no significa nada.

**Medida principal: lo que cobra frente al objetivo de lo que hizo.** En cada
partida, el coste objetivo de lo ejecutado se reparte entre sus proveedores
según lo que ha facturado cada uno. Su resultado es lo que cobró menos esa
parte del objetivo:

> Tabique, objetivo ejecutado 1.000 €. Facturan Albañiles Reunidos 600 € y
> Construcciones X 500 €. Al primero le tocan 545 € de objetivo y al segundo
> 455 €. Los dos van un 10 % por encima del objetivo en esa partida.

Sumado en todas sus partidas y obras sale «nos cobra un 8 % por debajo del
objetivo en 9 obras». Funciona aunque la factura no traiga medición, y usa los
mismos datos que la pestaña Márgenes.

**Límite que hay que decir siempre:** mide cómo van las partidas donde trabaja
el proveedor, no solo su precio. Si se gastó más material por un error de
medición del presupuesto, también cuenta. Por eso la IA tiene que decir con
cuántas obras y partidas compara, y avisar con pocos datos.

**Medida secundaria, cuando hay medición real:** su precio por unidad frente al
precio objetivo de la partida. Solo con las líneas cuya cantidad tenga sentido
(la regla, en el sprint 4), y con la misma unidad.

## Seguridad

No cambia: todo por el catálogo, en solo lectura y con los permisos de quien
pregunta. Los importes, el objetivo de cada proveedor y su % solo los ve quien
tiene Facturación, también agregados.

## Sprints

### Sprint 1 — Datos de prueba y preguntas

- Ampliar `scripts/assistant_demo_compare.py`: en cada familia, dos o tres
  proveedores con un comportamiento fijo en todas sus obras. Por ejemplo, uno un
  10 % por debajo del objetivo, otro clavado y otro un 20 % por encima, y alguno
  que trabaja en una sola obra (pocos datos). Facturas con medición real y
  facturas «1 × total».
- 6 preguntas nuevas en la batería, con la respuesta calculada en el script.
- Pasada de partida para ver qué contesta hoy.

### Resultado (2026-11-29)

- **Datos:** en `scripts/assistant_demo_compare.py`, cada familia tiene ahora un
  proveedor bueno, uno normal y uno malo, según cómo va la partida donde
  trabajan. El malo factura «1 × importe total», sin medición. Hay también uno
  con una sola obra (Fontanería Única).
- **Ranking esperado con la medida principal** (calculado aparte, solo leyendo):
  - Albañilería: Obras Rápidas Sur +28,8 % (4 obras), el peor.
  - Climatización: Clima Levante −10 % (4 obras), el mejor; Climatizaciones
    Exprés +25 % (4 obras), el peor.
  - Pavimentos: Pavimentos Sur −5 % frente a Pavimentos Norte +29 %.

  Los proveedores de las obras de demo antiguas («[DEMO] Saltoki»…) salen
  repartidos por varias familias, porque esas obras se generaron con un
  proveedor cualquiera por partida. Las preguntas usan los casos claros.
- **Batería:** 6 preguntas nuevas (`EVAL_SOLO=proveedores`).
- **Punto de partida: 5/6 y 4/6**, pero caro: entre 3 y 8 consultas por pregunta
  y hasta 0,026 €.
  - «¿Quién es nuestro peor proveedor de albañilería?» se queda sin consultas
    en las dos pasadas: hoy no tiene forma de medir al proveedor frente al
    objetivo.
  - «¿En qué partida vamos mejor y qué proveedor la hizo?»: una vez confunde
    partida con especialidad y da un proveedor que no es.
  - Las que aciertan lo hacen con el precio medio y las familias que ya hay,
    pero dando muchas vueltas.

### Sprint 2 — Respuestas claras y que haga lo que se le pide

Visto en una respuesta real (2026-11-29), a «¿en qué partidas vamos mejor? para
ver los proveedores buenos»:

> La especialidad que mejor va es \*\*Climatización\*\*, con un \*\*73,86 % de
> margen/desviación positiva\*\*… Si quieres identificar proveedores concretos,
> podemos agrupar los gastos por proveedor. ¿Te interesa mirar alguna
> especialidad en concreto?

Tres problemas:

1. **Las negritas salen con asteriscos.** Gemini escribe Markdown
   (`**texto**`) aunque se le pida texto normal, y el chat lo enseña tal cual.
   Arreglo: al pasar la respuesta al chat, el código convierte `**texto**` en
   negrita de verdad (después de escapar el texto, así que la IA sigue sin
   poder meter HTML). También las listas con «- ». La regla del prompt cambia a
   «puedes usar \*\*negrita\*\* para lo importante».
2. **Ofrece en vez de hacer.** Se le pidió ver los proveedores buenos y acabó
   preguntando «¿te interesa…?», cuando podía consultarlo. Regla nueva: si la
   pregunta se puede contestar con las herramientas, se consulta y se contesta.
   Solo se pregunta de vuelta si de verdad falta un dato (qué obra, qué
   fechas).
3. **Mezcla conceptos:** «margen/desviación». Son cosas distintas: margen =
   certificado − coste; desviación = objetivo ejecutado − coste. La ayuda del
   catálogo ya lo dice; se refuerza en el prompt, y la batería comprueba que no
   salga «margen/desviación».

Tests: el formato (negrita, listas, y que un `<b>` escrito por la IA sale
escapado) y 2 preguntas en la batería que piden algo de varios pasos (sin
«¿te interesa…?» al final).

### Resultado (2026-11-29)

- **Formato** en `incoespacio_assistant_ai_data/models/answer.py`. Después de
  escapar el texto, el código convierte `**texto**` en negrita, los títulos
  `### …` en negrita y las líneas con `- ` o `* ` en «• ». Un `<b>` o un
  `<script>` escrito por la IA sale como texto (hay test).
- **Reglas nuevas** al final del prompt:
  - Si se puede contestar con las herramientas, consultar y contestar, sin
    «¿te interesa…?» ni «¿quieres que…?».
  - Margen y desviación son distintos: no escribir «margen/desviación».
  - La regla de formato pasa de «sin Markdown» a «sin HTML; solo
    **negrita**».
- **En la demo:** a «Quiero ver los proveedores buenos…» contesta directamente,
  en 2 consultas, con negritas de verdad y sin ofrecer nada. Pero como «mejor
  proveedor» da **el que más ha facturado**, porque todavía no puede medirlo
  frente al objetivo: lo arregla el sprint 3.
- **Batería de proveedores: 5/6 y 5/6** (antes 5/6 y 4/6). «Peor proveedor de
  albañilería» acierta una de dos. «¿En qué partida vamos mejor?» sigue
  confundiendo partida con especialidad una de dos veces.
- 2 tests nuevos (formato seguro y reglas en el prompt); pasan los 34 de
  IncoBot IA.

### Sprint 3 — El objetivo de cada línea de gasto

- En cada línea de factura de proveedor imputada a una partida, guardar su
  **objetivo repartido**: el objetivo ejecutado de la partida × (lo facturado
  en esa línea ÷ todo lo facturado en la partida). Guardado en la base de
  datos, para sumarlo y agruparlo rápido. Se recalcula al certificar, al
  imputar o al cambiar facturas.
- Las rectificativas restan, también del objetivo.
- En `gastos`, campos nuevos: `objetivo` y `resultado` (importe − objetivo),
  y el cociente `vs_objetivo_pct` calculado por el código al agrupar (como el
  precio medio). Solo con Facturación.
- Las líneas sin partida no cuentan (no tienen objetivo); se dice.

### Resultado (2026-11-29)

Módulo nuevo `incoespacio_assistant_ai_construction_supplier`, añadido a la lista
de `docs/asistente-produccion.md`. El de familias está lleno: 491 de 500
líneas.

- **Objetivo de cada línea de gasto** (`assistant_objective`): el objetivo
  ejecutado de su partida × lo que factura la línea ÷ todo lo facturado en la
  partida (este total, con sudo, para contar todas las facturas). Se calcula al
  vuelo, sin guardarlo: no hace falta, porque el objetivo ejecutado cambia al
  certificar y calculado al vuelo nunca se queda viejo.
- **`gastos`:** `objetivo` y `vs_objetivo_pct` (importe ÷ objetivo × 100 −
  100, calculado por el código; los `ratios` admiten ahora un sumando). Si la
  IA suma el importe, el código suma también el objetivo. Solo con
  Facturación.
- **Las rectificativas restan:** `importe` pasa de `price_subtotal`, que en las
  rectificativas sale en positivo, a `balance`, con signo.
- **Ayuda:** la medida justa de un proveedor es `vs_objetivo_pct`, no el que más
  factura ni su precio medio. Mide cómo van sus partidas, no solo su precio, y
  hay que decirlo.
- **Batería de proveedores: 5/6 y 6/6**, y en **una sola consulta** y 0,0034 €
  las de «mejor o peor proveedor de…» (antes, de 3 a 8 consultas y hasta
  0,017 €). Sigue fallando una de dos veces «¿en qué partida vamos mejor y quién
  la hizo?», que confunde partida con especialidad (sprint 5).
- 3 tests: el objetivo se reparte por lo que factura cada uno, las
  rectificativas restan, y sin Facturación no hay objetivo.

### Sprint 4 — Calidad del dato

- **Medición real o no:** la línea tiene medición real si su cantidad es mayor
  que 1 o si su precio por unidad está entre 0,3 y 3 veces el objetivo de la
  partida. Las demás no cuentan para el precio por unidad, pero sí para la
  medida principal.
- **Pocos datos:** cada grupo trae cuántas obras y cuántas partidas hay
  detrás (`obras`, `partidas`), contadas por el código. La ayuda dice que con
  menos de 3 obras se avise.
- Lista para administradores, «Líneas de gasto sin medición», para ver cuántas
  facturas se meten como «1 × total». Así sabemos cuánto podemos fiarnos del
  precio por unidad.

### Resultado (2026-11-29)

- **Medición real** (`assistant_measured`, guardado en la línea de gasto): la
  cantidad es mayor que 1, o el precio por unidad está entre 0,3 y 3 veces el
  objetivo de la partida. En `gastos` aparece como `con_medicion`, y la ayuda
  dice que para el precio por unidad se filtre por ella. **En la demo, el 57 %
  de las líneas de gasto no tienen medición** (143 de 250): se meten como «1 ×
  importe total». Medir por el objetivo, y no por el precio por unidad, era lo
  correcto.
- **Obras y partidas detrás de cada grupo:** `distinct` en la entrada del
  catálogo; `incoespacio_assistant_ai_catalog_calc` cuenta los distintos de
  cada grupo. En gastos, `obras` y `partidas`.
- **Pocos datos:** a «¿Quién es el mejor proveedor de fontanería?» contesta
  «Fontanería Turia, un 5 % por debajo del objetivo, en 4 obras con 8
  partidas». No elige a uno que va −10 % en una sola obra.
- **Lista para administradores:** IncoBot → Configuración → Líneas de gasto sin
  medición.
- **Regla nueva:** no poner nombres internos de los datos en la respuesta. Se
  le escapaba «`vs_objetivo_pct: -5`».
- **Batería de proveedores:** 5/6. Sigue fallando «¿en qué partida vamos mejor y
  quién la hizo?» (sprint 5).
- 1 test nuevo (medición real y precio medio solo con ella) y las cuentas de
  obras y partidas en el del reparto; pasan los 31 de catálogo, obras,
  familias y proveedores.

### Sprint 5 — Ranking y preguntas

- Ayuda de `gastos`: para «el mejor proveedor de una especialidad», filtrar por
  familia y agrupar por proveedor sumando importe y objetivo: trae
  `vs_objetivo_pct`, obras y partidas. Para todas las especialidades a la vez,
  agrupar por «familia,proveedor».
- «¿En qué partidas vamos mejor?» ya funciona con `partidas` ordenadas por
  desviación. Se le enseña a la IA a seguir con «¿y qué proveedor hay detrás?»
  en `gastos`, filtrando por esa partida.
- Lo mismo con `compras_partidas` (lo pedido), para ver proveedores con pedidos
  aún sin facturar.

### Resultado (2026-11-29)

- **Partida y especialidad no son lo mismo:** la ayuda de partidas lo explica y
  dice cómo contestar «¿qué partida va mejor?»: partidas sin agrupar, ordenadas
  por desviación, nombrando la partida y su obra. Después, el proveedor, en
  gastos con esa obra y esa partida.
- **Ordenar ya basta** para consultar partidas, gastos y compras sin filtrar por
  obra: «la partida que mejor va en todas las obras». Lo frena el tope de lo que
  se recorre.
- **Ranking de todas las especialidades:** agrupar gastos por
  «familia,proveedor». Pregunta nueva en la batería: «Dime el mejor proveedor de
  cada especialidad».
- **Batería de proveedores: 7/7 en las dos pasadas.** Las de un proveedor, en 1
  consulta (0,0036 €). «¿Qué partida va mejor y quién la hizo?», en 4.
- 1 test nuevo (ordenar partidas de todas las obras sin filtrar) y 2 ajustados
  al mensaje nuevo; pasan los 32.

### Sprint 6 — Zona geográfica (necesita una decisión tuya)

Hoy las obras no tienen dirección ni zona. Opciones:

1. **Un campo «Zona» en la obra**, con una lista que defines tú (Valencia
   ciudad, Área metropolitana, Castellón…). Es lo más fiable para comparar.
2. **La ciudad del cliente:** sale sola, pero el cliente no tiene por qué estar
   donde está la obra.
3. **La dirección de la obra** (calle, ciudad, provincia) y agrupar por ciudad o
   provincia: más trabajo de meter datos.

Propuesta: la 1, con la ciudad de la obra opcional. Se decide al llegar aquí.

### Decisión y resultado (2026-11-29)

**Decisión:** la zona sale de la dirección. En el ERP no hay ningún campo «zona»
(solo la zona horaria), y la dirección de la obra ya existe en Odoo: es la
**Dirección de entrega** del presupuesto.

- **Cada obra** (`sale.order`) guarda su **ciudad** y su **provincia**: las de
  su dirección de entrega si es propia, distinta de la del cliente y con
  ciudad. Si no, las del cliente, y `ciudad_de` dice «Dirección del cliente»
  para que la IA lo avise. Se recalculan al cambiar las direcciones.
- **En el catálogo:** `ciudad` y `provincia` en obras, partidas, gastos y
  compras por partida (en estas tres vale también como filtro para poder
  consultar), y `ciudad_de` en obras. La ciudad sale en la lista de obras por
  defecto.
- **Lista para administradores:** IncoBot → Configuración → Obras sin dirección
  de obra (las que no tienen dirección propia), con la explicación de cómo
  ponerla. En la demo salen las 14 obras antiguas.
- **Cómo se rellena:** en el presupuesto, «Dirección de entrega» → una dirección
  del cliente con la ciudad y la provincia de la obra. Si no se ve el campo,
  hay que activar *Ventas → Configuración → Ajustes → Direcciones de cliente*.
- **Datos de prueba:** las 12 obras `CMP` tienen dirección de obra: locales en
  Valencia y Alicante, viviendas en Castellón y Valencia.
- **Batería de proveedores: 9/9 en las dos pasadas**, con 2 preguntas nuevas
  por zona: «el mejor proveedor de climatización en Valencia» (Clima Levante) y
  «en qué ciudad se nos desvía más la climatización» (Castellón).
- 1 test nuevo (la ciudad sale de la dirección de entrega o del cliente, y los
  proveedores se filtran por ciudad); pasan los 32.

### Sprint 7 — Cerrar

- Batería completa (las de siempre, comparar, desviación y proveedores), dos
  pasadas.
- Medir con los datos de volumen: objetivo repartido de 5.000 líneas de gasto y
  ranking de proveedores en toda la empresa.
- Página de wiki «Mejores proveedores», CI completa y documentación de
  producción.

### Resultado (2026-11-29)

**Batería completa (44 preguntas):** 41 y 43 en dos pasadas. Lo que falló y qué
se hizo:

- **«El peor proveedor de albañilería» salía uno de una sola línea (+676 %).**
  Dos arreglos:
  - Para «el mejor» o «el peor», la IA elige entre los proveedores con al
    menos 3 obras y nombra aparte los de 1 o 2.
  - **Las partidas aún sin avance cuentan como neutras:** su objetivo es lo
    facturado. Facturar antes de certificar es cuestión de calendario, no del
    proveedor. Antes, todo ese coste contaba en su contra (+676 %).
- **Filtros «!= vacío» en campos de relación:** la IA los escribía y daban
  error. Ahora se entienden: «!= vacío» es «que tenga valor» y «!= texto» es
  «que no lo contenga».
- **«¿Qué especialidad se desvía en casi todas las obras?»:** la IA contaba
  partidas como obras. Al agrupar por dos campos, el código añade un
  `resumen`: por cada familia, en cuántas obras está y en cuántas tiene
  desviación negativa. Así la proporción le llega ya contada.
- **«¿Por qué va mal Vivienda Mayor?»:** 2 de 3 al repetirla. Es la misma
  variación de los planes anteriores (pide tres causas con sus cifras).

**Tras los arreglos:** proveedores 9/9 y 9/9; comparar 8/9 y 9/9 (una vez eligió
la especialidad con más obras con sobrecoste en vez de la de mayor
proporción).

**Con los datos de volumen (66 obras, 5.232 líneas de gasto):**

| Consulta | Tiempo |
|---|---|
| Proveedores de una familia frente al objetivo (703 líneas) | 0,69 s |
| Proveedores de una ciudad | 0,19 s |
| **Proveedores × familia en toda la empresa** | **2,5 s** |

- En toda la empresa no contestaba: 5.232 > 5.000. Al agrupar, gastos recorre
  ahora hasta 15.000 líneas.
- **Antes se cortaba a 300 pares** familia × proveedor, en orden alfabético, y
  se quedaban fuera las últimas familias (había 830 pares). Ahora, si sobran, se
  quedan los más grandes **de cada familia** (en valor absoluto: lo que más va
  bien o mal), así que salen todas.

**CI completa:** 379 tests, 0 fallos, con todos los arreglos. **Wiki:** `docs/wiki/incobot/mejores-proveedores.md`. Datos `VOL`
borrados; las obras `CMP` se quedan, ya con dirección de obra.

## Riesgos

- **Imputación mal hecha:** si una factura va a la partida equivocada, el
  proveedor sale mejor o peor de lo que es. Las correcciones se reflejan solas.
  La IA dice de cuántas partidas sale cada cifra.
- **Proveedores con pocas obras:** un proveedor con una sola obra puede salir el
  «mejor» por casualidad. Se cuenta y se avisa.
- **Partidas con objetivo 0:** no tienen objetivo, así que no cuentan para el
  ranking.
