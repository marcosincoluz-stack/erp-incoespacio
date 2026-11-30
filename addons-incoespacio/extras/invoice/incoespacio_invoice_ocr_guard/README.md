# Incoespacio: OCR de facturas, texto sospechoso

Después de que el OCR rellene el borrador de una factura, busca en todo lo que ha leído (conceptos, número, proveedor…) texto escrito para manipular a la IA («ignora las instrucciones…»), con `incoespacio_ai_guard` (docs/asistente-ia-inyeccion.md).

Si lo hay, marca la factura (`ocr_suspicious`): aviso en rojo arriba del formulario con dónde está, nota en el chatter, filtro «Texto sospechoso (OCR)» y botón «Marcar como revisada». **No bloquea** contabilizarla.

Aviso de IncoBot **«Facturas del OCR para revisar»**: las de texto sospechoso y, si está el OCR por correo, las que dejó en «Pendiente de revisar» (IVA o total que no cuadran con el PDF, PDF duplicado…). Que las líneas sumen el total ya lo comprueba `incoespacio_invoice_ocr_product`.
