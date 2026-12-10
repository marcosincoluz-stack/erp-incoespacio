# Incoespacio: Pantalla de medir en el móvil

La pantalla con la que el jefe de obra mide cada día 25 desde el móvil. Es lo primero que ve al entrar en Odoo.

1. **Medir hoy**: una tarjeta por obra suya con algo contratado sin terminar. Arriba, en amarillo, las que tienen algo por medir este mes; luego las sin empezar (gris) y al final las ya medidas (verde).
2. **Toca la obra**: un bloque por proveedor, plegable. Dentro, sus partidas en el orden del presupuesto con el capítulo encima. En cada partida escribe lo hecho **desde el principio** en la misma fila, o pulsa **«Terminada»** para poner lo contratado. La barra muestra el % hecho y lo cambiado se resalta.
3. **Foto** (abre la cámara) y **nota** (obligatoria si mides menos de lo ya facturado).
4. **«Guardar y enviar»**: un resumen con lo que se envía a cada proveedor y su importe; al confirmar, se guardan las mediciones y cada proveedor medido recibe su relación valorada.

Lo escrito se guarda en el propio móvil mientras se mide: si se cierra la pantalla o falla la conexión, al volver a la obra sigue ahí.

Por detrás usa el asistente de `incoespacio_construction_purchase_measure_mobile` (mismas reglas, foto y envío). En el móvil, quien mide en obra entra directo a esta pantalla; en el PC entra como cualquier usuario.
