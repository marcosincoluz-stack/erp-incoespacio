# Qué hace el OCR con cada factura

Cuando subes el PDF de una factura de proveedor (o llega por correo), el OCR la lee con la IA de Google y rellena el borrador. Esto es lo que pasa, en orden.

## 1. Lee la factura

- La IA sabe quién es nuestra empresa (nombre y CIF), así que no confunde al proveedor con nosotros.
- Saca el proveedor, el número, las fechas, las líneas con su IVA, la retención de IRPF, el total y el IBAN.
- Si el PDF trae varias facturas, las separa en un borrador cada una.
- Si no es una factura o no se puede leer, no rellena nada y explica por qué en la factura.

## 2. Rellena el borrador

- **Proveedor:** lo busca por CIF. Si no existe, lo crea y la factura no se puede contabilizar hasta que alguien pulse **Contacto revisado**.
- **Líneas, IVA y total:** se copian de lo leído.

## 3. Comprueba lo leído

- **Empresa:** que la factura venga a nuestro CIF. Si no, avisa de la discrepancia.
- **IBAN:** si el del PDF no es el que tenemos del proveedor, avisa.
- **Duplicado:** si ya hay una factura del mismo proveedor con el mismo número.
- **IVA y total:** si no cuadran con el PDF, la deja **Pendiente de revisar**.
- **Texto sospechoso:** si la factura trae instrucciones escritas para engañar a la IA, la marca. Ver [Facturas del OCR para revisar](facturas-ocr-revisar.md).

## 4. Tú revisas y contabilizas

El OCR nunca contabiliza solo. Compara el borrador con el PDF, corrige lo que haga falta y contabiliza.

[← Índice de la wiki](../README.md)
