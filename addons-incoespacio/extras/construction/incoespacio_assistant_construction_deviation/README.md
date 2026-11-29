# Incoespacio: Avisos de obra que se desvía

IncoBot avisa cuando una obra se va de su coste objetivo, antes de que sea tarde (docs/asistente-avisos-desviacion.md). Un aviso por obra, con sus 3 peores partidas.

**Cuándo salta** (umbrales en IncoBot → Configuración → Tipos de aviso → Obras que se desvían):

- **Se está desviando:** la desviación de lo ejecutado pasa del −10 % y de 1.000 €, con al menos un 20 % de avance.
- **Va a perder dinero:** el margen previsto a fin de obra es negativo, aunque hoy gane.

Se tacha solo cuando la obra vuelve a estar por debajo de los umbrales.

**A quién:** al jefe de obra (el responsable del proyecto) y a los roles que se elijan en el tipo de aviso, si pueden abrir la obra. Con cifras a quien tiene Facturación; a quien no la tiene, sin importes.
