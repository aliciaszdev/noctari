# Propuesta técnica para 01C.3

## Alcance y autorización

La extracción masiva produciría revisiones de staging para los seis manuales de Noctari. El propietario aprobaría por separado el comienzo de 01C.3 y cualquier incorporación al catálogo activo. Una incidencia editorial bloquea su candidato. La herramienta conserva con trazabilidad los demás resultados parciales en staging.

## Extracción y validación por lotes

1. Fijar un manifiesto con los SHA-256 de los ejemplares, versiones de geometría, recetas, OCR y validador. Estimar lotes por manual, páginas físicas y categorías. Disponer un modo de inventario para conocer las poblaciones antes de medir cobertura.
2. Separar caché de página y receta de extracción. La clave de página incluye el ejemplar y la página física. La receta añade la categoría, el intervalo y las versiones pertinentes. Un cambio de un extractor vuelve a preparar solo las recetas afectadas. Una hoja ajena al lote conserva su huella.
3. Preparar cada lote en una transacción de staging. Persistir candidatos, campos, localizadores, celdas, dependencias e incidencias con una clave idempotente. Publicar la revisión de staging solo si las referencias internas y las claves foráneas son válidas. Aislar los candidatos bloqueados, y conservar campos y evidencias parciales con su estado.
4. Registrar el manifiesto, duración, memoria, estado por lote y huellas anterior y posterior. Ante una interrupción, reanudar únicamente lotes incompletos. Repetir un lote completo con las mismas entradas produce la misma revisión. Un cambio de entrada genera una revisión nueva.

## Cobertura, identidad y aptitud

Mantener un inventario documental independiente por manual y categoría. Cotejar índices impresos, títulos y localizadores con la extracción, y registrar falsos positivos, negativos y denominadores. Cuando una categoría carezca de inventario independiente, presentar el recuento extraído y dejar desconocida su cobertura total.

Reconciliar por identificadores acreditados, edición, tipo, propietario y contexto. La proximidad o el nombre aportan candidaturas a revisión. Resolver coincidencias ambiguas antes de proponer una incorporación. Las claves de identidad estable y de contenido normalizado evitan duplicar filas durante reintentos o revisiones. Las variantes legítimas conservan su propio contexto y origen.

La puerta de calidad preparada en 01C.2B separa extracción, completitud, contraste, identidad, aptitud y automatización. Para una incorporación fiable se exige un perfil apto, campos esenciales contrastados, dependencias adjudicadas y cero incidencias críticas o altas abiertas incompatibles con su uso. Una prueba sobre campos aislados mide esa muestra. La validación de un perfil completo debe acreditar sus componentes y continuaciones. La ejecución de mecánicas requiere pruebas independientes.

Los [cotejos de solo lectura](../../05_Datos/Auditoria/README.md#cotejos-humanos-de-la-puerta-de-calidad) permiten ensayar un lote de perfiles con destino canónico activo. Para altas nuevas, categorías sin criterios de completitud y propietarios que solo constan como sección, la reconciliación del lote deberá especificar el destino y aportar referencias suficientes.

## Incorporación y reversión después de la aprobación

La incorporación usaría un manifiesto aprobado que fija la revisión de staging, el catálogo de destino y las filas elegibles. En una transacción SQLite, validar las claves y los destinos canónicos, crear las versiones, enlazar evidencia y relaciones, actualizar la proyección activa y escribir un registro reversible con los valores anteriores. Confirmar el lote tras comprobar integridad, claves foráneas y unicidad. Un fallo revierte la transacción completa.

La reversión se aplica por lote con comprobación previa del estado actual. Si un lote posterior depende de esas filas, resolver la dependencia antes de revertir. Recuperar la proyección y los vínculos anteriores, y conservar la revisión, el manifiesto y la evidencia de ambas operaciones.

## Base documental y base de ejecución

Mantener la disposición actual durante este cierre evita una migración de arquitectura. Para una fase futura conviene medir el crecimiento de páginas, localizadores y revisiones al procesar manuales completos, así como tiempos de respaldo y consultas de juego. Una base documental separada puede reducir el tamaño y el acoplamiento del catálogo de ejecución. Añade el coste de transportar manifiestos, verificar integridad entre archivos y orquestar restituciones. El criterio de decisión sería un ensayo reproducible, con consultas y recuperación comparables. La separación requeriría su propio diseño y aprobación.
