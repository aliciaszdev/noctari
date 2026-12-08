-- SQLite / DBeaver. Sentencias de solo lectura.
-- 01. Inventario anterior y catálogo reconciliado. Referencia 5.673 identidades y 672 bilingües.
SELECT '01B' AS criterio,category,count(*) AS identidades,
       sum(name_es IS NOT NULL AND name_en IS NOT NULL) AS bilingues
FROM current_entity GROUP BY category
UNION ALL
SELECT '01C.1',category,count(*),sum(name_es IS NOT NULL AND name_en IS NOT NULL)
FROM canonical_entity GROUP BY category ORDER BY category,criterio;

-- 02. Identidades históricas y registros por estado. Referencia 12.547 registros activos.
SELECT count(*) AS ids_historicos FROM entity;
SELECT active,count(*) AS registros FROM entity_version GROUP BY active;
SELECT active,kind,count(*) AS registros FROM canonical_record GROUP BY active,kind ORDER BY active,kind;

-- 03. Equivalencias y evidencia. Cada redirección real debe tener confianza documentada o por identificador.
SELECT r.*,d.confidence,d.explanation,d.evidence FROM identity_redirect r
JOIN identity_decision d ON d.key=r.decision_id ORDER BY r.historical_id;
SELECT a.* FROM identity_redirect a JOIN identity_redirect b ON b.historical_id=a.canonical_id;

-- 04. Separación por propietario o capítulo. Una arista histórica de destino genérico puede requerir contexto.
SELECT c.*,r.source_id,r.external_id,r.page,r.kind FROM identity_context c
JOIN canonical_record r ON r.canonical_id=c.id AND r.active ORDER BY c.historical_id,c.context_key;
SELECT * FROM canonical_relation WHERE target_needs_context ORDER BY version_id,target_id;

-- 05. Encabezados y fragmentos. La columna visible indica si la identidad tiene otros registros válidos.
SELECT r.historical_id,r.source_id,r.external_id,r.page,r.kind,d.evidence,
       EXISTS(SELECT 1 FROM canonical_entity e WHERE e.id=r.historical_id) AS visible_por_otro_registro
FROM canonical_record r JOIN identity_decision d ON d.key=r.decision_id
WHERE r.active AND r.kind IN ('heading','fragment') ORDER BY r.kind,r.source_id,r.page,r.historical_id;

-- 06. Cobertura lingüística. Antes había nueve conjuros solo en inglés y 181 solo en español.
SELECT category,count(*) AS total,
       sum(name_es IS NOT NULL AND name_en IS NOT NULL) AS bilingues,
       sum(name_es IS NULL AND name_en IS NOT NULL) AS solo_en,
       sum(name_es IS NOT NULL AND name_en IS NULL) AS solo_es,
       sum(name_es IS NULL AND name_en IS NULL) AS sin_etiquetas
FROM canonical_entity GROUP BY category ORDER BY category;
SELECT * FROM canonical_entity WHERE category='spell' AND name_es IS NULL AND name_en IS NOT NULL ORDER BY id;
SELECT * FROM canonical_entity WHERE category='spell' AND name_en IS NULL AND name_es IS NOT NULL ORDER BY id;
SELECT * FROM identity_name ORDER BY provenance,source_id,page,lang,name;

-- 07. Configuraciones legítimas. Distintos registros pueden avalar la misma pareja familia/base.
SELECT c.family_id,c.base_item_id,c.parameter_key,c.parameters,count(*) AS registros
FROM identity_configuration c JOIN entity_version v ON v.id=c.version_id AND v.active
GROUP BY c.family_id,c.base_item_id,c.parameter_key,c.parameters ORDER BY c.family_id,c.parameter_key;
SELECT r.*,v.base_entity_id,v.kind AS tipo_original FROM variant v JOIN canonical_record r ON r.version_id=v.version_id
WHERE r.active ORDER BY r.canonical_id,v.kind,r.external_id;

