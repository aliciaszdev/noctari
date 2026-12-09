-- Consultas de solo lectura. Los resultados nuevos usan la migración 006.
-- 01. Revisiones, alcance, evidencia y versiones del flujo.
SELECT id,created,versions,baseline_sha,json_extract(metrics,'$.after.total') AS candidatos FROM pdf_revision ORDER BY created,id;
-- 02. La versión histórica del catálogo y los 15.738 localizadores permanecen en sus tablas de origen.
SELECT (SELECT count(*) FROM entity) AS identidades_historicas,(SELECT count(*) FROM entity_version) AS registros_origen,(SELECT count(*) FROM canonical_entity) AS canonicas,(SELECT count(*) FROM pdf_candidate) AS candidatos_01c2,(SELECT count(*) FROM pdf_field) AS evidencia_01c2;
-- 03. Lectura reconstruida y alertas históricas contrastables por fuente y página.
SELECT source_id,classification,count(*) AS paginas FROM pdf_review_page GROUP BY revision_id,source_id,classification ORDER BY source_id,classification;
SELECT source_id,physical,printed,previous_flags,flags,classification FROM pdf_review_page WHERE previous_flags<>'[]' ORDER BY source_id,physical;
-- 04. Comparativa por categoría y registro de candidatos preparados.
SELECT '01C.2' AS etapa,category,count(*) AS candidatos FROM pdf_candidate GROUP BY category
UNION ALL SELECT CASE json_extract(r.versions,'$.phase') WHEN '01C2B' THEN '01C.2B' ELSE '01C.2A' END,
    c.category,count(*) FROM pdf_review_candidate c JOIN pdf_revision r ON r.id=c.revision_id
GROUP BY c.revision_id,c.category ORDER BY category,etapa;
SELECT source_id,physical,category,name,status,resolution,canonical_id,flags FROM pdf_review_candidate_page ORDER BY source_id,physical,ordinal;
-- 05. Incidencias abiertas por gravedad y candidato. No hay aptitud si queda una incidencia crítica.
SELECT i.revision_id,i.severity,i.code,count(*) AS total FROM pdf_review_issue i WHERE i.status='open' GROUP BY i.revision_id,i.severity,i.code ORDER BY i.severity,total DESC;
SELECT c.source_id,p.physical,c.category,c.name,c.status,i.id,i.code,i.severity,i.explanation,i.field,i.value FROM pdf_review_issue i JOIN pdf_review_candidate_page c ON c.revision_id=i.revision_id AND c.id=i.candidate_id JOIN pdf_review_page p ON p.revision_id=i.revision_id AND p.page_id=i.page_id WHERE i.status='open' ORDER BY c.source_id,p.physical,c.name,i.code;
SELECT c.id,c.name,c.status FROM pdf_review_candidate c JOIN pdf_review_issue i ON i.revision_id=c.revision_id AND i.candidate_id=c.id WHERE i.status='open' AND i.severity='critical' AND c.status<>'blocked';
-- 06. Regresión de propiedades y papeles semánticos.
SELECT source_id,physical,name,status,json_extract(fields,'$.speed_text') AS velocidad,json_extract(fields,'$.actions') AS acciones,json_extract(fields,'$.special_abilities') AS rasgos,json_extract(fields,'$.legendary_actions') AS legendarias FROM pdf_review_candidate_page WHERE lower(name) IN ('guiverno','aboleth','dragón rojo anciano','espadachín de las sombras drow');
SELECT source_id,physical,name,status,json_extract(fields,'$.paragraphs') AS descripcion,json_extract(fields,'$.benefits') AS beneficios,json_extract(fields,'$.attunement') AS vinculacion FROM pdf_review_candidate_page WHERE lower(name) IN ('centinela','combatiente con dos armas','animador','espada de la respuesta','espada de la venganza','espada vorpal');
SELECT source_id,physical,name,json_extract(fields,'$.semantic_mentions') AS menciones,json_extract(fields,'$.damage_type_candidates') AS dano_infligido,json_extract(fields,'$.operand_reconstructions') AS reconstrucciones FROM pdf_review_candidate_page WHERE lower(name) IN ('silencio','curar heridas','ola atronadora');
-- 07. Celdas, valores y contexto documental. Los números de fila incluyen cabeceras.
SELECT c.source_id,c.physical,c.name,t.status,count(*) AS celdas FROM pdf_review_cell t JOIN pdf_review_candidate_page c ON c.revision_id=t.revision_id AND c.id=t.candidate_id GROUP BY c.revision_id,c.id,t.status ORDER BY c.source_id,c.physical,c.name,t.status;
SELECT c.name,t.row_no,t.column_no,t.row_span,t.column_span,t.raw,t.value,t.status,t.bbox FROM pdf_review_cell t JOIN pdf_review_candidate_page c ON c.revision_id=t.revision_id AND c.id=t.candidate_id WHERE c.name LIKE 'Progresión de%' OR c.name LIKE 'Colegio de los Susurros%rasgos' ORDER BY c.name,t.row_no,t.column_no;
SELECT source_id,physical,name,json_extract(provenance,'$.owner_status') AS propiedad,json_extract(fields,'$.documentary_owner') AS propietario FROM pdf_review_candidate_page WHERE category='table' ORDER BY source_id,physical,ordinal;
-- 08. Referencias y propiedad. Se permiten vínculos múltiples solo como propuestas documentadas.
SELECT source_id,physical,name,resolution,canonical_id,origin_version_id,provenance FROM pdf_review_candidate_page WHERE resolution IN ('proposed','ambiguous') ORDER BY source_id,physical,ordinal;
SELECT c.id,c.canonical_id FROM pdf_review_candidate c WHERE c.canonical_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM canonical_entity e WHERE e.id=c.canonical_id);
SELECT c.name,o.role,o.page_id,o.ordinal FROM pdf_review_ownership o JOIN pdf_review_candidate c ON c.revision_id=o.revision_id AND c.id=o.candidate_id WHERE lower(c.name) IN ('centinela','animador','acólito','espada de la respuesta') ORDER BY c.name,o.page_id,o.ordinal;
-- 09. Evidencia con ruta y documento. Estas consultas de anomalías deben devolver cero filas.
SELECT e.source_id,e.physical,e.printed,e.digest,e.path,e.field_value,e.state,e.confidence,e.bbox,e.raw FROM pdf_review_evidence e JOIN pdf_review_candidate c ON c.revision_id=e.revision_id AND c.id=e.candidate_id WHERE lower(c.name) IN ('silencio','aboleth') AND e.path IN ('speed_text','legendary_actions','semantic_mentions') ORDER BY e.source_id,e.physical,e.ordinal;
SELECT f.candidate_id,f.path FROM pdf_review_field f JOIN pdf_review_candidate c ON c.revision_id=f.revision_id AND c.id=f.candidate_id WHERE json_type(c.fields,'$."'||f.path||'"') IS NULL;
SELECT f.candidate_id,f.path FROM pdf_review_field f JOIN pdf_review_candidate_page c ON c.revision_id=f.revision_id AND c.id=f.candidate_id JOIN pdf_review_page p ON p.revision_id=f.revision_id AND p.page_id=f.page_id WHERE p.digest<>c.digest OR p.source_id<>c.source_id;
-- 10. Cotejo técnico de SQLite y huellas de migración.
SELECT version,sha256 FROM migration ORDER BY version;
PRAGMA integrity_check;
PRAGMA foreign_key_check;
