# Noctari · Auditoría de la fase 01C.2

## A. Resumen ejecutivo

Se inventariaron los seis manuales locales y sus 1.682 páginas. La extracción especializada se ejecutó sobre 153 páginas de piloto. Produjo 584 candidatos y componentes de preparación, 14 tablas, 1.271 celdas y 15.738 localizadores con valores recuperables. El compendio activo conserva la información validada en 01C.1.

## B. Estado inicial

La rama `fase/01c2` parte exactamente de `ff205fd1351fe9767843d5fb139413ad1d4da30c`, verificado también en `origin/fase/01c1`. Se restauró de prueba una copia consistente de la base anterior de 75.821.056 bytes. `antes-fase-01c2.sqlite` tiene SHA-256 `2d5fc826be84d9b000666f57422e747648f41fdc575fce002fd00dae18b8aa1a`. Pasaron las 24 pruebas de partida y ambos controles de SQLite.

## C. Diagnóstico

El flujo anterior tomaba líneas tipográficas y separaba columnas por el punto medio. Las cabeceras de conjuros recuperaban nivel, escuela y cuatro campos básicos, pero podían perder líneas de la descripción y del lanzamiento a nivel superior al terminar la columna. La extracción de criaturas usaba CA y PG como anclajes con acciones limitadas por la región. Los inventarios editoriales contaban títulos y el equipo podía arrastrar filas de otra columna. Los valores de las 122.035 evidencias anteriores estaban vacíos en `field_evidence.value`. La nueva evidencia mantiene un vínculo explícito entre el valor y las regiones de origen.

## D. Tecnología

Se mantuvieron Python 3.11.2, SQLite 3.39.4 y PyMuPDF 1.26.7. PyMuPDF permitió cotejar una misma coordenada entre texto, retícula y renderizado. Se verificó el OCR local de Windows en español con coordenadas de palabras. Tesseract y `pdfplumber` no estaban instalados. Las dependencias y sus usos se documentan en la [arquitectura](../Arquitectura/EXTRACCION_PDF.md).

## E. Arquitectura implementada

`pdf_document`, `pdf_page` y `pdf_block` guardan huella, paginación, fuentes, geometría, imágenes y órdenes de lectura. `pdf_inventory` distingue título editorial, mención y anclaje geométrico. Los extractores emiten candidatos, tablas y evidencias en el esquema 005. La resolución lee los registros y nombres de 01C.1. La revisión local muestra una página a la vez con los posibles errores y los candidatos enlazados.

## F. Inventario físico

| Manual | Páginas analizadas | Páginas de piloto | Candidatos y componentes |
|---|---:|---:|---:|
| PHB | 324 | 68 | 393 |
| DMG | 325 | 15 | 65 |
| MM | 354 | 21 | 25 |
| MPMM | 291 | 10 | 10 |
| XGE | 193 | 22 | 53 |
| TCE | 195 | 17 | 38 |
| Total | 1.682 | 153 | 584 |

El análisis produjo 169.001 bloques. Detectó dos regiones en 1.358 páginas, incluidas 84 con bloques que cruzaban la separación. Detectó tres o cuatro regiones en 15 páginas. Hubo 64 páginas sin texto y 82 que merecen inspección por texto escaso o dañado, incluidas cubiertas y páginas principalmente visuales. Los recuentos describen la detección geométrica, con estados de numeración observada e inferida por separado.

## G. Extractores especializados

- Conjuros y criaturas. Recuperación de campos de cabecera, párrafos, atributos, fases de acciones, escalado e indicios mecánicos. Las referencias y fórmulas dudosas conservan el bloque original.
- Clases, subclases y razas. Rasgos y secciones con contexto y ámbito documental. Las dos progresiones de 20 niveles del piloto conservan celdas de origen y documentan la reconstrucción puntual de un nivel en la tabla de bárbaro.
- Dotes y trasfondos. Se distinguen encabezados, prerrequisitos, rasgos, listas y tablas. Las apariciones del inventario y los candidatos de las páginas piloto se conservan por método, sin inferir un total exhaustivo.
- Equipo y objetos. Filas geométricas por categoría, cabeceras de rareza y vinculación, y menciones de activación o cargas. Los objetos con configuraciones conservan la referencia a las configuraciones ya reconciliadas.
- Tablas y reglas. Se prepararon tablas de progresión, equipo, personalidad, dotes y tesoro con celdas y localizadores. Las secciones de reglas conservan la ruta documental y ejemplos o referencias reconocibles.

## H. Piloto

La referencia local separa 21 casos positivos de ajuste de 18 casos positivos de evaluación. Incluye tres controles negativos. Se contrastaron los diez conjuros pedidos, además de casos de Xanathar y Tasha. El piloto incluye a Aboleth y su guarida, el dragón rojo anciano, Guiverno, un perfil escalable de Tasha y dos perfiles drow de MPMM con acciones adicionales o reacciones.

El piloto verificó las continuaciones de Deseo y Polimorfar entre páginas y dos fichas de criatura entre columnas. Se cotejaron visualmente el título partido del Espadachín de las sombras drow, una dote racial de Xanathar, los números dudosos de una progresión y el equipo de dos columnas. Los resultados detallados se guardan en `phase01c2_pilot.json`.

## I. Métricas de calidad