-- 08. Componentes y localizadores. La clasificación describe el origen y alcance del registro.
SELECT * FROM canonical_record WHERE active AND kind IN ('reference','component','localizer','alias','partial')
ORDER BY canonical_id,kind,source_id,external_id;
-- Misma entidad y misma huella, candidatos a revisión, con los orígenes intactos.
SELECT canonical_id,kind,digest,count(*) AS registros,group_concat(DISTINCT source_id) AS fuentes
FROM canonical_record WHERE active GROUP BY canonical_id,kind,digest HAVING count(*)>1
ORDER BY registros DESC,canonical_id;

-- 09. Candidatos ambiguos, pendientes y descartes explícitos. Las hipótesis quedan en identity_decision.
SELECT key,kind,confidence,explanation,evidence FROM identity_decision
WHERE confidence IN ('ambiguous','probable','pending','rejected') ORDER BY kind,key;

-- 10. Incidencias. Referencia 3.129 activas y 0 vínculos directos para las activas.
SELECT kind,count(*) AS abiertas,sum(identified_version_id IS NOT NULL) AS vinculadas
FROM canonical_issue WHERE active GROUP BY kind ORDER BY abiertas DESC;
SELECT i.id,i.location,i.source_id,i.identified_version_id,i.canonical_id,i.decision_id
FROM canonical_issue i WHERE active AND identified_version_id IS NOT NULL ORDER BY i.id;
SELECT i.id,i.kind,i.location,i.source_id,r.reason,r.external_key FROM issue i
LEFT JOIN issue_resolution r ON r.issue_id=i.id WHERE NOT i.active ORDER BY i.id;

-- 11. Referencias y evidencias. La primera consulta debe devolver cero filas.
SELECT cr.* FROM canonical_relation cr
LEFT JOIN entity h ON h.id=cr.historical_target_id LEFT JOIN entity t ON t.id=cr.target_id
LEFT JOIN entity_version v ON v.id=cr.version_id WHERE h.id IS NULL OR t.id IS NULL OR v.id IS NULL;
SELECT 'relations' AS tipo,count(*) AS total FROM relation
UNION ALL SELECT 'fields',count(*) FROM field_evidence
UNION ALL SELECT 'source_review',count(*) FROM source_review
UNION ALL SELECT 'manual_inventory',count(*) FROM manual_inventory;
SELECT f.version_id,r.canonical_id,r.historical_id,f.source_id,f.page,f.field_path,f.confidence
FROM field_evidence f JOIN canonical_record r ON r.version_id=f.version_id
WHERE r.canonical_id IN ('spell:fireball','creature:aboleth') ORDER BY r.canonical_id,f.version_id,f.field_path;

-- 12. Referencias JSON tipadas. Comparar anomalías previas y posteriores con los informes de integridad.
WITH refs AS (
    SELECT 'payload.parent_entity' AS field,v.id AS row_id,json_extract(v.payload,'$.parent_entity') AS target
    FROM entity_version v WHERE json_type(v.payload,'$.parent_entity')='text'
    UNION ALL SELECT 'case.entity',c.id,json_extract(c.definition,'$.entity')
    FROM mechanic_case c WHERE json_type(c.definition,'$.entity')='text'
    UNION ALL SELECT 'inventory.matches',m.source_id||':'||m.entry_key,j.value
    FROM manual_inventory m,json_each(m.matches) j WHERE j.type='text'
)
SELECT * FROM refs WHERE NOT EXISTS(SELECT 1 FROM entity e WHERE e.id=refs.target) ORDER BY field,row_id,target;

-- 13. Búsqueda en ambas lenguas, historial de migraciones e integridad.
SELECT r.canonical_id,l.name,l.lang FROM label_fts JOIN label l ON l.id=label_fts.rowid
JOIN canonical_record r ON r.version_id=l.version_id
WHERE label_fts MATCH '"thunderwave"' AND r.active AND l.lang='en' AND r.kind NOT IN ('heading','fragment');
SELECT r.canonical_id,n.name,n.lang FROM identity_name_fts JOIN identity_name n ON n.id=identity_name_fts.rowid
JOIN canonical_record r ON r.version_id=n.version_id WHERE identity_name_fts MATCH '"embelesar"' AND r.active;
SELECT * FROM migration ORDER BY version;
SELECT id,operation,policy,started,fingerprint FROM identity_run ORDER BY id;
PRAGMA integrity_check;
PRAGMA foreign_key_check;
