# Tutorial: configurar los roles (para todo el ERP y para IncoBot)

Paso a paso para dejar los permisos de cada puesto listos en producción. Un
**rol** es un paquete de permisos con nombre de puesto («Jefe de obra»): decide
qué apps ve cada persona y qué puede hacer en ellas, en todo el ERP. IncoBot usa
esos mismos roles para saber a quién manda cada aviso y qué cifras enseña.

En el día a día **solo se tocan roles**. Los grupos (los permisos sueltos de
cada app) solo se eligen una vez, al montar cada rol. Para más detalle, ver
`docs/roles-guia.md`.

**Tiempo:** unos 45 minutos. **Hazlo con IncoBot apagado** (Ajustes → IncoBot →
«IncoBot activo» sin marcar). Así nadie recibe avisos mientras pruebas.

---

## Antes de empezar

1. **Copia de seguridad** de producción.
2. Comprueba que está instalado **User roles**. Tiene que existir el menú
   *Ajustes → Usuarios y compañías → Roles*. Si no aparece, activa el modo
   desarrollador (*Ajustes → al final, «Activar el modo desarrollador»*).
3. ⚠️ **Tu usuario administrador, sin roles.** Si le pones un rol que no
   incluya *Ajustes*, pierdes el acceso a Ajustes.
4. ⚠️ **Con un rol puesto, los permisos de esa persona se cambian en el rol,
   no en su ficha.** Lo que marques a mano en su ficha se pierde.

---

## Paso 1 — Decidir qué apps ve cada puesto

Rellena esta tabla antes de tocar nada. Es una **propuesta**: cámbiala a tu
gusto. Cada app tiene niveles:

- **—**: no la ve.
- **Usuario (solo lo suyo)**: ve solo lo que ha creado él.
- **Usuario (todo)**: ve todo y trabaja con ello.
- **Administrador**: además, configura la app.

| App | Administración | Jefe de obra | Dirección |
|---|---|---|---|
| Ventas (obras y presupuestos) | Usuario (todo) | **Usuario (todo)** ⚠️ | Administrador |
| Facturación / Contabilidad | Administrador de facturación | **Facturación** ⚠️ | Administrador de facturación |
| Compras | Usuario | Usuario | Administrador |
| Proyecto | Usuario | Usuario + casilla **Jefe de obra** ⚠️ | Administrador |
| Ajustes | — | — | — |
| Conversaciones, Tareas, Tableros, IncoBot | todos | todos | todos |

⚠️ **Tres cosas que no pueden faltar al jefe de obra:**

- **La casilla «Jefe de obra»** (en Proyecto). Es la que le deja medir a los
  proveedores desde el móvil, enviarles la relación valorada, dar el visto
  bueno a sus facturas, certificar al cliente y subir el BC3. Sin ella no le
  sale **Medir hoy**. Solo ve las compras y facturas de las obras de las que es
  **responsable**.
- **Ventas: Usuario (todo).** Con «solo lo suyo» no ve las obras que no creó él
  y no le llegan los avisos de las demás.
- **Facturación.** Es la llave de los costes: con ella ve márgenes y
  desviaciones, en pantalla y en IncoBot, y recibe el aviso de desviación con
  cifras. Para medir y dar el visto bueno no hace falta: eso lo da la casilla.

**Ajustes, para nadie:** solo tu usuario administrador.

---

## Paso 2 — Montar un usuario plantilla por puesto

La forma cómoda de elegir apps y niveles es la ficha de un usuario, que tiene un
desplegable por app.

Para cada puesto (Administración, Jefe de obra, Dirección):

1. *Ajustes → Usuarios y compañías → Usuarios → Nuevo*.
2. Nombre: «Plantilla Jefe de obra» (y lo mismo para los otros). Correo: uno que
   no exista, por ejemplo `plantilla.jefe@incoespacio.local`.
3. Pestaña **Permisos de acceso**: en cada app, elige en el desplegable el
   nivel de la tabla del paso 1. Ejemplo para el jefe de obra:
   - **Ventas** → *Usuario: todos los documentos*
   - **Facturación** (o *Contabilidad*) → *Facturación*
   - **Compra** → *Usuario*
   - **Proyecto** → *Usuario*, y marca la casilla **Jefe de obra**
   - El resto, en blanco.
4. Si alguien de ese puesto usa hoy los grupos propios de Incoespacio, márcalos
   también: *Validar y Publicar Facturas*, *Soporte*, *IT* y *Alertas de compra
   de IncoBot*.
5. **Guardar.**

---

## Paso 3 — Crear el rol desde la plantilla

1. Con la ficha de la plantilla abierta, pulsa **Acción (⚙) → Crear rol a partir
   del usuario**.
2. Nombre del rol: **Jefe de obra** (o **Administración**, **Dirección**).
3. Se abre el rol con todos los grupos de la plantilla, en la pestaña
   **Grupos**. Echa un vistazo: debería ser lo del paso 2, y nada más.
