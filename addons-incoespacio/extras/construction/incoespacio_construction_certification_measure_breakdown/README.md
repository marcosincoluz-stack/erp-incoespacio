# Incoespacio: Certificación con el desglose medido en obra

Al pulsar **Rellenar con las mediciones**, las partidas que el jefe de obra midió por zonas (`incoespacio_construction_purchase_measure_breakdown`) traen sus líneas a las mediciones de la certificación, y por ahí a la «Hoja de mediciones» del PDF.

- Solo va lo avanzado desde la última certificación no cancelada de la partida. Cada línea se compara con el desglose con el que se rellenó aquella, guardado en la línea de certificación.
- El comentario es «Zona · Línea», con el % si cambia: «(50 % → 100 %)».
- El % se pasa a N (N = Uds × % avanzado), para que N × Largo × Ancho × Alto dé justo lo avanzado. Si cambiaron las medidas, la línea solo lleva N = lo avanzado. Las líneas quitadas restan.
- Si no cuadra con lo ya certificado, se añade una línea «Ajuste con lo ya certificado», y Med. Origen queda en lo medido.
- Si lo anterior se certificó sin desglose, esta vez va solo el total y la siguiente ya va por líneas. Las partidas con mediciones puestas a mano, o sin desglose, siguen como antes.
