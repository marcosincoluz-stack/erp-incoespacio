# OCR de facturas: leer mejor sin complicarlo

Plan 6. Se hace en la rama `feat-ocr-lectura`. Sin plantillas por proveedor,
sin otro motor de OCR, sin varios modelos a la vez y sin entrenar modelos
propios: para el volumen de facturas de una constructora no compensa.

## Cómo lee hoy

- **Modelo:** Gemini 3.5 Flash-Lite (se puede cambiar en Ajustes), temperatura
  0,1 y respuesta en JSON obligatorio (`incoespacio_ai_core`, `ai_ocr_service.py`).
- **Instrucciones** bastante completas: emisor o receptor, número y fechas,
  líneas con IVA, IRPF, IBAN, facturas múltiples y facturas no válidas, y la
  forma del JSON que se espera.
- **Lo que no tiene:**
  - no sabe quiénes somos: no lleva el nombre ni el CIF de la empresa;
  - la forma del JSON va solo como ejemplo en el texto, no como esquema que
    Gemini tenga que cumplir.
- **Después de leer comprueba:**
  - la identidad fiscal y el IBAN, y si la factura está duplicada
    (`incoespacio_invoice_ocr`);
  - el IVA y el total frente al PDF, y si no cuadran deja la factura
    «Pendiente de revisar» (`incoespacio_invoice_ocr_product`);
  - el texto sospechoso (`incoespacio_invoice_ocr_guard`).
- **Lo que leyó se guarda** en cada factura (`ocr_raw_extracted_json`): se puede
  comparar con cómo quedó después de revisarla.

## Sprint 1 — Medir dónde falla

`scripts/ocr_measure.py`, solo lee. Para cada factura de proveedor leída por el
OCR y ya contabilizada (revisada por una persona), compara lo que leyó el OCR
con cómo quedó:

| Campo | Cuenta como fallo si… |
|---|---|
| Proveedor | el CIF leído no es el del proveedor final |
| Número | el número leído no es la referencia final |
| Fecha | la fecha leída no es la fecha final |
| Total | el total leído se aleja más de 1 céntimo del total final |
| Líneas | cambia el número de líneas o la suma de sus importes |
| Vencimiento | la fecha leída no es la final, cuando se leyó una |

Saca una tabla con el % de acierto de cada campo y las 10 facturas con más
fallos (con el proveedor, para ver si siempre falla con los mismos). Sale también
cuántas acabaron «Pendiente de revisar» y por qué.

**Para que sirva hacen falta datos reales:** unas semanas de facturas en
producción. En la demo se prueba el script, pero los números no valen. Con la
tabla se decide si hace falta el sprint 4 y dónde apretar.

**Probado en la demo (30-11-2026):**
- De los 12 PDF de muestra, Gemini rechazó 5 como «DOCUMENTO DE PRUEBA», y
  es correcto. Los otros 7 se leyeron, se confirmaron sus contactos y se
  contabilizaron. En dos se simuló una corrección a mano: una cambiando la
  referencia y otra cambiando un precio.
- El script marcó justo esas dos: «número» en la primera y «total, líneas» en
  la segunda. Las otras 5 salieron bien en todos los campos.
- **Céntimo de redondeo:** Odoo redondea el IVA sobre el total y algunas
  facturas lo redondean línea a línea, así que el total puede variar 1
  céntimo. Ese céntimo cuenta como acierto, porque el OCR leyó bien.

## Sprint 2 — Decirle quiénes somos

- Al principio de las instrucciones: «Nuestra empresa es <nombre>, con CIF
  <CIF>. Casi siempre es el RECEPTOR. Si el documento lo emite ella, ponla como
  emisor: no inventes ni intercambies emisor y receptor». El nombre y el CIF
  salen de la empresa de la factura que se lee.
- **No se dice «siempre receptor»:** el OCR por correo
  (`incoespacio_invoice_ocr_mail`) también recibe facturas emitidas por
  nosotros y las pasa a factura de venta. Forzar «receptor» las estropearía.
- Si la empresa no tiene CIF, no se añade nada.
- Así deja de confundir emisor y receptor, que hoy solo se descubre después
  (control de «discrepancia de empresa»).
- Solo el nombre y el CIF de la empresa: ni clientes ni proveedores.
- Test: las instrucciones llevan el CIF de la empresa activa, y cambian si se lee
  con otra empresa.

## Sprint 3 — Esquema estricto de la respuesta

