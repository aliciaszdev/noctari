# Noctari · Auditoría de la fase 01C.1

## A. Resumen ejecutivo

La fase consolida 61 identidades históricas, distingue 53 contextos y reclasifica ocho encabezados y 40 fragmentos de una tabla de equipo. Los nueve conjuros identificados en AUD-009 como carentes de español tienen ahora una denominación cotejada. Se conservaron los 12.547 registros activos, sus versiones históricas, relaciones y evidencias.

## B. Migración del repositorio

El remoto anterior era `https://github.com/aiwirepo-gif/noctari.git`. El nuevo remoto oficial de lectura y escritura es `https://github.com/aliciaszdev/noctari.git`. La consulta inicial de ambos extremos no anunció ramas ni etiquetas. La simulación de escritura en el nuevo destino fue aceptada. Se revisaron las rutas y contenidos versionados a lo largo de los seis commits iniciales, incluidos los patrones de credenciales, y se sincronizaron `develop` en `31fbc89` y `restore/pre-fase-01b` en `886f094`. Una segunda consulta de GitHub devolvió ambos commits.

El antiguo intento con HTTP 403 se conserva en su auditoría histórica. Las referencias operativas están en README, AGENTS, CHANGELOG, el estado del proyecto y la documentación de arquitectura. El prompt original se conserva localmente. El historial inicial carecía de etiquetas.

## C. Estado inicial y respaldo

La comprobación SQL confirmó las cifras principales de AUD-001 a AUD-014. Las 11.872 relaciones de la auditoría corresponden a versiones activas. La tabla completa contiene además cinco relaciones históricas. Las 5.673 identidades activas se derivaban de 5.683 IDs históricos. Los 12.547 registros activos incluían fichas de origen, cabeceras, localizadores y referencias.

Se abrió una copia consistente de SQLite de 64.110.592 bytes. La copia previa se llama `antes-fase-01c1.sqlite`, conserva las migraciones 001–003 y tiene SHA-256 `4ee48c97cb8c938f24d6aa8fd98a8a952164872e8870d48ff77d11e7df62762f`. `integrity_check` devolvió `ok` y `foreign_key_check` devolvió cero filas. `restore/pre-fase-01c1` es el punto local de restauración de código en `31fbc89`.

## D. Problemas encontrados

| Gravedad | Problema comprobado | Evidencia |
|---|---|---|
| Alta | Encabezados generales visibles como dotes, subclases o herramientas, y filas de equipo de aventureros registradas como armas. | Manual del Jugador, Tasha y Xanathar. Localizadores por decisión en SQLite y en el informe local. |
| Alta | Homónimos agrupados sin propietario o capítulo. | Secciones de clase del DRS 5.1 y rasgos de raza de Open5e. |
| Alta | Dos identidades por idioma para conjuros y equipo equivalente. | Manuales autorizados, DRS 5.1 y contraste mecánico con las fuentes estructuradas de 2014. |
| Media | Cabeceras truncadas, errores de extracción y variantes interpretadas como versiones independientes. | Cotejo de páginas y de claves originales de Open5e, y revisión del rótulo partido del perfil de MPMM. |
| Media | Incidencias activas sin vínculo de versión. | Localizadores existentes en `issue`. En 64 casos coinciden de forma exacta con una clave activa de la misma fuente. |

## E. Decisiones de arquitectura

Se eligió una capa relacional sobre los registros originales. Reasignar físicamente claves habría obligado a reescribir evidencias, relaciones, etiquetas y datos de importaciones anteriores. La capa almacena redirecciones, clasifica cada registro y conserva las asignaciones por contexto. La búsqueda agrupa por identidad resultante. La [documentación de identificación](../Arquitectura/IDENTIDADES.md) define los tipos, la confianza y la reversión.

## F. Cambios y piloto