4. Repite con las otras dos plantillas.

Ya tienes los 3 roles en *Ajustes → Usuarios y compañías → Roles*.

---

## Paso 4 — Probar con un usuario de prueba

1. Crea un usuario «Prueba jefe» y, en su ficha, pestaña **Roles**, añade
   **Jefe de obra**. Guardar.
2. Ponle una contraseña (Acción → Cambiar contraseña) y entra con él en una
   **ventana privada** del navegador.
3. Comprueba:
   - [ ] En el menú de apps salen Ventas, Facturación, Compras, Proyecto e
     IncoBot, y **no** sale Ajustes.
   - [ ] En Ventas ve **todas** las obras, no solo las suyas.
   - [ ] Puede subir y abrir **facturas de proveedor**.
   - [ ] En una obra, la pestaña **Márgenes** enseña costes.
   - [ ] Desde el móvil sale **Medir hoy** con las obras de las que es
     responsable (y solo compras confirmadas).
4. Repite con **Administración** y **Dirección**.
5. Archiva el usuario de prueba y las 3 plantillas (*Acción → Archivar*). Los
   roles se quedan.

---

## Paso 5 — Asignar a cada persona

En cada usuario de verdad, pestaña **Roles → Añadir una línea →** su rol.
Guardar. Sus permisos se ponen solos.

| Rol | Personas |
|---|---|
| Administración | |
| Jefe de obra | |
| Dirección | |

- **Sustituciones:** en la línea del rol se pueden poner fechas **Desde /
  Hasta** («Pedro es jefe de obra del 1 al 15 de agosto»).
- **Dos roles a la vez** (por ejemplo Jefe de obra y Dirección): se suman.
- **Cambiar un puesto entero:** edita el rol (pestaña Grupos) y se aplica a
  todos los que lo tienen.

**Cada obra con su jefe de obra:** en *Proyecto*, abre cada obra y pon al jefe
de obra como **responsable**. Así le llegan los avisos de sus obras
(certificaciones en borrador, obras sin certificar, obras que se desvían,
facturas de sus obras).

---

## Paso 6 — A quién va cada aviso de IncoBot

*IncoBot → Configuración → Tipos de aviso*. Abre cada uno y rellena **Roles que
lo reciben**. La casilla **«También al responsable del registro»** ya viene
puesta donde toca.

| Aviso | Roles que lo reciben | Además, el responsable |
|---|---|:-:|
| Facturas de proveedor sin obra | Administración | ✅ |
| Facturas con líneas sin partida | Administración | ✅ |
| Cola OCR con error | Administración | |
| Facturas del OCR para revisar | Administración | |
| Borradores vacíos | Administración | |
| Facturas de cliente vencidas | Administración, Dirección | |
| Certificaciones aprobadas sin facturar | Administración | |
| Certificaciones en borrador | (ninguno) | ✅ jefe de obra |
| Obras sin certificar | (ninguno) | ✅ jefe de obra |
| **Obras que se desvían** | **Dirección** | ✅ jefe de obra |

En **Obras que se desvían** revisa también los umbrales: −10 %, 1.000 € y
20 % de avance, más «avisar si va a perder dinero». Con obras grandes quizá
quieras subir los euros.

---

## Paso 7 — El resumen de los lunes

*Ajustes → IncoBot → Roles que reciben el resumen*: pon **Dirección**. Es un
mensaje los lunes con los asuntos abiertos y cómo fue la semana.

---

## Paso 8 — Comprobar antes de encender

- [ ] Tu usuario administrador sigue **sin roles** y entra en Ajustes.
- [ ] Cada persona tiene su rol (tabla del paso 5).
- [ ] Cada jefe de obra tiene la casilla **Jefe de obra**, **Facturación** y es **responsable** de sus obras.
- [ ] Cada tipo de aviso tiene sus roles (tabla del paso 6).
- [ ] Dirección está en el resumen (paso 7).

Después, los pasos de `docs/asistente-produccion.md`: clave de Gemini, aviso al
equipo y encender **IncoBot activo**.

---

## Si algo no cuadra

| Pasa esto | Mira esto |
|---|---|
| A alguien no le sale una app | Su rol no tiene ningún grupo de esa app: añádelo **al rol** |
| Al jefe de obra no le sale **Medir hoy** | ¿Tiene la casilla **Jefe de obra**? ¿Es **responsable** de la obra? ¿La compra está confirmada? |
| A un jefe de obra no le llegan los avisos de su obra | ¿Es el **responsable** de la obra en Proyecto? ¿Su rol tiene **Ventas: todos los documentos**? |
| IncoBot le dice «sin permiso» en costes o márgenes | Su rol no tiene **Facturación** |
| Le llega el aviso de desviación **sin cifras** | No tiene Facturación: es la red de seguridad |
| Alguien perdió un permiso que tenía | Se marcó a mano en su ficha: añádelo **al rol** |
| No puedes entrar en Ajustes | Le pusiste un rol a tu administrador: quítalo desde otro administrador |
