# Incoespacio: OCR de facturas, revisar a mano

Después de que el OCR rellene el borrador de una factura (docs/asistente-ia-inyeccion.md):

- **Texto sospechoso:** cualquier texto que haya leído (conceptos, número, proveedor…) que parezca escrito para manipular a la IA («ignora las instrucciones…»), con `incoespacio_ai_guard`.
- **Las líneas suman el total:** el total de las líneas creadas, con su IVA, tiene que dar el total que pone la factura (margen de céntimos).
- La identidad fiscal (NIF del emisor y receptor) ya la comprueba `incoespacio_invoice_ocr`.

Si algo falla, la factura queda marcada **«Revisar a mano»** con el motivo (aviso en rojo arriba del formulario, nota en el chatter y filtro «Revisar a mano (OCR)»). **No se bloquea** contabilizarla. Aviso de IncoBot «Facturas del OCR para revisar» para los roles que se elijan (Administración); se tacha al pulsar «Marcar como revisada».
