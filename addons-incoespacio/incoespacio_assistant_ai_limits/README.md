# Incoespacio: Asistente con IA, límites de tiempo

Para que IncoBot aguante con muchos datos (docs/asistente-ia-rendimiento.md, sprint 4).

- **Tiempo por pregunta.** Pasados 60 s, Gemini ya no puede pedir más consultas y contesta con lo que ha reunido. Cada llamada a Gemini espera como mucho 30 s.
- **El cron, de una en una.** Guarda cada respuesta en cuanto la tiene y, si lleva más de 90 s, deja el resto para otra vuelta. Así una pregunta lenta no frena a las demás, y si Odoo corta el cron (`limit_time_cpu`) no se pierde lo contestado.
- **Cuánto tarda cada pregunta.** Se guarda el tiempo total y la consulta más lenta. En «Preguntas a la IA» hay columna de tiempo y el filtro «Lentas (más de 15 s)», para ver en producción si algo empeora.
