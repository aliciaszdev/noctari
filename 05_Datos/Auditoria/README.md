# Noctari Auditor

Ejecuta controles de auditoría independientes sobre las bases locales de Noctari. Usa la biblioteca estándar de Python 3.11. SQLite abre las bases y los respaldos con `mode=ro` y las conexiones de consulta activan `query_only`. Los filtros se aplican mediante vistas temporales en memoria. El auditor no importa los extractores ni ejecuta migraciones o reparaciones.

## Auditoría completa

Ejecutar desde la raíz del repositorio. La opción de pruebas requiere el entorno de Noctari con sus dependencias instaladas.

```powershell
& .venv/Scripts/python.exe -X utf8 05_Datos/Auditoria/audit.py --phase 01C2B --mode full --run-tests
```

La suite usa la base activa, el respaldo `antes-fase-01c2b.sqlite` y la última revisión de 01C.2B. Consulta las referencias de ramas en GitHub. Con `--offline`, el control remoto queda en `SKIPPED`. Sin `--run-tests`, se adjunta el informe local de pruebas disponible y se informa si carece de vínculo con el commit.

| Opción | Uso |
|---|---|
| `--phase 01C2B` o `--suite AUD-01C2B` | Selecciona la suite. Admite también `01`, `01B`, `01C1`, `01C2` y `01C2A`. |
| `--db ruta` y `--baseline ruta` | Selecciona SQLite y su copia anterior. Las suites históricas usan por defecto sus copias de cierre y el comparador de la fase correspondiente. |
| `--revision latest` | Admite también el identificador completo o un prefijo unívoco en 01C.2A. |
| `--manual phb --category spell` | Acota las consultas documentales de 01C.2 y 01C.2A. Integridad, esquema, catálogo, Git e inventario de revisiones mantienen alcance global. El filtro por categoría conserva la cobertura física del manual. |
| `--severity critical --severity high` | Selecciona gravedad de controles. Las consultas descriptivas conservan su propio registro de severidades. |
| `--mode quick` | Inventario, integridad rápida y principales comprobaciones de alcance. |
| `--mode regression` | Casos congelados y controles básicos de integridad. |
| `--format all` | Genera JSON, Markdown, HTML y, para 01C.2A, el paquete externo. `json`, `md` y `html` seleccionan una salida. |
| `--references ruta` | Carpeta con las referencias privadas de 01C.2 y 01C.2A. Predeterminada en `05_Datos/Informes`. |
| `--tests ruta` o `--run-tests` | Adjunta evidencia JSON o ejecuta la suite de pruebas en un proceso separado. |

```powershell
& .venv/Scripts/python.exe -X utf8 05_Datos/Auditoria/audit.py --suite AUD-01C2A --mode regression --manual tce --category table --offline
```

## Informes y códigos de salida

Cada ejecución crea un directorio con fecha UTC en `05_Datos/Auditoria/reports/`. Abre `audit.html` en el navegador para filtrar incidencias y comprobaciones. Los localizadores enlazan a la página del PDF si el ejemplar local coincide con el SHA-256 de origen. El panel muestra los últimos dictámenes completos de las fases con historial JSON.

- `audit.json` conserva las sentencias de consulta, todas las filas, los valores y los localizadores. Es material local.
- `audit.md` resume el dictamen, la ejecución comparable anterior, las discrepancias y las limitaciones.
- `AUDIT_REVIEW_01C2A.md` conserva los recuentos, los casos y una fila por resultado SQL. Las cadenas documentales extensas se sustituyen por indicadores de longitud o recuento. Los valores breves de diagnóstico y los localizadores se conservan para el cotejo. El propietario decide si comparte el archivo.
- 01C.2B genera `AUDIT_REVIEW_01C2B.md`, la comparativa con 01C.2A, el informe de pruebas, el de rendimiento y la cola con recortes locales cuando hacen falta. PyMuPDF permite renderizar los recortes. Las referencias nuevas y sus huellas se detallan en [v1.json](baselines/v1.json).
- Para la revisión de cierre, el auditor usa `antes-cierre-01c2b.sqlite` y genera `AUDIT_REVIEW_01C2B_FINAL.md` y `COMPARATIVA_01C2B_FINAL.json`. La puerta de calidad es de solo lectura y muestra decisiones independientes por perfil, campo y dependencia.

| Código | Significado |
|---:|---|
| 0 | Apta para revisión o apta con observaciones. |
| 2 | Bloqueada por un fallo crítico o alto. |
| 3 | Pendiente de comprobaciones manuales, controles omitidos o alcance parcial. |
| 4 | Error al leer insumos, preparar la auditoría o escribir informes. |

Los estados de calidad son `PASS`, `FAIL`, `WARNING`, `SKIPPED` y `MANUAL_REVIEW`. `EXECUTED` cuenta consultas descriptivas y `SUPERSEDED` conserva el resultado de una expectativa histórica con reemplazo documentado. La aprobación corresponde al propietario.

## Referencias y extensión

La política [v1.json](baselines/v1.json) fija las huellas SHA-256 de las migraciones, los recuentos publicados, la historia Git y las referencias documentales. Conserva los archivos privados `phase01c2_reference.json` y `phase01c2a_reference.json` en el almacén local. La suite evalúa 42 casos de 01C.2, cuatro secuencias de lectura y 30 casos de 01C.2A. Los archivos privados conservan sus bytes originales. Una huella que no coincide produce un fallo. Su ausencia deja la evaluación como omitida.

Los criterios de esta primera versión incluyen equivalencia racional para el desafío de una criatura y verificación de ausencia solo para campos opcionales con otro control positivo en la misma ficha. En `AUD-01C2A` se repiten los casos históricos también sobre la revisión seleccionada. El esquema y las filas previas se comparan directamente con el respaldo de cada fase. En 01B se conserva la población previa y la ampliación se registra como tal.

Para extender la suite, añade un control con ID estable en `checks/` y regístralo en el punto de entrada o en `suites/`. Versiona los cambios de criterio en Git, actualiza la política con evidencia independiente y documenta el cambio en el historial del proyecto. Conserva la [matriz C2-011 a C2-072](../../01_Documentacion/Auditorias/MATRIZ_C2_011_072.md). Cada fila pendiente requiere el enunciado original.

Las mediciones de extracción proceden de ejecuciones locales registradas. El auditor mide su propio tiempo, memoria y consultas, y coteja las trazas de caché. Los controles que requieren lectura del ejemplar o una traza selectiva histórica siguen pendientes hasta disponer de esa evidencia.