- Los nueve conjuros sin español se vincularon con sus identidades locales. Se consolidó también el duplicado de Indetectable. Los originales conservan la grafía de extracción y la etiqueta acreditada queda disponible para búsqueda. Se cotejaron los casos de Ola atronadora, Paso brumoso, Curar heridas, Silencio y Conjurar animales.
- Se separaron los registros de Puntos de golpe, lanzamiento de conjuros, trucos, espacios y equipo por propietario o capítulo. Se conservaron la visión en la oscuridad de cada raza cuando la fuente la identifica, la resistencia enana y la nomenclatura cotejada de Furia del bárbaro.
- Se distinguieron la ficha de Aboleth y sus componentes de guarida. El Drow del Manual de Monstruos sigue siendo una criatura distinta del Espadachín de las sombras drow. El PDF local de MPMM conserva el perfil revisado y el índice del editor identifica la edición anterior. Se incorporó el título inglés como referencia editorial. [Índice de criaturas de D&D Beyond](https://www.dndbeyond.com/monsters?filter-search=Shadow&sort=-cr)
- Se contrastaron armas, armaduras, escudo y ocho familias o fichas de objetos mágicos. Las 120 parejas familia/equipo base se apoyan en 240 registros de dos conjuntos Open5e. La familia `vicious-weapon` conserva 37 configuraciones por arma base. Las opciones de daño que requieran una elección posterior se mantienen en el ámbito de su fuente.
- Se añadieron nombres acreditados de estados, habilidades, tipos de daño, sentidos, tamaños, características, escuelas, herramientas, descansos y movimientos. Un nombre acreditado lleva su fuente y localizador. Las formas comunitarias y las etiquetas históricas siguen registradas.
- Las 64 incidencias con referencia inequívoca tienen vínculo en `canonical_issue`. Las 3.129 abiertas y las 208 resoluciones previas permanecen en el historial.

## G. Migración

`004_identity.sql` añade el historial de ejecuciones, las decisiones, sus referencias y las vistas de consulta. La huella verificada es `8db730d70550403ec658e92166d954a1bb18d24e5db845fd163e79a79dce9642`. Se probó la instalación sobre la copia 003 y desde un esquema vacío. `identity revert` vuelve a la lectura con IDs históricos; restaurar la copia previa recupera además el esquema 003. El catálogo mecánico continúa en 0.2.0 y el compendio está en 0.3.0 de desarrollo.

## H. Métricas comparativas

| Indicador | Inicial | Final | Diferencia |
|---|---:|---:|---:|
| Identidades visibles según el catálogo correspondiente | 5.673 | 5.618 | −55 |
| IDs históricos almacenados | 5.683 | 5.683 | 0 |
| Registros de origen activos | 12.547 | 12.547 | 0 |
| Registros de origen inactivos | 53 | 53 | 0 |
| Identidades con nombre en español | 2.995 | 3.061 | +66 |
| Identidades bilingües | 672 | 847 | +175 |
| Conjuros solo en inglés | 9 | 0 | −9 |
| Conjuros solo en español | 181 | 171 | −10 |
| Nombres acreditados añadidos a la capa | 0 | 130 | +130 |
| Duplicados confirmados y redirigidos por la fase | 0 | 61 | +61 |
| Contextos explícitamente separados | — | 53 | — |
| Encabezados y fragmentos reclasificados | — | 48 | — |
| Configuraciones legítimas familia/equipo | — | 120 | — |
| Componentes, referencias y localizadores clasificados | — | 3.267 | — |
| Decisiones con confianza ambigua | — | 205 | — |
| Relaciones activas | 11.872 | 11.872 | 0 |
| Evidencias por campo | 122.035 | 122.035 | 0 |
| Incidencias abiertas | 3.129 | 3.129 | 0 |
| Incidencias abiertas con registro identificado | 0 | 64 | +64 |
| Tamaño de SQLite en bytes | 64.110.592 | 75.821.056 | +11.710.464 |

Los guiones indican que la dimensión carecía de recuento comparable en el esquema 003. Las configuraciones miden parejas familia/equipo, mientras que los 124 enlaces históricos de `variant` cuentan afirmaciones de fuente y variantes de otras categorías. La columna de componentes excluye perfiles, alias y fichas parciales.

## I. Pruebas e integridad

24 pruebas superadas tras la reconciliación, con cero fallidas y cero omitidas. El piloto verificó recuperación de la copia, equivalencias, denominaciones, referencias, perfiles distintos, clasificación, búsqueda inserción/actualización/reversión, integridad FTS5, reimportación y reversión. Una reaplicación del mismo plan dejó intacta la última ejecución. `PRAGMA integrity_check` devolvió `ok` y `PRAGMA foreign_key_check` devolvió cero filas.

La comparación bidireccional de las 24 tablas originales produjo cero diferencias de fila. Se comprobaron también los IDs tipados en los JSON de registros, casos e inventarios, con cero referencias nuevas pendientes. El núcleo permanece con 51 mecánicas, 19 casos declarativos, 11 identidades con casos y cero fichas íntegramente validadas o automatizadas.

## J. Rendimiento

El comando `identity-report --measure-imports` reproduce la comparación. Las mediciones por consulta usan 30 repeticiones y muestran medianas. Abrir una conexión nueva no controla la caché del sistema operativo. La compilación de referencia usa el mismo flujo y fuentes con la reconciliación deshabilitada.

| Consulta | 01B reutilizada | 01C.1 reutilizada | 01B conexión nueva | 01C.1 conexión nueva |
|---|---:|---:|---:|---:|
| Identidad y registros de origen | 0,078 ms | 0,081 ms | 1,196 ms | 1,441 ms |
| Relaciones entrantes | 0,132 ms | 0,161 ms | 1,113 ms | 1,508 ms |
| Variantes/configuraciones del arma mágica | 0,089 ms | 0,112 ms | 1,043 ms | 1,308 ms |
| Búsqueda en español | — | — | 1,819 ms | 2,533 ms |
| Búsqueda en inglés | — | — | 1,967 ms | 2,678 ms |

La consulta de armas recupera 37 enlaces históricos y 74 registros de las dos fuentes reconciliadas. La previsualización tuvo una mediana de 635 ms con un pico de unos 82 MB de asignaciones Python al medirla con `tracemalloc`. La compilación llevó 29,91 s sin la reconciliación y 31,15 s con ella. La reimportación de 5e Bits llevó 3,04 s y 3,96 s respectivamente. El catálogo reconstruido reprodujo los 12.547 registros activos con los mismos IDs canónicos, huellas y clases de registro. La reimportación mantuvo su plan sin cambios. Los planes indexados y las mediciones se guardaron en `phase01c1_performance.json` y `phase01c1_import_performance.json`.

## K. Incidencias pendientes

De los 171 conjuros solo en español, 54 tienen candidatos ambiguos y 117 requieren evidencia inglesa adicional. Hay 205 decisiones ambiguas en el conjunto, 40 relaciones entrantes que necesitan resolver el contexto y 1.797 registros activos pendientes de clasificación estructural. Figuran además candidatos de OCR y nombres incompletos sin evidencia suficiente para corregirlos. Las competencias, reglas generales, recursos y otras categorías conservan huecos de nomenclatura. Las incidencias pendientes incluyen diagnósticos debatibles, diferencias documentales legítimas y registros sin correspondencia. El perfil completo de la edición anterior de Drow Shadowblade sigue pendiente de acceso local.

## L. Archivos y entrega

- Publicación de código y esquemas en `05_Datos/Importadores`, `05_Datos/Esquemas` y `05_Datos/Migraciones`. Validaciones, SQL y pruebas en `05_Datos/Validaciones` y `07_Pruebas`.
- Documentación del proyecto en AGENTS, README, CHANGELOG y `01_Documentacion`. Operación y restauración en `05_Datos/README.md`.
- Entrega local de la base, copias `antes-fase-01c1.sqlite` y `noctari_compendium-0.3.0.sqlite`, copia del prompt y los informes `phase01c1_*.json`. Los informes enumeran inventarios, equivalencias, decisiones, encabezados, contextos, variantes, componentes, traducciones, errores de extracción, incidencias, comprobaciones y tiempos. No se eliminaron archivos versionados.

## M. Estado de Git

`fase/01c1` parte de `31fbc89` y es el ref de entrega. El extremo remoto y el commit exacto pueden consultarse con `git ls-remote --heads origin fase/01c1`. `develop` y `restore/pre-fase-01b` conservan los commits de la transferencia inicial. El resumen local de sincronización registra los hashes tras el envío.

## N. Verificación independiente

Abrir la base activa en DBeaver como SQLite y ejecutar las 31 sentencias de [AUDITORIA_01C1.sql](../../05_Datos/Validaciones/AUDITORIA_01C1.sql). Los comentarios de las consultas indican los criterios, las cifras iniciales y los resultados esperados. El archivo fue ejecutado completo en una conexión de solo lectura.

## O. Preparación

La reconciliación técnica, la recuperación y las verificaciones reproducibles están disponibles para revisión. Los casos explícitamente pendientes necesitan evidencia adicional y conservan sus identificadores. La aplicación y la fase 01C.2 quedan a la espera de la validación del propietario.
