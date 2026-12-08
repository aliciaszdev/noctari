-- Consultas SQLite de solo lectura para DBeaver. Ejecutar contra la base local con la migración 005.
-- 01. Manuales y huellas. Se esperan seis PDFs con un total de 1.682 páginas.
SELECT source_id,digest,page_count,json_extract(metadata,'$.language') AS idioma,json_extract(metadata,'$.edition_verified') AS edicion_cotejada FROM pdf_document ORDER BY source_id;
-- 02. Inventario físico. Las variantes de caché se cuentan una vez por página.
SELECT d.source_id,d.page_count AS esperadas,count(DISTINCT p.physical) AS procesadas,d.page_count-count(DISTINCT p.physical) AS pendientes FROM pdf_document d LEFT JOIN pdf_page p ON p.document_id=d.id GROUP BY d.id ORDER BY d.source_id;
-- 03. Método, OCR y calidad. Una página señalada puede tener poco texto legítimamente, por ejemplo una cubierta.
SELECT method,layout,count(*) AS entradas_de_cache FROM pdf_page GROUP BY method,layout ORDER BY method,layout;
SELECT d.source_id,p.physical,p.printed,p.method,p.flags FROM pdf_page p JOIN pdf_document d ON d.id=p.document_id WHERE p.method<>'native' OR EXISTS(SELECT 1 FROM json_each(p.flags) f WHERE f.value IN ('ocr_candidate','ocr_unavailable','replacement_glyph')) ORDER BY d.source_id,p.physical;
-- 04. Tipos de bloque. La clasificación semántica se deriva cuando existe evidencia del piloto.
SELECT classification,count(*) AS total FROM pdf_block_role GROUP BY classification ORDER BY total DESC,classification;
SELECT b.ordinal,b.native_order,b.region,b.classification,b.bbox,b.font,b.raw,b.reconstructed FROM pdf_block_role b JOIN pdf_page p ON p.id=b.page_id JOIN pdf_document d ON d.id=p.document_id WHERE d.source_id='phb' AND p.physical=235 ORDER BY p.id,b.ordinal;
-- 05. Inventarios independientes. Los métodos pueden devolver menciones de la misma ficha.
SELECT d.source_id,i.method,i.category,count(*) AS apariciones FROM pdf_inventory i JOIN pdf_document d ON d.id=i.document_id GROUP BY d.source_id,i.method,i.category ORDER BY d.source_id,i.method,i.category;
-- 06. Conjuros, criaturas, dotes, trasfondos y objetos en preparación. Los conteos corresponden al piloto.
SELECT source_id,category,kind,resolution,count(*) AS total FROM pdf_candidate_page GROUP BY source_id,category,kind,resolution ORDER BY source_id,category,kind,resolution;
SELECT source_id,physical,printed,category,name,kind,resolution,canonical_id,flags FROM pdf_candidate_page WHERE category IN ('spell','creature','feat','background','weapon','armor','shield','equipment','tool','magic_item','summon') ORDER BY source_id,physical,ordinal;
-- 07. Tablas y celdas. Un hueco puede ser una celda vacía, una combinación o un texto nativo ausente.
SELECT c.id,c.source_id,c.physical,c.name,json_extract(c.fields,'$.segment_starts') AS segmentos,count(t.row_no) AS celdas FROM pdf_candidate_page c LEFT JOIN pdf_table_cell t ON t.candidate_id=c.id WHERE c.category='table' GROUP BY c.id ORDER BY c.source_id,c.physical,c.name;
SELECT c.source_id,p.physical,t.row_no,t.column_no,t.row_span,t.column_span,t.bbox,t.raw,t.value FROM pdf_table_cell t JOIN pdf_candidate_page c ON c.id=t.candidate_id JOIN pdf_page p ON p.id=t.page_id WHERE c.name='Progresión de bárbaro' ORDER BY t.row_no,t.column_no;
-- 08. Valores y evidencias. La evidencia antigua conserva sus 122.035 filas originales.
SELECT c.category,f.path,f.state,count(DISTINCT f.candidate_id) AS registros,count(*) AS localizadores FROM pdf_field f JOIN pdf_candidate c ON c.id=f.candidate_id GROUP BY c.category,f.path,f.state ORDER BY c.category,f.path,f.state;
SELECT count(*) AS referencias_originales,sum(value IS NOT NULL) AS originales_con_valor FROM field_evidence;
SELECT count(*) AS nuevos_localizadores,sum(value IS NOT NULL AND json_type(value)<>'null') AS recuperables FROM pdf_field;
SELECT e.source_id,e.digest,e.physical,e.printed,e.bbox,e.raw,e.field_value,e.path,e.state,e.confidence,e.extractor,e.version,e.run_id,e.origin_version_id FROM pdf_evidence e JOIN pdf_candidate c ON c.id=e.candidate_id WHERE c.canonical_id='spell:fireball' AND e.path IN ('level','range','dice_candidates','saving_ability_candidates') ORDER BY e.path,e.sequence;
-- 09. Localizadores de ejemplar. edition_offset indica numeración inferida, observed numeración localizada en el texto.
SELECT d.source_id,p.printed_method,count(*) AS paginas FROM pdf_page p JOIN pdf_document d ON d.id=p.document_id GROUP BY d.source_id,p.printed_method ORDER BY d.source_id,p.printed_method;
-- 10. Anomalías y correcciones. Una señal marca revisión pendiente y no implica error reglamentario probado.
SELECT source_id,physical,category,name,j.value AS incidencia FROM pdf_candidate_page c JOIN json_each(c.flags) j ORDER BY source_id,physical,category,name;
SELECT d.source_id,p.physical,c.ordinal,c.kind,c.reason,c.confidence,c.original,c.reconstructed FROM pdf_correction c JOIN pdf_page p ON p.id=c.page_id JOIN pdf_document d ON d.id=p.document_id WHERE c.original<>c.reconstructed ORDER BY d.source_id,p.physical,c.ordinal LIMIT 100;
SELECT c.source_id,c.physical,c.name,c.fields FROM pdf_candidate_page c WHERE json_type(c.fields,'$.corrections') IS NOT NULL OR json_type(c.fields,'$.reconstructed_cells') IS NOT NULL ORDER BY c.source_id,c.physical,c.ordinal;
-- 11. Correspondencias canónicas y casos ambiguos. La capa de preparación solo propone vínculos.
SELECT resolution,count(*) AS total FROM pdf_candidate GROUP BY resolution ORDER BY resolution;
SELECT source_id,physical,category,name,resolution,canonical_id,origin_version_id,provenance FROM pdf_candidate_page WHERE resolution IN ('matched','ambiguous') ORDER BY resolution,source_id,physical,ordinal;
SELECT c.id,c.canonical_id FROM pdf_candidate c WHERE c.canonical_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM canonical_entity e WHERE e.id=c.canonical_id);
-- 12. Continuación con evidencia en más de una página. Ejemplos esperados incluyen Deseo y Polimorfar.
SELECT c.source_id,c.name,e.path,count(DISTINCT e.physical) AS paginas,group_concat(DISTINCT e.physical) AS fisicas FROM pdf_evidence e JOIN pdf_candidate_page c ON c.id=e.candidate_id GROUP BY e.candidate_id,e.path HAVING count(DISTINCT e.physical)>1 ORDER BY c.source_id,c.name,e.path;
-- 13. Conservación. Referencia 5.618 identidades, 12.547 registros activos, 61 redirecciones, 53 contextos, 120 configuraciones y 130 nombres.
SELECT (SELECT count(*) FROM canonical_entity) AS canonicas,(SELECT count(*) FROM entity) AS historicas,(SELECT count(*) FROM entity_version WHERE active) AS activos,(SELECT count(*) FROM identity_redirect) AS redirecciones,(SELECT count(*) FROM identity_context) AS contextos,(SELECT count(*) FROM (SELECT DISTINCT family_id,parameter_key FROM identity_configuration)) AS configuraciones,(SELECT count(*) FROM identity_name) AS nombres;
SELECT version,sha256 FROM migration ORDER BY version;
SELECT id,scope,status,started,finished,versions,json_extract(metrics,'$.seconds') AS segundos FROM pdf_run ORDER BY id;
-- 14. Integridad. La primera consulta devuelve ok y la segunda cero filas.
PRAGMA integrity_check;
PRAGMA foreign_key_check;
