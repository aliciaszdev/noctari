# Propuesta de almacenamiento de Noctari

La copia de entrada ocupa 411.754.496 bytes. Tras la extracción y dos correcciones selectivas, la base de trabajo ocupa 819.912.704 bytes y conserva las tres revisiones de staging. El informe de rendimiento mide el espacio por tabla e índice, el pico de memoria y cinco mediciones de consultas paginadas. Las operaciones de extracción que comparten extractor tienen un tiempo conjunto por familia.

La preparación se beneficia de conservar geometría, fuentes y revisiones por separado del catálogo de uso frecuente. Se propone evaluar tres archivos SQLite en una fase autorizada:

1. **Documental.** Fuentes, edición, huellas, anclajes, candidatos, cotejos y revisiones reproducibles.
2. **Ejecución.** Identidades canónicas y versiones aprobadas, etiquetas, índices de consulta y relaciones aprobadas. Cada versión referencia el identificador de fuente, revisión y decisión e incluye la huella del manifiesto de evidencia.
3. **Campañas.** Estado mutable y referencias por ID y versión del compendio. Una campaña puede retener su versión aceptada hasta que el propietario decida actualizarla.

Medir los tres archivos frente a la base actual con consultas, restauración y verificación de referencias de partida. Para preservar trazabilidad entre archivos, usar un manifiesto de publicación versionado con huellas verificables, referencias estables y un registro de decisiones. Validar todas las referencias antes de publicar, probar restauraciones conjuntas y conservar el manifiesto de cada lote revertido. Esta fase mantiene la disposición física actual.
