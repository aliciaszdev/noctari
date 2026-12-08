# Extracción de manuales y revisión local

| Capa | Datos y operación |
|---|---|
| Documento | `pdf_document` registra edición, huella, idioma, marcadores, etiquetas de página y metadatos. |
| Página física | `pdf_page` registra dimensiones, rotación, texto, tipografías, regiones de imágenes y recuentos de elementos vectoriales. Distingue la numeración impresa observada de la inferida por la edición. |
| Reconstrucción | `pdf_layout.py` detecta separaciones verticales con evidencia de ocupación a ambos lados y ordena los bloques por región. `pdf_block` conserva la posición original y la reconstruida. Los bloques que cruzan columnas delimitan el flujo. |
| Clasificación | `pdf_block_role` incorpora encabezados, rasgos, acciones, partes de fichas, ejemplos y referencias. `pdf_inventory` distingue el índice, los marcadores y los anclajes visuales. |
| Extracción | `pdf_extractors.py`, `pdf_profiles.py` y `pdf_tables.py` trabajan sobre bloques delimitados. Las fichas con indicios de mezcla o daño tipográfico quedan señaladas para revisión. |
| Registro preparado | `pdf_candidate` contiene campos tipados y alertas. `pdf_table_cell` conserva fila, columna, expansión, texto, valor y coordenadas, incluidas las celdas vacías. |
| Resolución | La propuesta coteja textualmente la fuente, página y contexto de 01C.1. En conjuros compara nivel y escuela. En criaturas compara CA y PG. La misma identidad puede mantener varias apariciones y revisiones. |
| Evidencia | `pdf_evidence` enlaza cada valor completo con los bloques concretos de origen. Una evidencia puede guardar la aportación de una línea del campo y la vista también expone el campo completo. `pdf_correction` guarda la normalización Unicode y el candidato guarda las correcciones editoriales puntuales. |

Cada etapa trabaja localmente. Los PDFs se abren en lectura y se adopta la política de una edición solo cuando coincide la huella. Un ejemplar nuevo conserva la geometría y los anclajes genéricos, con menor confianza hasta cotejar su paginación. Los nombres se resuelven desde IDs, evidencia o coincidencias editoriales verificables. El texto PDF, los informes detallados y los PNG se mantienen en el almacén local.

## Calidad y continuidad

Las líneas con columnas dudosas, texto escaso o glifos anómalos se identifican en la página. Los extractores distinguen un encabezado general, una mención o un componente de una ficha candidata. Los apartados que cruzan regiones se unen al encontrar una señal tipográfica compatible o un vínculo editorial contrastado. Para una tabla con segmentos explícitos se preservan los encabezados repetidos y la paginación de las celdas. La clasificación técnica de un campo no constituye una comprobación completa de reglas, equilibrio, licencia o traducción.

Los valores candidatos mecánicos son referencias documentales. Algunas fórmulas, tipos, rangos y cantidades requieren contextualización posterior. Una celda reconstruida por cotejo puntual mantiene el original vacío y una evidencia de la lectura contrastada en la tabla. Los campos que todavía no se pueden reconstruir permanecen ausentes o señalados.

## Dependencias

| Dependencia | Versión local y función |
|---|---|
| Python | 3.11.2. Orquestación, análisis, pruebas y CLI. |
| SQLite | 3.39.4. JSON1, FTS5 y migraciones estrictas. |
| PyMuPDF | 1.26.7. Lectura nativa, geometría, retículas y renderizado. Proyecto de licencia AGPL o comercial. |
| OCR de Windows | Motor local provisto por el sistema. El comando de revisión acepta paquetes de español e inglés instalados. Las coordenadas de palabras se transforman al espacio de la página. |
| Tesseract | Ruta opcional de `pdf-stage --ocr` cuando estén instalados Tesseract y `tessdata`. Se prueba en páginas previamente señaladas por poco texto o glifos dañados. |

El piloto comparó el corte por punto medio y la reconstrucción geométrica con PyMuPDF. También se ensayó OCR de Windows en una página problemática. El entorno no tenía `pdfplumber`, Poppler ni Tesseract instalados. Se reutilizó el motor de renderizado disponible y la extracción nativa como primera opción.

## Recuperación y caché

La migración 005 crea tablas y vistas aditivas. Las migraciones 001–004 conservan sus huellas. Se puede recuperar el estado exacto anterior restaurando `antes-fase-01c2.sqlite` a un archivo nuevo con el comando `restore`.

El caché de página se identifica por documento, huella, versión de diseño y política de OCR. La receta especializada incorpora las versiones, el alcance físico y la política del piloto. Las páginas se escriben en lotes de 16. Cada grupo de candidatos de un manual se actualiza junto con su marcador de finalización. Un bloqueo del sistema impide dos escritores de extracción simultáneos. Al retomar un proceso interrumpido, se reutilizan las páginas que ya se confirmaron.

El ID del candidato depende de la huella y del anclaje de página, no del nombre ni de un número de fila de SQLite. Un cambio físico puede generar un candidato distinto. La receta permite recalcular los resultados especializados de un manual usando su caché. Los comandos de esta fase no realizan una incorporación al compendio activo.

## Revisiones 01C.2A

La migración 006 conserva los resultados anteriores y añade `pdf_revision`, `pdf_review_page`, `pdf_review_block`, `pdf_review_candidate`, `pdf_review_field`, `pdf_review_cell` y `pdf_review_issue`. `pdf-audit` extrae sobre una copia de trabajo en la caché privada y escribe una revisión en una transacción. La clave de revisión incluye la huella de partida, huellas documentales, recetas y versiones del flujo. Editar las reglas de validación puede generar otra revisión sin invalidar la geometría. La evidencia de la revisión mantiene rutas de campo literales, incluidas las claves con punto como `abilities.wisdom`.

El validador independiente comprueba tipos, intervalos, vínculos, solapamientos, acciones, tablas, encabezados, continuidad y efectos de daño. Los registros con incidencias críticas quedan bloqueados. Los estados de campo y celda distinguen lo observado de lo reconstruido y lo pendiente. Las reconstrucciones tipográficas como `CD l3` tienen el valor original, la regla y un estado de revisión. La numeración y los espacios de conjuro sin una lectura fiable permanecen sin reconstruir.

La caché de trabajo se separa operativamente del catálogo, pero los resultados quedan en la misma base local para consultas de DBeaver. Esto permite conservar el piloto anterior y acotar futuras reejecuciones. La copia de recuperación `antes-fase-01c2a.sqlite` devuelve al esquema 005. Las bases y los informes detallados quedan excluidos de Git.