| Control local | Antes | Después |
|---|---:|---:|
| Casos positivos detectados, de 39 | 26 | 39 |
| Positivos detectados en evaluación, de 18 | 13 | 18 |
| Falsos positivos en los tres negativos | 3 | 0 |
| Campos comprobados correctos, de 103 | 39 | 103 |
| Campos incorrectos, de 103 | 5 | 0 |
| Campos ausentes, de 103 | 59 | 0 |
| Campos de evaluación correctos, de 38 | 21 | 38 |
| Órdenes relativos inspeccionados correctos, de cuatro | 4 | 4 |

Las métricas comparan los campos explícitos de la referencia, aplicando una normalización de mayúsculas, tildes y puntuación a nombres y fragmentos. La columna inicial combina el extractor anterior ejecutado sobre las mismas páginas y sus registros de origen registrados. El control de orden compara el orden nativo y el reconstruido. El nombre, campos probados y orden de la muestra no determinan por sí solos la integridad de una descripción completa ni la cobertura de todo el manual.

## J. Evidencias

Los 15.738 localizadores se asocian a 6.547 combinaciones de candidato y campo. Cada localizador conserva el bloque, página física, numeración impresa, huella y extractor. La vista `pdf_evidence` recupera también el valor completo de cada campo. Se mantuvo la distinción entre campo observado, estructurado, reconstruido y contrastado. Las 122.035 evidencias históricas conservan exactamente sus filas y valores.

## K. Integración canónica

Hay 311 correspondencias propuestas con anclaje, 212 candidatos sin correspondencia confirmada, 27 candidatos ambiguos y 34 registros documentales. No se hallaron destinos canónicos inexistentes ni evidencias enlazadas al documento equivocado. La capa de preparación contiene señales de revisión en 134 candidatos. La fase conserva 61 redirecciones, 53 contextos, 120 configuraciones distintas y 130 nombres acreditados de 01C.1.

## L. Rendimiento

La ejecución completa llevó 45,81 s, con un máximo de 369.782.784 bytes de memoria residente de proceso. La reejecución recuperó las 1.682 páginas y las seis recetas de la caché en 1,40 s, con pico de 58.683.392 bytes. En 38 páginas comparables la mediana anterior fue 8,94 ms para los detectores básicos. En el nuevo flujo la captura y reconstrucción tuvieron una mediana de 10,95 ms, sin contar las escrituras ni la extracción especializada. Son mediciones del mismo equipo y de etapas de alcance distinto.

El contraste OCR de una página de Xanathar empleó 826 ms de extremo a extremo. SQLite pasó de 75.821.056 a 146.460.672 bytes en la medición del piloto. `phase01c2_run_*.json` conserva tiempos por manual, páginas reutilizadas y tiempos por extractor.

## M. Migraciones

`005_pdf_staging.sql` es aditiva y se verificó con SHA-256 `13f8dde3dd0a678482eaf059a46d13063b06c68585aa6478657be78a312255a1`. La copia local previa permite restaurar el esquema 004. Las huellas de las migraciones 001–004 se conservaron.

## N. Pruebas

Las pruebas nuevas cubren capa nativa, tres regiones, párrafos, encabezados, fichas, tipificación, tablas, evidencias, caché e interrupción. Las páginas sintéticas se generan durante las pruebas. Pasaron 37 pruebas (24 previas y 13 nuevas). También se ejecutaron 28 sentencias de auditoría en modo de solo lectura y el piloto completo sobre los manuales locales.

## O. Conservación

La comparación bidireccional de las tablas originales y de reconciliación dio cero filas diferentes. Hay 5.618 identidades canónicas, 5.683 históricas, 12.547 registros activos, 53 inactivos, 11.872 relaciones activas, 847 identidades bilingües y 3.129 incidencias abiertas. La validación devolvió `ok` y cero errores de claves externas.

## P. Pendientes

Las asociaciones fuera de la muestra, los diseños con recuadros o texto irregular y varias celdas sin glifos fiables necesitan cotejo. El extractor de tablas sin retícula depende de geometrías de edición registradas y requiere nuevas referencias para generalizar. Las puntuaciones o modificadores de criatura cuyo texto no concuerda se señalan para revisión. El total documental de entidades por manual sigue abierto, y la extracción de referencias reglamentarias y progresiones es candidata.

## Q. Archivos

La rama contiene el código de extracción y revisión, las pruebas sintéticas, la documentación, el esquema y el SQL de auditoría. La base, la copia del encargo, los informes detallados, la referencia local del piloto, el contraste OCR y las superposiciones quedaron en el almacén local.

## R. Git

La rama de entrega es `fase/01c2` en [aliciaszdev/noctari](https://github.com/aliciaszdev/noctari). El hash exacto y los resultados de sincronización se registran en `phase01c2_git.json`. El comando `git ls-remote --heads origin fase/01c2` comprueba el extremo publicado.

## S. Auditoría independiente

Abrir la base local en DBeaver y ejecutar [AUDITORIA_01C2.sql](../../05_Datos/Validaciones/AUDITORIA_01C2.sql). Los comentarios de las consultas explican los recuentos, los resultados esperados y su uso. `pdf-review` permite cotejar bloques, evidencias y coordenadas de cualquier página analizada.

## T. Preparación para 01C.3

El flujo de preparación está disponible para ampliar la muestra con conjuros, criaturas, dotes, trasfondos y equipo. El procesamiento de tablas sin retícula de nuevas ediciones y la resolución de fichas de diseño irregular requieren cotejos adicionales. La incorporación masiva y la fase 01C.3 quedan pendientes de la validación del propietario.