- Pasar a Gemini el esquema del JSON (`responseSchema`): nombres, tipos y
  campos obligatorios. Gemini tiene que cumplirlo, no solo intentarlo: no se
  pierde ningún campo, no cambia de nombre y los números llegan como números.
- El esquema va en un fichero JSON del módulo (`data/ocr_schema.json`), porque
  `incoespacio_ai_core` está casi en el tope de líneas (474 de 500) y los
  ficheros de datos no cuentan.
- Se mantiene la misma forma que hoy: nada de lo que lee el JSON tiene que
  cambiar.
- Tests: el esquema se carga y se envía, y una respuesta con el esquema se
  aplica igual que ahora.

**Hecho (30-11-2026):**
- **Qué cambia:** solo la lectura de facturas manda el esquema
  (`response_schema`). Las demás llamadas de texto a Gemini (`complete_json`)
  siguen como estaban.
- **Obligatorio en el esquema:**
  - `es_factura_valida`, `es_multifactura` y los bloques `emisor`, `receptor`,
    `factura`, `lineas` y `pago`;
  - los 5 campos de cada línea;
  - en cada trozo de una multifactura, `factura` y `paginas`.
- **Opcional:** el resto de campos, que pueden llegar a `null`. La lista de
  líneas puede ir vacía.
- **El ejemplo de JSON se queda en las instrucciones:** no molesta y, si se
  quita el esquema, todo sigue funcionando igual.
- **Probado con Gemini en la demo:**
  - leyó los 12 PDF con el esquema, sin errores;
  - los totales y las líneas salen igual que en la lectura sin esquema;
  - el recorrido completo (leer, aplicar y crear el borrador) cuadra.
- **Diferencia con antes:** los campos vacíos llegan como `null` en vez de
  `""`. El código ya los trataba igual (`or ""`, `or 0.0`).
- **Sin cambio:** Gemini sigue rechazando unas veces sí y otras no los PDF
  marcados «DOCUMENTO DE PRUEBA». Con facturas reales no aplica.

## Sprint 4 — Segunda lectura solo cuando no cuadra

Solo si la medición del sprint 1 dice que el total o el IVA fallan a menudo.

- Cuando el OCR de productos deja una factura «Pendiente de revisar» porque **el
  total o el IVA no cuadran** con el PDF, se lee otra vez **una sola vez** con
  el modelo más capaz (Gemini 3.8 Flash), diciéndole qué no cuadró: «las líneas
  suman 1.000 € y el total es 1.452 €: revisa las líneas y el IVA».
- Si la segunda lectura cuadra, se queda esa y la factura sale de «Pendiente de
  revisar», con una nota en el chatter de lo que se corrigió. Si tampoco
  cuadra, queda como hoy, pendiente de revisar a mano.
- Va en un módulo propio, que depende del OCR de productos.
- **Coste:** solo las facturas que fallan, a unos 0,005 € cada una. Respeta el
  interruptor y el gasto máximo de la IA.
- Tests, con Gemini simulado: la segunda lectura que cuadra arregla la factura,
  la que no cuadra la deja pendiente, y nunca hay una tercera lectura.

**Aplazado (30-11-2026):** con 7 facturas de prueba la medición no justifica
la segunda lectura. Se decide con unas semanas de facturas reales
(`docs/asistente-produccion.md`, paso 4.5).

## Sprint 5 — Cerrar

- Repetir la medición del sprint 1 con lo que haya y comparar.
- Tests del OCR (los 79 de los módulos de OCR) y CI completa.
- Documentación de producción y wiki («Qué hace el OCR con cada factura»).

**Cerrado (30-11-2026):**
- **Medición repetida en la demo:** sale lo mismo. Son las mismas 7 facturas
  y el esquema lee igual (sprint 3).
- **Tests:** los 91 de los módulos del OCR pasan, y la CI completa también
  (394 tests, sin fallos).
- **Documentación:**
  - `docs/asistente-produccion.md`: la rama, y medir tras unas semanas;
  - la wiki tiene una página nueva, `compras/ocr-que-hace.md`.
- **Pendiente:** el sprint 4, cuando haya datos reales.

## Riesgos

- **El esquema estricto puede rechazar facturas raras** (por ejemplo, sin
  líneas). Por eso se mantienen opcionales los campos que hoy lo son, y hay test
  con una factura sin líneas.
- **La segunda lectura cuesta un poco más:** solo se hace en las facturas que
  fallan y como mucho una vez cada una.
- **Medir con pocos datos engaña:** hasta tener unas semanas de producción, la
  tabla es orientativa.
