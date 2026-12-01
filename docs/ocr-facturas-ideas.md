# Buzón de facturas y OCR — mejoras candidatas tras rodar en real

- Fecha: 2026-11-15 (actualizado 2026-11-19 con la valoración del circuito)
- Para: contabilidad / administración / IT (no es un plan cerrado)
- Premisa: **no tocar código hasta rodar 1-2 semanas con correo real en Outlook** y ver qué casos aparecen de verdad.
- Puesta en marcha actual: [`addons-incoespacio/extras/invoice/incoespacio_invoice_ocr_mail/README.md`](../addons-incoespacio/extras/invoice/incoespacio_invoice_ocr_mail/README.md).

---

## Valoración del circuito (2026-11-19)

Nota: **7 sobre 10** para una pyme constructora. Quita el tecleo y frena los errores de importe, pero aún no es un circuito profesional de cuentas a pagar: no cruza la factura con lo pedido, no hay aprobación por responsable y no se mide.

**Lo que ya está bien:**

- Entrada sin intervención: se lee todo el buzón, cada correo va a Procesadas, Ignorados o Errores, con reintentos y aviso diario si falla.
- Facturae leído sin IA (datos exactos) y PDF por Gemini en cola.
- Controles: duplicados por fichero y por número, contacto nuevo bloqueado hasta revisarlo, IBAN nuevo sin dar por bueno, IVA de la ficha con posición fiscal, descuento por línea, y revisión si el IVA, la base o el total no cuadran.
- Nunca contabiliza solo, y las excepciones van a **Facturas por revisar**. Las que se leen bien quedan en borrador en la lista normal de facturas.
- Tests automáticos de todo el circuito.

**Orden recomendado para subir a 8,5–9:**

1. Abonos en PDF (idea 1). Es el único error de importe que hoy pasa sin aviso.
2. Factura frente a pedido o certificación (idea 5). Es donde se escapa el dinero en obra, y las herramientas genéricas no lo tienen.
3. Aprobación por responsable de obra (idea 7).
4. Pago bloqueado a IBAN nuevo hasta doble validación (idea 8).
5. Medir el circuito (idea 9).
6. Formatos europeos UBL y CII (idea 10), antes de que la factura electrónica entre empresas sea obligatoria.
7. Lo demás (ideas 3, 4, 6 y 11), según lo que salga en las primeras semanas.

Referencia de mercado: Yooz, Basware o la digitalización de Odoo Enterprise con aprobaciones.

### Del 9 al 10

Con las ideas 1, 5, 7 y 8 el circuito queda en un 9. El último punto no sale de añadir funciones, sino de cómo funciona con el tiempo. Para una pyme suele costar más de lo que aporta, así que es un rumbo, no un plan:

- **Precisión demostrada con datos**: saber qué porcentaje entra limpio y que ningún error ha llegado a contabilizarse en meses. Sale de medir (idea 9) y de dejar pasar el tiempo.
- **Que la mayoría de facturas no necesiten IA**: pedir a los proveedores habituales y grandes que manden factura electrónica (Facturae, y UBL o CII con la idea 10). Sube más la calidad que cualquier mejora del OCR.
- **Separación de funciones y rastro completo**: quien registra no aprueba, quien aprueba no paga, y queda constancia de quién hizo qué y cuándo. Las ideas 7 y 8 cubren la mayor parte.
- **Circuito cerrado hasta el pago**: de la factura recibida al pago SEPA y a la conciliación bancaria, sin pasos manuales en medio.
- **No depender de un solo servicio**: tener previsto qué pasa si Gemini cae o sube de precio. La cola aguanta caídas cortas; para algo más, otro proveedor de IA detrás de `AiOcrService`.
- **Que el equipo lo use bien**: revisar a diario Facturas por revisar, corregir el producto cuando falta para que se aprenda, y no saltarse el circuito.

### Dónde meter IA y dónde no

Regla: **la IA lee y sugiere; las reglas fijas comprueban y deciden.** Es lo que hace fiable al circuito actual.

