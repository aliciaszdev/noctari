# Operación del compendio

Usa los comandos de PowerShell del [README](../README.md) para crear el entorno. En los ejemplos, `$python` designa el ejecutable del entorno y `$noctari` el script.

| Comando | Resultado |
|---|---|
| `register` y `migrate` | Instalan el esquema registrado y las definiciones de fuentes. |
| `download [fuentes] [--open5e]` | Descarga los originales permitidos con hash y sello de adquisición. Los JSON de GitHub se fijan por commit. |
| `inventory` o `extract` | Localiza PDF, calcula su hash, inventaría páginas, marcadores, tablas candidatas, capítulos y cabeceras. |
| `extract --ocr` | Usa PyMuPDF con Tesseract y los idiomas `spa` y `eng` instalados en el equipo. |
| `extract --windows-ocr` | Aplica el OCR local de Windows en español a páginas con texto escaso. Invoca el script del proyecto en un proceso temporal de PowerShell con la política de ejecución de ese proceso ajustada. |
| `normalize` | Genera lotes de preparación y simula la aplicación en una copia temporal. |
| `import [fuentes]` | Importa lotes por fuente y registra incidencias e historial. La importación sin argumentos procesa el conjunto local. |
| `import --dry-run` | Simula con una copia temporal de la base y deja intactos la base y el registro de importación. |
| `update` | Reaplica el flujo de importación a los originales y extracciones disponibles. |
| `rebuild` | Compila un SQLite temporal, lo valida y conserva un backup antes de promover la base reconstruida. |
| `enrich [--section external|manuals|all]` | Añade la ampliación 01B de forma incremental y conserva las versiones iniciales. |
| `phase-report [--baseline RUTA]` | Compara contra la copia previa y genera los informes de inventario, completitud, traducción y destino de filas. |
| `validate` y `report` | Ejecutan las comprobaciones y generan recuentos, cobertura, incidencias, historial y resultados de rendimiento. |
| `search "texto" --lang es --limit 30 --offset 0` | Consulta por palabras en español, inglés o ambos. FTS5 también indexa descripciones disponibles. |

Para registrar un nuevo PDF, usa un ID en `Esquemas/manuals.json` y una fuente del mismo ID en `Esquemas/sources.json`. Confirma la edición, el desplazamiento de páginas y la licencia antes de extraerlo. Conserva una edición distinta con un identificador y regla de detección propios. Los extractores de tablas específicos de una edición deben verificar encabezados y dimensiones.

## Copia y restauración

```powershell
& $python -X utf8 $noctari backup "05_Datos/Backups/compendio-0.1.0.sqlite"
& $python -X utf8 $noctari --db "05_Datos/Backups/restaurado.sqlite" restore "05_Datos/Backups/compendio-0.1.0.sqlite"
& $python -X utf8 $noctari --db "05_Datos/Backups/restaurado.sqlite" validate
```

La restauración exige un destino nuevo. Para activar una copia validada, cierra DBeaver y cualquier conexión de escritura y conserva la anterior antes del cambio. Para actualizar una descarga fija, registra el nuevo commit en el manifiesto y archiva los originales previos en un directorio con versión. Los cambios de contenido en una URL se notifican antes de reemplazar un original.

En DBeaver se puede consultar `current_entity` para nombres preferidos, `entity_version` para los perfiles de cada fuente y `field_evidence` para campos y localizadores. Las relaciones y acciones se consultan por `version_id`. `Esquemas/schema.sql` reúne las migraciones 001–003.

`enrich` usa la extracción base y un nuevo recorrido de los PDF en el equipo. `update` y `rebuild` reproducen ambas etapas. Para repetir solo 01B sobre la base actual, ejecuta:

```powershell
& $python -X utf8 $noctari enrich
& $python -X utf8 07_Pruebas/run_tests.py
& $python -X utf8 $noctari report
& $python -X utf8 $noctari phase-report
```

Consulta `source_review` para el destino de cada fila externa y `manual_inventory` para las correspondencias con el índice. `open5e_feature_levels` y `open5e_creature_resources` proyectan componentes asociados a sus entidades. `issue_resolution` guarda la referencia que permitió cerrar cada aviso determinista.

