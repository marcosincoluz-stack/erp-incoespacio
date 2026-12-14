# Medir por zonas y facturas de proveedor: pasos para subirlo a producción

Lo que sube: medir por zonas en el móvil (con guardado automático), el desglose en la relación valorada y en la certificación, y los arreglos del enlace de las facturas de proveedor con su compra. Todo está en la rama `feat-medir-desglose`, que lleva también la wiki de IncoBot de `feat-wiki-uso`.

## 1. Antes de tocar producción

1. **Subir la rama y abrir el PR** a `main`. La CI tiene que salir verde: pre-commit y los tests de todos los módulos.
2. **Probar en una copia de producción.** Restaura una copia de la base, haz los pasos 2.4 a 2.6 en ella y abre una factura de proveedor y una obra. En una copia de pruebas, actualizar `incoespacio_ai_core` falló porque faltaba un menú de IncoBot; en producción IncoBot está instalado, pero hay que comprobarlo aquí y no en la base buena.
3. **Copia de seguridad** de la base y del filestore justo antes del paso 2.

## 2. En el servidor

1. `git pull` de `main`.
2. No cambia `docker-compose.yml`, `config/odoo.conf` ni `.env`.
3. `docker compose up -d --build` solo si ha cambiado la imagen. Si no, basta con el reinicio del paso 6.
4. **Actualizar** lo que ya estaba instalado:
   ```
   python scripts/update_modules.py incoespacio_construction_purchase_measure_app incoespacio_construction_certification_purchase_measure incoespacio_construction_purchase_valuation incoespacio_invoice_bill_check
   ```
   `incoespacio_ai_core` no hace falta actualizarlo: el esquema nuevo del OCR se carga al reiniciar.
5. **Instalar** los módulos nuevos (`update_modules.py` solo actualiza):
   ```
   docker exec incoespacio_web odoo -i incoespacio_construction_purchase_measure_breakdown,incoespacio_construction_certification_measure_breakdown,incoespacio_construction_purchase_valuation_breakdown,incoespacio_invoice_bill_valuation_manual,incoespacio_invoice_bill_valuation_partial,incoespacio_invoice_bill_purchase_partner -d <base> --stop-after-init --workers=0 --max-cron-threads=0 --http-port=8098
   ```
6. `docker restart incoespacio_web`.

## 3. Comprobar la configuración

- [ ] **Correo saliente.** Envía a mano una relación valorada a un correo vuestro y comprueba que llega con el PDF.
- [ ] **Buzón de facturas.** En *Ajustes > Técnico > Servidores de correo entrante*, el usuario del servidor de facturas es la **dirección completa** (`facturas@…`). Así el correo de la relación valorada pone esa dirección para responder y la factura entra sola. Si el usuario no lleva `@`, las respuestas siguen yendo a info@.
- [ ] **Tareas programadas activas** (*Ajustes > Técnico > Acciones planificadas*): «OCR IA: Procesar facturas en cola», la de Odoo que lee los buzones (*Mail: Fetchmail Service*) y «OCR correo: salud del buzón de facturas».
- [ ] **PDF.** `web.base.url` en https y fijado (`web.base.url.freeze`). Si el PDF de la relación sale en blanco o falla, pon `report.url` a `http://127.0.0.1:8069`.
- [ ] **Clave de Gemini** puesta (Ajustes del OCR).

## 4. Permisos

- [ ] Cada jefe de obra tiene la casilla **Jefe de obra** (en Proyecto) y es **responsable** de sus obras. Sin eso no le sale **Medir hoy**. Paso a paso en `docs/tutorial-roles-incobot.md`.
- [ ] Facturación tiene su grupo de siempre: con él ve la compra y la relación valorada de cada factura y puede cambiar la relación a mano.

## 5. Datos que ya hay

- [ ] **Facturas leídas antes del 4/12/2026.** No guardaron las referencias (RV y compra). Si alguna sigue en borrador sin su compra, ábrela y pulsa **Escanear con IA** para leerla otra vez.
- [ ] **Fichas de proveedor repetidas** con el mismo CIF (una con «ES» delante y otra sin él). Ya no hacen daño, porque la factura pasa a la ficha de la compra, pero conviene fusionarlas.

## 6. Piloto

Antes de usarlo en todas las obras: **una obra y 2 o 3 proveedores durante un ciclo** (se mide el 25 y se certifica el 9). Revisa cada factura que llegue: con qué compra y qué relación se enlazó, y qué avisos salieron. Todas las pruebas se hicieron con facturas inventadas; las de verdad son lo que falta por ver.

## Lo que se queda como está

- Las fotos JPG que llegan al buzón se ignoran sin avisar; el proveedor tiene que mandar PDF.
- Una factura con aviso se puede publicar; lo que se bloquea es el pago hasta el visto bueno.
- Cada factura cobra una sola relación valorada, aunque una relación sí se puede cobrar en varias facturas.
- Los abonos no se enlazan con la compra.
- No se registra la retención de garantía a proveedores. Si un proveedor la descuenta, la factura sale con el aviso «El PDF dice total X y la factura tiene Y» y se revisa a mano.