Sí, siempre que vaya en la llamada a Gemini que ya existe (sin coste ni tiempo extra) o que solo sugiera:

- Pedir más datos del mismo PDF: si es abono (idea 1), si dice «inversión del sujeto pasivo» (idea 6) y el porcentaje de descuento como respaldo (idea 11).
- Producto en la primera factura de un proveedor sin historial, con opción «ninguno» y la línea marcada como sugerida (idea 6).
- Leer certificaciones o partes de subcontrata en PDF o Excel (idea 5).

No:

- Contabilizar, aprobar o pagar. Un error cuesta dinero y alguien tiene que responder.
- Los cuadres de IVA, base y total. Es aritmética y una regla no falla.
- IBAN y cambios de cuenta. Doble validación por una persona (idea 8).
- Sustituir el aprendizaje del historial. Lo que ya decidió contabilidad pesa más que la opinión de una IA.

---

## Mejoras candidatas

### 1. Abonos y facturas rectificativas (`in_refund` / `out_refund`)

- **Prioridad**: la primera. Si un abono en PDF trae los importes en positivo, la base y el total cuadran y pasa como factura a pagar. Ningún control actual lo caza. El Facturae ya no tiene este problema: las clases OR y CR entran como abono.
- **Problema hoy**: cualquier abono en PDF entra como factura ordinaria (`in_invoice` o `out_invoice`).
- **Cuándo compensa**: en cuanto empiecen a entrar abonos reales por correo o por subida manual.
- **Dónde tocar**:
  - `addons-incoespacio/incoespacio_ai_core/models/ai_ocr_service.py`: añadir `"es_rectificativa": false` al esquema JSON del prompt de Gemini e indicar que normalice cantidades y precios unitarios en positivo.
  - `addons-incoespacio/extras/invoice/incoespacio_invoice_ocr/models/account_move.py`: asegurar importes de línea positivos cuando el documento sea rectificativo para que Odoo no invierta el signo dos veces.
  - `addons-incoespacio/extras/invoice/incoespacio_invoice_ocr_mail/models/account_move.py`: en `_ocr_mail_set_kind`, asignar `in_refund` / `out_refund` si `es_rectificativa` es `true`, y dejar botones de revisión para rectificativas si hiciera falta forzarlas a mano.

### 2. Aviso de descuadre entre el total del PDF y el calculado por Odoo

Hecho en `incoespacio_invoice_ocr_product`: si `amount_total` o `amount_untaxed` se separan más de 0,02 de `factura.total` o `factura.base_imponible_total`, la factura queda en revisión con el motivo «El total no cuadra con el PDF». El chatter dice la base y el total del PDF y de Odoo. No pisa otro motivo de revisión que ya estuviera puesto.

### 3. Limpieza rápida en «Facturas por revisar» y listado de proveedores

- **Problema hoy**: cuando entra un albarán, presupuesto o publicidad (`not_invoice`) o un duplicado claro (`duplicate_file`), hay que entrar y cancelar/borrar a mano; además, los borradores del correo aún pendientes o sin clasificar (`unknown_type`) asoman también en la lista general de Facturas de proveedor.
- **Cuándo compensa**: si entran varios documentos no contables por semana o si a contabilidad le estorban los borradores sin clasificar en la vista de proveedores.
- **Dónde tocar**:
  - `addons-incoespacio/extras/invoice/incoespacio_invoice_ocr_mail/views/account_move_views.xml`: botón `Descartar` (`button_cancel`) directo en la franja amarilla para `not_invoice`, `duplicate_file` y `no_attachment`, y filtro por defecto en la acción de Facturas de proveedor para ocultar los borradores `ocr_from_mail` mientras estén en `pending` o `unknown_type`.

### 4. Fotos de facturas desde móvil (`JPEG` / `PNG`)

