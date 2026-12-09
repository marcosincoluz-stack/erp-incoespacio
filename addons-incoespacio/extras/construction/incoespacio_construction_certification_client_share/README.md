# Incoespacio - Obra con varios clientes

Una obra puede ser de varios clientes, cada uno con su % (por ejemplo 50/50).

- **Presupuesto**: pestaña «Clientes de la obra». Vacía = un solo cliente, como siempre.
  Al añadir otro cliente, el principal entra solo con el % que falta. Botón «Repartir a partes iguales».
  Los % suman 100 y el cliente principal tiene que estar.
- **Certificación**: copia el reparto al crearse y se puede cambiar hasta facturar.
  La pestaña «Reparto entre clientes» enseña la base, la retención, el IVA y el total de cada uno.
- **Facturar**: una factura por cliente con las mismas partidas. Se reparte la cantidad, no el precio,
  así lo facturado contra el presupuesto sigue cuadrando; el último cliente se queda el resto del redondeo.
- **Devolver retención**: una factura por cliente con lo que se le retuvo.
- **PDF** de certificación y de presupuesto: una copia completa por cliente con el cuadro
  «Corresponde a X (50 %)». El icono PDF de cada fila saca solo ese cliente.

Dependencias: incoespacio_construction_certification, incoespacio_construction_certification_nav,
incoespacio_construction_print_layout.
