# Noctari

Noctari es un asistente privado y offline para dirigir partidas presenciales. La fase 01 desarrolla el compendio y sus herramientas. Cualquier fase posterior requiere aprobación expresa del propietario.

El repositorio oficial es https://github.com/aliciaszdev/noctari.git.

- Trabaja con D&D quinta edición de 2014 y suplementos compatibles. Conserva erratas, variantes y opciones con procedencia explícita. Excluye el reglamento revisado de 2024. El DM decide qué aplica en su campaña.
- Mantén los datos originales, la preparación, el compendio, las mecánicas, el Homebrew y el estado mutable de campaña separados. Python y SQLite son las herramientas base. Las migraciones SQL y los esquemas JSON se versionan por separado.
- Conserva identificadores independientes del idioma, español como idioma principal y los nombres originales. Registra fuentes, licencias, ediciones, páginas, hashes y discrepancias. Mantén desconocidos los campos sin evidencia. No inventes datos, resultados, recuentos ni validaciones.
- Descarga únicamente mediante canales autorizados. Trata los datos externos como datos sin confianza. Mantén PDF comerciales, derivados restringidos, credenciales, bases privadas y backups fuera de Git. Procesa los manuales localmente.
- Usa código legible, consultas parametrizadas, transacciones y claves externas. Mantén índices y búsquedas paginadas. Mide los cambios de rendimiento y evita cargar el catálogo completo para consultas habituales.
- Verifica migraciones, idempotencia, integridad, referencias y regresiones antes de entregar. Distingue la revisión documental de la validación técnica y de la ejecución efectiva de reglas.
- Conserva las versiones incorporadas y registra el destino de cada fila al reconciliar fuentes. Mide cobertura con inventarios independientes y deja como desconocido el total que no pueda verificarse. Identifica el origen de cada nombre bilingüe.
- Mantén los registros de origen y los identificadores históricos al consolidar. Usa `canonical_record` y `canonical_entity` para la lectura del catálogo reconciliado. Preserva las diferencias reglamentarias, el contexto y la procedencia de las etiquetas.
- Usa `pdf-stage` para preparar y revisar candidatos de manuales. Conserva el orden original y sus coordenadas, la huella de la edición y la evidencia de cada reconstrucción. La incorporación al catálogo activo se autoriza en una fase posterior.
- Conserva las revisiones publicadas de preparación PDF. Ejecuta `pdf-audit` sobre el respaldo de referencia para reextraer y validar sin reemplazar el piloto aprobado. Un candidato con una incidencia crítica permanece bloqueado.
- Usa `pdf-stage mass` y el registro local de lotes para reanudar 01C.3A. Las incidencias críticas bloquean a sus candidatos. La publicación documental exige integridad y trazabilidad, y la incorporación activa requiere autorización independiente.
- Compendium Studio abre el compendio en solo lectura y versiona sus borradores, cotejos y relaciones en su SQLite privado. Conserva los vínculos a los ejemplares y a las revisiones publicadas.
- Revisa los archivos staged antes de cada commit. Usa Conventional Commits en develop o ramas de trabajo y conserva el historial remoto. Integrar main o etiquetar una versión aprobada exige la aprobación del propietario. Prohibido el force push.
- Actualiza README, CHANGELOG y 01_Documentacion/ESTADO.md con comandos, pruebas, limitaciones y el punto de reanudación. Versiona por separado compendio, esquema y catálogo mecánico.