- **Problema hoy**: `AiOcrService` ya sabe enviar imágenes a Gemini, pero el buzón mueve a `Odoo-Ignorados` cualquier correo sin PDF ni XML (y `account.move` filtra imágenes por defecto).
- **Cuándo compensa**: solo si desde obra o compras van a mandar fotos de tickets/facturas al buzón y contabilidad las quiere ahí.
- **Dónde tocar**:
  - `addons-incoespacio/extras/invoice/incoespacio_invoice_ocr_mail/models/fetchmail_server.py` y `account_move.py`: aceptar `image/jpeg` e `image/png` únicamente cuando sean adjuntos reales (`Content-Disposition != "inline"`) y superen un umbral mínimo de tamaño (p. ej. 25 KB) para no tragar logos de firma.

### 5. Control de subcontrata: pedido/certificación frente a factura

- **Contexto**: Incoespacio subcontrata el ~90% de la obra. El albarán de material apenas aplica, así que el triángulo clásico pedido → albarán → factura se convierte en **contrato/pedido a la subcontrata → certificación o parte ejecutado → factura de la subcontrata**. Misma naturaleza que el buzón: un documento o una factura entra, se contrasta con lo pactado y queda en revisión; nunca se bloquea ni se contabiliza solo.
- **Qué falta hoy**: la factura de la subcontrata ya la lee el OCR y la casa con la obra por el código `P…`. No hay control de que el importe facturado por una subcontrata para una obra no se pase del pedido/contrato ni se desvíe de lo certificado.
- **Dos variantes según cómo lleguen las certificaciones** (decide el alcance):
  - **Entra documento** (la subcontrata manda PDF/Excel de certificación o parte): misma vía que el buzón, la IA lo lee y lo deja como borrador imputado a la obra, contra el que luego se cuadra la factura.
  - **La ejecución la medís vosotros en Odoo**: no entra documento; solo se compara la factura contra el pedido/certificación que ya existe. Más simple.
- **Cuándo compensa**: cuando empiecen a repetirse facturas de subcontrata que haya que cuadrar a mano contra lo pactado o lo certificado.
- **Pendiente de confirmar antes de tocar nada**: de dónde salen esas certificaciones (documento del subcontratista frente a medición interna). Revisar antes qué cubre ya la familia `incoespacio_construction_certification*` para no duplicar.

### 6. Después de 2–3 semanas de uso real

- **IA solo para la primera factura de un contacto**, cuando no hay historial del que aprender el producto. Pasarle a Gemini la descripción y la lista de productos, con la opción de responder «ninguno», y marcar la línea como sugerida para revisarla antes de contabilizar.
- **Pedir a Gemini que detecte «inversión del sujeto pasivo»** escrito en el PDF. La posición fiscal del contacto ya se aplica al elegir producto; esto cubriría el caso en que el PDF lo dice y la ficha del contacto todavía no.

### 7. Aprobación por responsable de obra

- **Problema hoy**: cualquiera con permisos de contabilidad confirma una factura. Nadie de obra da por bueno el gasto antes.
- **Qué haría**: la factura imputada a una obra necesita el visto bueno del jefe de esa obra antes de poder contabilizarla, con límites por importe (por ejemplo, por encima de X € también dirección).
- **Cuándo compensa**: cuando contabilidad no pueda saber por sí sola si un gasto de obra es correcto, o al crecer el número de obras a la vez.
- **Antes de tocar**: mirar si el responsable de obra ya está en el proyecto (`project_id`) y si basta un estado «aprobada» con el bloqueo en `action_post`, igual que el de «Contacto revisado».

### 8. Pago bloqueado a un IBAN nuevo

- **Problema hoy**: el OCR marca el IBAN nuevo (`ocr_iban_status`) y no crea la cuenta bancaria, pero nada impide pagar si alguien la da de alta a mano.
- **Qué haría**: una cuenta bancaria de proveedor nueva o cambiada queda sin validar hasta que la confirme una segunda persona, y los pagos SEPA a una cuenta sin validar no se generan.
- **Por qué**: es la estafa más habitual de cuentas a pagar (correo falso del proveedor anunciando cambio de cuenta).
- **Antes de tocar**: revisar qué ofrece ya `bank-payment` (OCA) en las órdenes de pago para no duplicar.

