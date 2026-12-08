CREATE TABLE identity_run (
    id INTEGER PRIMARY KEY,
    started TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    operation TEXT NOT NULL CHECK(operation IN ('apply','revert')),
    policy TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    plan TEXT NOT NULL CHECK(json_valid(plan))
) STRICT;

CREATE TABLE identity_decision (
    key TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    confidence TEXT NOT NULL CHECK(confidence IN ('documented','identifier','probable','ambiguous','rejected','pending')),
    explanation TEXT NOT NULL,
    evidence TEXT NOT NULL CHECK(json_valid(evidence)),
    run_id INTEGER NOT NULL REFERENCES identity_run
) STRICT;

CREATE TABLE identity_redirect (
    historical_id TEXT PRIMARY KEY REFERENCES entity,
    canonical_id TEXT NOT NULL REFERENCES entity,
    decision_id TEXT NOT NULL REFERENCES identity_decision,
    CHECK(historical_id<>canonical_id)
) STRICT;
CREATE INDEX identity_redirect_target ON identity_redirect(canonical_id);

CREATE TABLE identity_context (
    id TEXT PRIMARY KEY,
    historical_id TEXT NOT NULL REFERENCES entity,
    parent_id TEXT REFERENCES entity,
    context_key TEXT NOT NULL,
    UNIQUE(historical_id,context_key)
) STRICT;

CREATE TABLE identity_record (
    version_id INTEGER PRIMARY KEY REFERENCES entity_version,
    context_id TEXT REFERENCES identity_context,
    kind TEXT NOT NULL CHECK(kind IN ('profile','partial','localizer','reference','component','heading','fragment','configuration','revision','erratum','alias')),
    decision_id TEXT NOT NULL REFERENCES identity_decision
) STRICT;
CREATE INDEX identity_record_context ON identity_record(context_id) WHERE context_id IS NOT NULL;

CREATE TABLE identity_name (
    id INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES entity_version,
    lang TEXT NOT NULL,
    name TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK(provenance IN ('official','community','provisional')),
    source_id TEXT NOT NULL REFERENCES source,
    page INTEGER,
    decision_id TEXT NOT NULL REFERENCES identity_decision,
    UNIQUE(version_id,lang,name,source_id,page)
) STRICT;
CREATE VIRTUAL TABLE identity_name_fts USING fts5(name,content='identity_name',content_rowid='id',
    tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER identity_name_ai AFTER INSERT ON identity_name BEGIN
    INSERT INTO identity_name_fts(rowid,name) VALUES(new.id,new.name);
END;
CREATE TRIGGER identity_name_ad AFTER DELETE ON identity_name BEGIN
    INSERT INTO identity_name_fts(identity_name_fts,rowid,name) VALUES('delete',old.id,old.name);
END;
CREATE TRIGGER identity_name_au AFTER UPDATE ON identity_name BEGIN
    INSERT INTO identity_name_fts(identity_name_fts,rowid,name) VALUES('delete',old.id,old.name);
    INSERT INTO identity_name_fts(rowid,name) VALUES(new.id,new.name);
END;

CREATE TABLE identity_configuration (
    version_id INTEGER PRIMARY KEY REFERENCES identity_record,
    family_id TEXT NOT NULL REFERENCES entity,
    base_item_id TEXT NOT NULL REFERENCES entity,
    parameter_key TEXT NOT NULL,
    parameters TEXT NOT NULL CHECK(json_valid(parameters))
) STRICT;
CREATE INDEX identity_configuration_family ON identity_configuration(family_id,base_item_id);

CREATE TABLE identity_issue (
    issue_id INTEGER PRIMARY KEY REFERENCES issue,
    version_id INTEGER NOT NULL REFERENCES entity_version,
    decision_id TEXT NOT NULL REFERENCES identity_decision
) STRICT;

CREATE VIEW canonical_record AS
SELECT v.id AS version_id,v.entity_id AS historical_id,
       coalesce(ir.context_id,d.canonical_id,v.entity_id) AS canonical_id,
       coalesce(ir.kind,'unclassified') AS kind,
       v.source_id,v.external_id,v.digest,v.page,v.page_printed,v.active,ir.decision_id
FROM entity_version v
LEFT JOIN identity_record ir ON ir.version_id=v.id
LEFT JOIN identity_redirect d ON d.historical_id=v.entity_id;

CREATE VIEW canonical_label AS
SELECT r.canonical_id,l.lang,l.name,l.role,l.id AS label_id,l.version_id,r.source_id,
       CASE s.authority WHEN 'publisher' THEN 'official' WHEN 'publisher_local' THEN 'official'
                        ELSE 'community' END AS provenance,0 AS added,r.page
FROM label l JOIN canonical_record r ON r.version_id=l.version_id JOIN source s ON s.id=r.source_id
WHERE r.active AND r.kind NOT IN ('heading','fragment')
UNION ALL
SELECT r.canonical_id,n.lang,n.name,'name',n.id,n.version_id,n.source_id,n.provenance,1,n.page
FROM identity_name n JOIN canonical_record r ON r.version_id=n.version_id
WHERE r.active AND r.kind NOT IN ('heading','fragment');

CREATE VIEW canonical_entity AS
WITH names AS (
    SELECT l.*,row_number() OVER (PARTITION BY l.canonical_id,l.lang
        ORDER BY CASE l.provenance WHEN 'official' THEN 0 WHEN 'community' THEN 1 ELSE 2 END,
                 l.added DESC,l.label_id) AS position
    FROM canonical_label l WHERE l.role='name'
), members AS (
    SELECT DISTINCT canonical_id FROM canonical_record WHERE active AND kind NOT IN ('heading','fragment')
)
SELECT members.canonical_id AS id,e.category,e.scope,c.parent_id,c.context_key,
       es.name AS name_es,en.name AS name_en
FROM members LEFT JOIN identity_context c ON c.id=members.canonical_id
JOIN entity e ON e.id=coalesce(c.historical_id,members.canonical_id)
LEFT JOIN names es ON es.canonical_id=members.canonical_id AND es.lang='es' AND es.position=1
LEFT JOIN names en ON en.canonical_id=members.canonical_id AND en.lang='en' AND en.position=1;

CREATE VIEW canonical_relation AS
SELECT r.version_id,r.target_id AS historical_target_id,
       coalesce(ir.context_id,origin.canonical_id,v.entity_id) AS origin_id,
       coalesce(d.canonical_id,r.target_id) AS target_id,r.kind,r.field_path,
       EXISTS(SELECT 1 FROM identity_context c WHERE c.historical_id=r.target_id) AS target_needs_context
FROM relation r JOIN entity_version v ON v.id=r.version_id
LEFT JOIN identity_record ir ON ir.version_id=v.id
LEFT JOIN identity_redirect origin ON origin.historical_id=v.entity_id
LEFT JOIN identity_redirect d ON d.historical_id=r.target_id;

CREATE VIEW canonical_issue AS
SELECT i.*,coalesce(i.version_id,link.version_id) AS identified_version_id,r.canonical_id,link.decision_id
FROM issue i LEFT JOIN identity_issue link ON link.issue_id=i.id
LEFT JOIN canonical_record r ON r.version_id=coalesce(i.version_id,link.version_id);
