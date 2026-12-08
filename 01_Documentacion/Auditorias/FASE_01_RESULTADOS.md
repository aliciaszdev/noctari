# Fase 01 · resultados de Noctari 0.1.0

Compilación local de D&D quinta edición de 2014 preparada para revisión el 8 de diciembre de 2026. Abre la base en `05_Datos/Compendio/noctari_compendium.sqlite`.

| Resultado | Medición |
|---|---:|
| Manuales inventariados | 6 |
| Páginas de manuales analizadas | 1.682 |
| Páginas seleccionadas y procesadas por OCR | 82 |
| Páginas con texto adicional recuperado por OCR | 29 |
| Fuentes externas investigadas, descargadas y con fichas importadas | 14, 9 y 6 |
| Registros brutos de datasets externos procesados | 15.663 |
| Versiones activas | 7.317 |
| Identidades normalizadas activas | 3.905 |
| Identidades con todas sus versiones pendientes de revisión | 1.490 |
| Entidades con nombre en español e inglés | 523 |
| Alias y variantes explícitas | 3 y 124 |
| Relaciones activas entre entidades | 10.227 |
| Identidades con localizador o nombre contrastado | 871 |
| Identidades con validación documental íntegra | 0 |
| Versiones extraídas o pendientes de revisión | 3.394 |
| Mecánicas catalogadas y casos declarativos | 50 y 18 |
| Mecánicas ejecutables implementadas | 0 |
| Incidencias abiertas, incluidas 36 discrepancias de campos | 3.337 |
| Pruebas automatizadas | 11 superadas, 0 fallidas |

Las identidades normalizadas incluyen entradas provisionales. Las traducciones, relaciones, referencias, páginas y componentes de acción se cuentan por separado. Los registros brutos suman instantáneas y componentes solapados.

## Evidencia local

- [Informe generado por fuente, categoría, manual y consulta](../../05_Datos/Informes/RESULTADOS_LOCALES.md)
- [Registro de fuentes, licencias y hashes](../../05_Datos/Informes/source_registry.json) · [Historial de importaciones](../../05_Datos/Informes/import_report.json)
- [Cobertura por documento y página](../../05_Datos/Informes/coverage_report.json) · [Recuentos por categoría](../../05_Datos/Informes/catalog_counts.csv)
- [Duplicados candidatos](../../05_Datos/Informes/duplicates_report.csv) · [Discrepancias](../../05_Datos/Informes/discrepancies_report.csv) · [Faltantes](../../05_Datos/Informes/missing_records.csv)
- [Validación de SQLite](../../05_Datos/Informes/validation_report.json) · [Rendimiento y planes](../../05_Datos/Informes/performance_report.json) · [Resultados de las pruebas](../../05_Datos/Informes/test_report.json)
- [Estado de Git al cierre](../../05_Datos/Informes/git_report.json) · [Copia SQLite verificada mediante restauración](../../05_Datos/Backups/noctari_compendium-0.1.0.sqlite)
- [Bibliografía de 66 publicaciones compatibles](../../05_Datos/Informes/pending_manuals.csv) · [Investigación de fuentes](FUENTES_2014.md)

## Operación comprobada

SQLite 3.39.4 con Python 3.11.2 ocupó 40.087.552 bytes, con 23 tablas de datos o virtuales y 28 índices, incluidos los implícitos. Los lotes de una reconstrucción sumaron 6,4 segundos, una vez preparados los originales. Las once consultas representativas tuvieron medianas entre 0,07 y 0,29 ms con caché caliente y 35 repeticiones por consulta. Las comprobaciones de integridad, claves externas, edición, claves activas y campos obligatorios de las proyecciones canónicas superaron la ejecución.

Se reconstruyó la base desde los originales y se ejecutó una segunda importación. Las quince fuentes procesadas quedaron sin cambios y no se añadieron duplicados. Las pruebas verificaron reversión al fallar, reactivación de una versión anterior, restauración, búsqueda bilingüe y las progresiones de nivel 1 a 20 de las doce clases del SRD y del artífice.

## Cobertura pendiente

La extracción de los seis PDF produjo perfiles parciales, cabeceras, tablas candidatas, referencias de páginas y la tabla del artífice. Quedan campos y categorías por estructurar, candidatos por cotejar, erratas por asociar a impresiones y perfiles por consolidar. La impresión concreta de algunos PDF necesita confirmación. El ISBN de Xanathar queda pendiente. Los punteros a páginas y los resultados de OCR están disponibles por documento. Falta un inventario independiente para calcular porcentajes de cobertura.

Open5e rechazó los filtros de habilidades y servicios por documento en sus endpoints; se conservaron los detalles del fallo y se importaron descripciones de habilidad desde los ficheros autorizados del SRD 2014. Foundry, Nivel20 y 5etools se usaron como referencias con los límites descritos en el registro. Las erratas y Sage Advice quedaron como referencias locales.

## Git

El remoto público `https://github.com/aiwirepo-gif/noctari.git` estaba vacío en la consulta inicial. La rama activa es `develop` y los commits emplean Conventional Commits. El usuario autenticado por GitHub no tiene permiso de escritura en el repositorio y la prueba de push en seco devolvió HTTP 403. La versión permanece local, sin etiqueta aprobada. Los manuales, el compendio, los informes derivados, los originales, el prompt con la ruta privada y los respaldos quedan fuera del seguimiento.