```sql
SELECT e.name_es, e.name_en, v.source_id, s.level, s.range_text, v.page_printed
FROM current_entity e
JOIN entity_version v ON v.entity_id = e.id AND v.active
JOIN spell s ON s.version_id = v.id
WHERE e.id = 'spell:misty-step'
ORDER BY v.source_id;
```

El informe legible de la compilación se genera en `Informes/RESULTADOS_LOCALES.md`. El comando `07_Pruebas/run_tests.py` registra los resultados de la suite local para que `report` los incorpore.
# Reconciliación de identidades 01C.1

La migración 004 añade la capa de consulta reconciliada. Las migraciones anteriores conservan sus huellas. Se puede inspeccionar la previsualización, aplicar la política o retirar su efecto. `import`, `update`, `rebuild` y `enrich` vuelven a evaluar la política con las fuentes presentes.

```powershell
$python = ".venv/Scripts/python.exe"
$noctari = "05_Datos/Importadores/noctari.py"
& $python -X utf8 $noctari migrate
& $python -X utf8 $noctari identity preview --output 05_Datos/Informes/phase01c1_preview.json
& $python -X utf8 $noctari identity apply
& $python -X utf8 $noctari identity-report
& $python -X utf8 07_Pruebas/run_tests.py
```

`identity revert` retira la vista reconciliada y deja un registro de la reversión. `identity apply` vuelve a materializar la política vigente sobre los registros originales. Para restaurar el archivo de la fase 01B, ejecuta `noctari.py --db <archivo-nuevo> restore 05_Datos/Backups/antes-fase-01c1.sqlite`; el destino debe ser nuevo. Conserva el informe de previsualización local, pues incluye identificadores y referencias de las fuentes.

La comparación usa la copia previa a 01C.1 de forma predeterminada. Se puede elegir otra con `identity-report --baseline <archivo>`. Añade `--measure-imports` para repetir la compilación comparativa, reimportar 5e Bits y comprobar la equivalencia del catálogo reconstruido. Las [consultas de DBeaver](Validaciones/AUDITORIA_01C1.sql) permiten verificar métricas y decisiones en SQLite.

## Preparación de PDFs · 01C.2

```powershell
& $python -X utf8 $noctari pdf-stage inventory
& $python -X utf8 $noctari pdf-stage pilot
& $python -X utf8 $noctari pdf-review xge 75 --output 05_Datos/Informes/phase01c2_review_xge75.json
& $python -X utf8 $noctari pdf-report --reference 05_Datos/Informes/phase01c2_reference.json
& $python -X utf8 07_Pruebas/run_tests.py
```

`pdf-stage pilot phb tce` repite solo los manuales seleccionados. `pdf-review` acepta `--overlay 05_Datos/Informes/Privados/revision.png` y `--ocr-language es-ES` para un contraste local. Guarda siempre el JSON con texto en `05_Datos/Informes` y las imágenes protegidas en su subcarpeta `Privados`. La reconstrucción ordinaria del compendio conserva una copia anterior del archivo completo y permite regenerar el área de preparación con `pdf-stage`.

La [arquitectura](../01_Documentacion/Arquitectura/EXTRACCION_PDF.md) explica la migración, la recuperación y las dependencias. Las [consultas de DBeaver](Validaciones/AUDITORIA_01C2.sql) son de solo lectura. Las pruebas publicadas generan páginas y registros sintéticos. El piloto sobre manuales protegidos se ejecuta localmente y la referencia de evaluación se guarda fuera del repositorio.

## Reextracción con validación · 01C.2A

```powershell
& $python -X utf8 $noctari pdf-audit
& $python -X utf8 07_Pruebas/run_tests.py
```

`pdf-audit` usa `05_Datos/Backups/antes-fase-01c2a.sqlite` como referencia. Conserva las tablas históricas y añade una revisión local con la migración 006. Reutiliza geometría y candidatos ya calculados. `--no-cell-ocr` deshabilita el OCR puntual de celdas en Windows. El inventario de incidencias y la evaluación detallada se guardan en `05_Datos/Informes/phase01c2a_*.json`.

La [auditoría 01C.2A](../01_Documentacion/Auditorias/FASE_01C2A_VALIDACION.md) identifica los resultados y los criterios pendientes. Las [consultas SQL](Validaciones/AUDITORIA_01C2A.sql) permiten comparar ambas revisiones sin escribir en la base.