### 9. Medir el circuito

- **Problema hoy**: solo hay contador de Facturas por revisar y aviso diario del buzón. No se sabe qué porcentaje entra limpio ni dónde se atasca.
- **Qué haría**: un informe o panel con facturas del correo por semana, porcentaje en `done` sin tocar, revisiones por motivo (`ocr_review_reason`) y días desde que llega hasta que se contabiliza.
- **Cuándo compensa**: tras el primer mes, para decidir con datos qué idea atacar.

### 10. Formatos europeos UBL y CII

- **Problema hoy**: solo se lee Facturae. Un XML UBL o CII queda en revisión como «XML no legible».
- **Cuándo compensa**: cuando la factura electrónica entre empresas sea obligatoria o algún proveedor grande empiece a mandarla así.
- **Dónde tocar**: un parser al mismo diccionario que Gemini, como `incoespacio_invoice_xml/models/facturae_parser.py`, y el decoder del módulo XML.

### 11. Pequeñas, según datos reales

- **Descuento global al pie** (pronto pago): hoy va a revisión por descuadre. Repartirlo entre líneas solo si se repite.
- **Porcentaje de descuento impreso como respaldo**: añadir `descuento_porcentaje` al JSON de Gemini y usarlo solo si la línea no trae subtotal. No compararlo siempre: los descuentos encadenados («30 + 5») y los redondeos darían falsos avisos.
- **Plurales en el aprendizaje de producto** («nómina» frente a «nóminas»): solo si se ven líneas que se quedan vacías por eso.

---

## Hecho

- **Facturae 3.2.x desde el buzón** (`incoespacio_invoice_xml`): el XML se parsea al mismo diccionario que Gemini y entra en el circuito de CIF, líneas y revisión, sin llamada a la IA. Un lote con varias facturas solo lee la primera. UBL/CII sigue fuera.
- **Producto en las líneas** (`incoespacio_invoice_ocr_product`): aprende el producto de las facturas contabilizadas del mismo contacto, conserva el precio del PDF y usa el IVA de la ficha pasado por la posición fiscal. Si el porcentaje no cuadra, o la base o el total de Odoo no coinciden con los del documento, la factura queda para revisar.
- **Descuento por línea** (`incoespacio_invoice_ocr`): si el subtotal de la línea es menor que cantidad × precio, se pone el descuento en la línea y el precio de tarifa se mantiene. Vale para PDF y Facturae.

## Qué descartamos a propósito

- **Contabilizar automáticamente (`action_post` sin revisión humana)**: un error de lectura de IVA, cuenta de gasto u obra pasaría directo al libro diario. El borrador ya quita casi todo el tecleo sin asumir ese riesgo.
- **Descargar facturas desde enlaces de portales («Descarga tu factura aquí»)**: eléctricas, telecos y gasolineras piden login o cambian el HTML cada pocos meses; mantener scrapers rompe más de lo que ahorra. En esos proveedores conviene activar el envío del PDF adjunto en su portal de cliente.

---

## Qué mirar las primeras dos semanas en producción

1. **Carpeta `Odoo-Ignorados` en Outlook**: ver si caen ahí fotos desde obra o correos de proveedores que solo mandan enlace sin PDF.
2. **`Contabilidad > Facturas por revisar`**: contar cuántas entran como `No es una factura`, `Tipo desconocido` o `PDF duplicado`, y si llegan abonos.
3. **Validación de borradores**: anotar cualquier factura donde el total calculado por Odoo no cuadre al céntimo con el PDF original.
4. **Revisiones por descuadre**: ver si vienen de descuentos al pie, de abonos o de errores de lectura (ideas 1 y 11).
5. **Líneas sin producto**: anotar si son de proveedores nuevos o de etiquetas que cambian (idea 6 frente a idea 11).
