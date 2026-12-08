CREATE TABLE source (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT, publisher TEXT,
    kind TEXT NOT NULL CHECK(kind IN ('dataset','reference','manual')),
    edition TEXT NOT NULL DEFAULT '2014' CHECK(edition='2014'),
    language TEXT, version TEXT, content_license TEXT NOT NULL, code_license TEXT,
    access TEXT NOT NULL CHECK(access IN ('open','local','reference','review')),
    authority TEXT NOT NULL, notes TEXT
) STRICT;
CREATE TABLE import_run (
    id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES source,
    fingerprint TEXT NOT NULL, started TEXT NOT NULL, elapsed_ms REAL NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('complete','failed')),
    read_count INTEGER NOT NULL, new_count INTEGER NOT NULL,
    duplicate_count INTEGER NOT NULL, error TEXT
) STRICT;
CREATE INDEX import_completed ON import_run(source_id,id DESC) WHERE status='complete';
CREATE TABLE source_file (
    source_id TEXT NOT NULL REFERENCES source, path TEXT NOT NULL, sha256 TEXT NOT NULL,
    byte_count INTEGER NOT NULL, acquired TEXT, PRIMARY KEY(source_id,path,sha256)
) STRICT;
CREATE TABLE category (
    id TEXT PRIMARY KEY, label_es TEXT NOT NULL
) STRICT;
CREATE TABLE entity (
    id TEXT PRIMARY KEY, category TEXT NOT NULL REFERENCES category,
    canonical_key TEXT NOT NULL, scope TEXT NOT NULL DEFAULT 'official'
        CHECK(scope IN ('official','third_party','homebrew')),
    original_language TEXT NOT NULL,
    UNIQUE(category,canonical_key,scope)
) STRICT;
CREATE TABLE entity_version (
    id INTEGER PRIMARY KEY, entity_id TEXT NOT NULL REFERENCES entity,
    source_id TEXT NOT NULL REFERENCES source, run_id INTEGER NOT NULL REFERENCES import_run,
    external_id TEXT NOT NULL, file TEXT NOT NULL, page INTEGER, page_printed TEXT,
    digest TEXT NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)),
    review TEXT NOT NULL DEFAULT 'normalized' CHECK(review IN
        ('extracted','normalized','linked','pending','contrasted','validated')),
    automation TEXT NOT NULL DEFAULT 'pending' CHECK(automation IN ('pending','structured','implemented','tested')),
    active INTEGER NOT NULL CHECK(active IN (0,1)),
    UNIQUE(source_id,external_id,digest), UNIQUE(id,entity_id)
) STRICT;
CREATE UNIQUE INDEX active_external_id ON entity_version(source_id,external_id) WHERE active=1;
CREATE INDEX versions_entity ON entity_version(entity_id,active,source_id);
CREATE TABLE run_version (
    run_id INTEGER NOT NULL REFERENCES import_run, version_id INTEGER NOT NULL REFERENCES entity_version,
    PRIMARY KEY(run_id,version_id)
) STRICT;
CREATE TABLE field_evidence (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES entity_version,
    source_id TEXT NOT NULL REFERENCES source, file TEXT NOT NULL, page INTEGER,
    field_path TEXT NOT NULL, method TEXT NOT NULL,
    value TEXT CHECK(value IS NULL OR json_valid(value)), confidence TEXT NOT NULL,
    UNIQUE(version_id,source_id,file,field_path)
) STRICT;
CREATE TABLE label (
    id INTEGER PRIMARY KEY, entity_id TEXT NOT NULL REFERENCES entity,
    version_id INTEGER NOT NULL, lang TEXT NOT NULL, name TEXT NOT NULL, description TEXT,
    role TEXT NOT NULL CHECK(role IN ('name','alias')),
    FOREIGN KEY(version_id,entity_id) REFERENCES entity_version(id,entity_id),
    UNIQUE(version_id,lang,name,role)
) STRICT;
CREATE INDEX labels_lookup ON label(entity_id,lang,role);
CREATE VIRTUAL TABLE label_fts USING fts5(name, description, content='label', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER label_ai AFTER INSERT ON label BEGIN
    INSERT INTO label_fts(rowid,name,description) VALUES(new.id,new.name,new.description);
END;
CREATE TRIGGER label_ad AFTER DELETE ON label BEGIN
    INSERT INTO label_fts(label_fts,rowid,name,description) VALUES('delete',old.id,old.name,old.description);
END;
CREATE TRIGGER label_au AFTER UPDATE ON label BEGIN
    INSERT INTO label_fts(label_fts,rowid,name,description) VALUES('delete',old.id,old.name,old.description);
    INSERT INTO label_fts(rowid,name,description) VALUES(new.id,new.name,new.description);
END;
CREATE TABLE relation (
    version_id INTEGER NOT NULL REFERENCES entity_version, target_id TEXT NOT NULL REFERENCES entity,
    kind TEXT NOT NULL, field_path TEXT NOT NULL,
    PRIMARY KEY(version_id,target_id,kind,field_path)
) STRICT;
CREATE INDEX relations_target ON relation(target_id,kind,version_id);
CREATE TABLE variant (
    version_id INTEGER NOT NULL REFERENCES entity_version, base_entity_id TEXT NOT NULL REFERENCES entity,
    kind TEXT NOT NULL CHECK(kind IN ('revision','erratum','official_variant','optional','setting','third_party')),
    PRIMARY KEY(version_id,base_entity_id,kind)
) STRICT;
CREATE TABLE spell (
    version_id INTEGER PRIMARY KEY REFERENCES entity_version, level INTEGER NOT NULL CHECK(level BETWEEN 0 AND 9),
    school TEXT, casting_time TEXT, range_text TEXT, duration TEXT, concentration INTEGER CHECK(concentration IN (0,1)),
    ritual INTEGER CHECK(ritual IN (0,1)), components TEXT CHECK(json_valid(components))
) STRICT;
CREATE INDEX spell_level ON spell(level,version_id);
CREATE TABLE creature (
    version_id INTEGER PRIMARY KEY REFERENCES entity_version, cr REAL CHECK(cr>=0), xp INTEGER CHECK(xp>=0),
    size TEXT, creature_type TEXT, alignment TEXT, armor_class INTEGER, hp INTEGER, hit_dice TEXT,
    profile TEXT NOT NULL CHECK(json_valid(profile))
) STRICT;
CREATE INDEX creature_cr ON creature(cr,version_id);
CREATE TABLE progression (
    version_id INTEGER PRIMARY KEY REFERENCES entity_version, class_id TEXT NOT NULL REFERENCES entity,
    subclass_id TEXT REFERENCES entity, level INTEGER NOT NULL CHECK(level BETWEEN 1 AND 20),
    proficiency_bonus INTEGER, features TEXT CHECK(json_valid(features)), spellcasting TEXT CHECK(json_valid(spellcasting)),
    resources TEXT CHECK(json_valid(resources))
) STRICT;
CREATE INDEX progression_lookup ON progression(class_id,level);
CREATE TABLE action (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES entity_version,
    phase TEXT NOT NULL CHECK(phase IN ('trait','action','bonus_action','reaction','legendary_action','lair_action','regional_effect')),
    ordinal INTEGER NOT NULL, name TEXT NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)),
    UNIQUE(version_id,phase,ordinal)
) STRICT;
CREATE TABLE issue (
    id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES source, version_id INTEGER REFERENCES entity_version,
    kind TEXT NOT NULL, location TEXT NOT NULL, detail TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    UNIQUE(source_id,kind,location,detail)
) STRICT;
CREATE TABLE document (
    source_id TEXT PRIMARY KEY REFERENCES source, path TEXT NOT NULL, sha256 TEXT NOT NULL,
    page_count INTEGER NOT NULL, metadata TEXT NOT NULL CHECK(json_valid(metadata)),
    outline TEXT NOT NULL CHECK(json_valid(outline))
) STRICT;
CREATE TABLE document_page (
    source_id TEXT NOT NULL REFERENCES document, page INTEGER NOT NULL, printed TEXT,
    method TEXT NOT NULL, text_length INTEGER NOT NULL, confidence TEXT NOT NULL,
    image_count INTEGER NOT NULL, flags TEXT NOT NULL CHECK(json_valid(flags)),
    PRIMARY KEY(source_id,page)
) STRICT;
CREATE TABLE mechanic (
    id TEXT NOT NULL, version TEXT NOT NULL, definition TEXT NOT NULL CHECK(json_valid(definition)),
    implementation TEXT NOT NULL CHECK(implementation IN ('pending','implemented','tested')),
    PRIMARY KEY(id,version)
) STRICT;
CREATE TABLE mechanic_case (
    id TEXT PRIMARY KEY, entity_id TEXT REFERENCES entity, source_id TEXT NOT NULL REFERENCES source,
    evidence TEXT NOT NULL, definition TEXT NOT NULL CHECK(json_valid(definition))
) STRICT;
CREATE TABLE mechanic_trigger (
    case_id TEXT NOT NULL REFERENCES mechanic_case ON DELETE CASCADE,
    ordinal INTEGER NOT NULL, event TEXT NOT NULL, priority INTEGER NOT NULL, timing TEXT NOT NULL,
    PRIMARY KEY(case_id,ordinal)
) STRICT;
CREATE INDEX trigger_dispatch ON mechanic_trigger(event,timing,priority);
CREATE VIEW current_entity AS
SELECT e.id,e.category,e.scope,
    (SELECT l.name FROM label l JOIN entity_version v ON v.id=l.version_id JOIN source s ON s.id=v.source_id
     WHERE l.entity_id=e.id AND l.role='name' AND l.lang='es' AND v.active=1
     ORDER BY CASE s.authority WHEN 'publisher' THEN 0 WHEN 'publisher_local' THEN 1 ELSE 2 END,l.id LIMIT 1) AS name_es,
    (SELECT l.name FROM label l JOIN entity_version v ON v.id=l.version_id
     WHERE l.entity_id=e.id AND l.role='name' AND l.lang='en' AND v.active=1
     ORDER BY CASE v.source_id WHEN 'bits' THEN 0 ELSE 1 END,l.id LIMIT 1) AS name_en
FROM entity e WHERE EXISTS(SELECT 1 FROM entity_version v WHERE v.entity_id=e.id AND v.active=1);

ALTER TABLE import_run ADD COLUMN stage TEXT NOT NULL DEFAULT 'base';
CREATE INDEX run_stage ON import_run(source_id,stage,id DESC);

CREATE TABLE source_review (
    source_id TEXT NOT NULL REFERENCES source,
    file TEXT NOT NULL,
    external_key TEXT NOT NULL,
    model TEXT NOT NULL,
    disposition TEXT NOT NULL CHECK(disposition IN (
        'duplicate','historical','entity','component','reference','metadata',
        'translation','untranslated','unresolved','empty'
    )),
    entity_id TEXT REFERENCES entity,
    parent_key TEXT,
    rationale TEXT NOT NULL,
    digest TEXT NOT NULL,
    detail TEXT CHECK(detail IS NULL OR json_valid(detail)),
    PRIMARY KEY(source_id,file,external_key)
) STRICT;
CREATE INDEX review_model ON source_review(source_id,model,disposition);
CREATE INDEX review_entity ON source_review(entity_id,model) WHERE entity_id IS NOT NULL;

CREATE TABLE manual_inventory (
    source_id TEXT NOT NULL REFERENCES document,
    category TEXT NOT NULL REFERENCES category,
    chapter TEXT NOT NULL,
    entry_key TEXT NOT NULL,
    title TEXT NOT NULL,
    index_page INTEGER NOT NULL,
    page INTEGER NOT NULL,
    method TEXT NOT NULL,
    matches TEXT NOT NULL CHECK(json_valid(matches) AND json_type(matches)='array'),
    PRIMARY KEY(source_id,category,chapter,entry_key),
    FOREIGN KEY(source_id,index_page) REFERENCES document_page(source_id,page),
    FOREIGN KEY(source_id,page) REFERENCES document_page(source_id,page)
) STRICT;
CREATE INDEX inventory_target ON manual_inventory(source_id,page,category);

CREATE TABLE issue_resolution (
    issue_id INTEGER PRIMARY KEY REFERENCES issue,
    reason TEXT NOT NULL,
    source_id TEXT NOT NULL,
    file TEXT NOT NULL,
    external_key TEXT NOT NULL,
    FOREIGN KEY(source_id,file,external_key) REFERENCES source_review(source_id,file,external_key)
) STRICT;

CREATE VIEW open5e_feature_levels AS
SELECT item.entity_id AS feature_id,r.target_id AS class_or_subclass_id,
       CAST(json_extract(item.detail,'$.level') AS INTEGER) AS level,item.external_key,
       json_extract(item.detail,'$.detail') AS details,json_extract(item.detail,'$.column_value') AS progression_value
FROM source_review item
JOIN entity_version v ON v.entity_id=item.entity_id AND v.source_id='open5e-data' AND v.active
JOIN relation r ON r.version_id=v.id AND r.kind='parent'
WHERE item.source_id='open5e-data' AND item.model='ClassFeatureItem' AND item.disposition='component'
  AND v.external_id='01b:ClassFeature:'||item.parent_key
  AND CAST(json_extract(item.detail,'$.level') AS INTEGER) BETWEEN 1 AND 20;

CREATE VIEW open5e_creature_resources AS
SELECT entity_id,external_key,parent_key,json_extract(detail,'$.name') AS name,
       json_extract(detail,'$.uses_type') AS uses_type,json_extract(detail,'$.uses_param') AS uses_parameter,
       json_extract(detail,'$.legendary_action_cost') AS legendary_cost
FROM source_review WHERE source_id='open5e-data' AND model='CreatureAction' AND disposition='component'
  AND (json_extract(detail,'$.uses_type') IS NOT NULL OR json_extract(detail,'$.legendary_action_cost') IS NOT NULL);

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

CREATE TABLE pdf_run (
    id INTEGER PRIMARY KEY,
    started TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    finished TEXT,
    scope TEXT NOT NULL CHECK(scope IN ('inventory','pilot')),
    status TEXT NOT NULL CHECK(status IN ('running','complete','failed','interrupted')),
    versions TEXT NOT NULL CHECK(json_valid(versions)),
    metrics TEXT CHECK(metrics IS NULL OR json_valid(metrics))
) STRICT;

CREATE TABLE pdf_document (
    id INTEGER PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES source,
    digest TEXT NOT NULL,
    page_count INTEGER NOT NULL CHECK(page_count>0),
    metadata TEXT NOT NULL CHECK(json_valid(metadata)),
    UNIQUE(source_id,digest)
) STRICT;

CREATE TABLE pdf_page (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES pdf_document,
    physical INTEGER NOT NULL CHECK(physical>0),
    printed TEXT,
    printed_method TEXT NOT NULL,
    layout_version TEXT NOT NULL,
    layout TEXT NOT NULL,
    method TEXT NOT NULL,
    flags TEXT NOT NULL CHECK(json_valid(flags)),
    geometry TEXT NOT NULL CHECK(json_valid(geometry)),
    run_id INTEGER NOT NULL REFERENCES pdf_run,
    UNIQUE(document_id,physical,layout_version,method)
) STRICT;

CREATE TABLE pdf_run_page (
    run_id INTEGER NOT NULL REFERENCES pdf_run,
    page_id INTEGER NOT NULL REFERENCES pdf_page,
    cached INTEGER NOT NULL CHECK(cached IN (0,1)),
    elapsed_ms REAL NOT NULL,
    PRIMARY KEY(run_id,page_id)
) STRICT;

CREATE TABLE pdf_block (
    page_id INTEGER NOT NULL REFERENCES pdf_page,
    ordinal INTEGER NOT NULL,
    native_order INTEGER NOT NULL,
    native_block INTEGER NOT NULL,
    region INTEGER NOT NULL,
    kind TEXT NOT NULL,
    bbox TEXT NOT NULL CHECK(json_valid(bbox)),
    font TEXT NOT NULL,
    font_size REAL NOT NULL,
    flags INTEGER NOT NULL,
    raw TEXT NOT NULL,
    reconstructed TEXT NOT NULL,
    PRIMARY KEY(page_id,ordinal)
) STRICT;

CREATE TABLE pdf_correction (
    page_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    kind TEXT NOT NULL,
    reason TEXT NOT NULL,
    confidence TEXT NOT NULL,
    original TEXT NOT NULL,
    reconstructed TEXT NOT NULL,
    PRIMARY KEY(page_id,ordinal,kind),
    FOREIGN KEY(page_id,ordinal) REFERENCES pdf_block
) STRICT;

CREATE TABLE pdf_inventory (
    document_id INTEGER NOT NULL REFERENCES pdf_document,
    physical INTEGER NOT NULL CHECK(physical>0),
    method TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    origin TEXT NOT NULL,
    PRIMARY KEY(document_id,physical,method,category,title,origin)
) STRICT;

CREATE TABLE pdf_candidate (
    id TEXT PRIMARY KEY,
    page_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    extractor TEXT NOT NULL,
    version TEXT NOT NULL,
    run_id INTEGER NOT NULL REFERENCES pdf_run,
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('entity','component','variant','revision','reference','localizer','partial','heading','fragment')),
    resolution TEXT NOT NULL CHECK(resolution IN ('matched','new_candidate','ambiguous','documentary')),
    canonical_id TEXT,
    origin_version_id INTEGER REFERENCES entity_version,
    provenance TEXT NOT NULL CHECK(json_valid(provenance)),
    fields TEXT NOT NULL CHECK(json_valid(fields)),
    flags TEXT NOT NULL CHECK(json_valid(flags)),
    FOREIGN KEY(page_id,ordinal) REFERENCES pdf_block,
    CHECK((resolution='matched')=(canonical_id IS NOT NULL))
) STRICT;
CREATE INDEX pdf_candidate_by_page ON pdf_candidate(page_id,ordinal);
CREATE INDEX pdf_candidate_kind ON pdf_candidate(category,resolution);

CREATE TABLE pdf_field (
    candidate_id TEXT NOT NULL REFERENCES pdf_candidate ON DELETE CASCADE,
    path TEXT NOT NULL,
    page_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    sequence INTEGER NOT NULL,
    value TEXT NOT NULL CHECK(json_valid(value) AND json_type(value)<>'null'),
    state TEXT NOT NULL CHECK(state IN ('found','extracted','reconstructed','structured','contrasted','ambiguous','pending')),
    method TEXT NOT NULL,
    confidence TEXT NOT NULL,
    PRIMARY KEY(candidate_id,path,sequence),
    FOREIGN KEY(page_id,ordinal) REFERENCES pdf_block
) STRICT;
CREATE INDEX pdf_field_block ON pdf_field(page_id,ordinal);

CREATE TABLE pdf_table_cell (
    candidate_id TEXT NOT NULL REFERENCES pdf_candidate ON DELETE CASCADE,
    row_no INTEGER NOT NULL,
    column_no INTEGER NOT NULL,
    row_span INTEGER NOT NULL DEFAULT 1 CHECK(row_span>0),
    column_span INTEGER NOT NULL DEFAULT 1 CHECK(column_span>0),
    page_id INTEGER NOT NULL REFERENCES pdf_page,
    bbox TEXT NOT NULL CHECK(json_valid(bbox)),
    raw TEXT,
    value TEXT CHECK(value IS NULL OR json_valid(value)),
    PRIMARY KEY(candidate_id,row_no,column_no)
) STRICT;

CREATE TABLE pdf_recipe (
    document_id INTEGER NOT NULL REFERENCES pdf_document,
    fingerprint TEXT NOT NULL,
    run_id INTEGER NOT NULL REFERENCES pdf_run,
    candidate_count INTEGER NOT NULL,
    PRIMARY KEY(document_id,fingerprint)
) STRICT;

CREATE VIEW pdf_evidence AS
SELECT f.candidate_id,f.path,f.sequence,f.value,f.state,f.method,f.confidence,
       json_extract(c.fields,'$."'||f.path||'"') AS field_value,
       c.extractor,c.version,c.run_id,c.origin_version_id,d.source_id,d.digest,
       p.physical,p.printed,b.bbox,b.raw,b.reconstructed,p.method AS page_method
FROM pdf_field f JOIN pdf_candidate c ON c.id=f.candidate_id
JOIN pdf_page p ON p.id=f.page_id JOIN pdf_document d ON d.id=p.document_id
JOIN pdf_block b ON b.page_id=f.page_id AND b.ordinal=f.ordinal;

CREATE VIEW pdf_candidate_page AS
SELECT c.*,d.source_id,d.digest,p.physical,p.printed,b.bbox,b.raw AS raw_heading
FROM pdf_candidate c JOIN pdf_page p ON p.id=c.page_id
JOIN pdf_document d ON d.id=p.document_id
JOIN pdf_block b ON b.page_id=c.page_id AND b.ordinal=c.ordinal;

CREATE VIEW pdf_block_role AS
WITH semantic AS (
    SELECT page_id,ordinal,
           CASE kind WHEN 'heading' THEN 'section_heading'
                     WHEN 'fragment' THEN 'fragment'
                     ELSE CASE category WHEN 'table' THEN 'table_heading' ELSE 'entity_heading' END
           END AS classification,2 AS priority
    FROM pdf_candidate
    UNION ALL
    SELECT page_id,ordinal,
           CASE path WHEN 'special_abilities' THEN 'trait' WHEN 'actions' THEN 'action'
                     WHEN 'bonus_actions' THEN 'bonus_action' WHEN 'reactions' THEN 'reaction'
                     WHEN 'legendary_actions' THEN 'legendary_action' WHEN 'lair_actions.paragraphs' THEN 'lair_action'
                     WHEN 'regional_effects.paragraphs' THEN 'regional_effect' WHEN 'example_mentions' THEN 'example'
                     WHEN 'reference_mentions' THEN 'cross_reference' ELSE 'description' END,
           CASE path WHEN 'paragraphs' THEN 0 ELSE 1 END
    FROM pdf_field WHERE path IN ('special_abilities','actions','bonus_actions','reactions','legendary_actions',
                                  'lair_actions.paragraphs','regional_effects.paragraphs','example_mentions','reference_mentions','paragraphs')
), ranked AS (
    SELECT page_id,ordinal,classification,row_number() OVER(PARTITION BY page_id,ordinal ORDER BY priority DESC,classification) AS rank
    FROM semantic
)
SELECT b.*,coalesce(r.classification,b.kind) AS classification FROM pdf_block b
LEFT JOIN ranked r ON r.page_id=b.page_id AND r.ordinal=b.ordinal AND r.rank=1;

CREATE TABLE pdf_revision (
    id TEXT PRIMARY KEY,
    created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    versions TEXT NOT NULL CHECK(json_valid(versions)),
    baseline_sha TEXT NOT NULL,
    metrics TEXT NOT NULL CHECK(json_valid(metrics))
) STRICT;

CREATE TABLE pdf_review_page (
    revision_id TEXT NOT NULL REFERENCES pdf_revision,
    page_id INTEGER NOT NULL,
    source_id TEXT NOT NULL REFERENCES source,
    digest TEXT NOT NULL,
    physical INTEGER NOT NULL CHECK(physical>0),
    printed TEXT,
    method TEXT NOT NULL,
    layout TEXT NOT NULL,
    flags TEXT NOT NULL CHECK(json_valid(flags)),
    geometry TEXT NOT NULL CHECK(json_valid(geometry)),
    previous_flags TEXT NOT NULL CHECK(json_valid(previous_flags)),
    classification TEXT NOT NULL,
    PRIMARY KEY(revision_id,page_id),
    UNIQUE(revision_id,source_id,physical)
) STRICT;

CREATE TABLE pdf_review_block (
    revision_id TEXT NOT NULL,
    page_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    native_order INTEGER NOT NULL,
    region INTEGER NOT NULL,
    kind TEXT NOT NULL,
    bbox TEXT NOT NULL CHECK(json_valid(bbox)),
    raw TEXT NOT NULL,
    reconstructed TEXT NOT NULL,
    PRIMARY KEY(revision_id,page_id,ordinal),
    FOREIGN KEY(revision_id,page_id) REFERENCES pdf_review_page
) STRICT;

CREATE TABLE pdf_review_candidate (
    revision_id TEXT NOT NULL,
    id TEXT NOT NULL,
    page_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    resolution TEXT NOT NULL CHECK(resolution IN ('proposed','ambiguous','documentary','pending')),
    canonical_id TEXT,
    origin_version_id INTEGER REFERENCES entity_version,
    provenance TEXT NOT NULL CHECK(json_valid(provenance)),
    fields TEXT NOT NULL CHECK(json_valid(fields)),
    flags TEXT NOT NULL CHECK(json_valid(flags)),
    status TEXT NOT NULL CHECK(status IN ('extracted','review_pending','blocked','partial','contrasted','eligible')),
    PRIMARY KEY(revision_id,id),
    FOREIGN KEY(revision_id,page_id,ordinal) REFERENCES pdf_review_block
) STRICT;
CREATE INDEX pdf_review_category ON pdf_review_candidate(revision_id,category,status);
CREATE INDEX pdf_review_anchor ON pdf_review_candidate(revision_id,page_id,ordinal);

CREATE TABLE pdf_review_field (
    revision_id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    path TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    page_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    value TEXT NOT NULL CHECK(json_valid(value)),
    state TEXT NOT NULL,
    method TEXT NOT NULL,
    confidence TEXT NOT NULL,
    PRIMARY KEY(revision_id,candidate_id,path,sequence),
    FOREIGN KEY(revision_id,candidate_id) REFERENCES pdf_review_candidate,
    FOREIGN KEY(revision_id,page_id,ordinal) REFERENCES pdf_review_block
) STRICT;
CREATE INDEX pdf_review_field_block ON pdf_review_field(revision_id,page_id,ordinal);

CREATE TABLE pdf_review_cell (
    revision_id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    row_no INTEGER NOT NULL,
    column_no INTEGER NOT NULL,
    row_span INTEGER NOT NULL,
    column_span INTEGER NOT NULL,
    page_id INTEGER NOT NULL,
    bbox TEXT NOT NULL CHECK(json_valid(bbox)),
    raw TEXT,
    value TEXT CHECK(value IS NULL OR json_valid(value)),
    status TEXT NOT NULL CHECK(status IN ('observed','reconstructed','not_applicable','empty','merged','unreadable','pending_review')),
    PRIMARY KEY(revision_id,candidate_id,row_no,column_no),
    FOREIGN KEY(revision_id,candidate_id) REFERENCES pdf_review_candidate,
    FOREIGN KEY(revision_id,page_id) REFERENCES pdf_review_page
) STRICT;

CREATE TABLE pdf_review_issue (
    revision_id TEXT NOT NULL,
    id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    page_id INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    code TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('critical','high','medium','low','informative')),
    explanation TEXT NOT NULL,
    field TEXT NOT NULL,
    value TEXT NOT NULL CHECK(json_valid(value)),
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','resolved','dismissed')),
    PRIMARY KEY(revision_id,id),
    FOREIGN KEY(revision_id,candidate_id) REFERENCES pdf_review_candidate,
    FOREIGN KEY(revision_id,page_id,ordinal) REFERENCES pdf_review_block
) STRICT;
CREATE INDEX pdf_review_issue_candidate ON pdf_review_issue(revision_id,candidate_id,severity);

CREATE VIEW pdf_review_candidate_page AS
SELECT c.*,p.source_id,p.physical,p.printed,p.digest,b.bbox
FROM pdf_review_candidate c JOIN pdf_review_page p USING(revision_id,page_id)
JOIN pdf_review_block b USING(revision_id,page_id,ordinal);

CREATE VIEW pdf_review_evidence AS
SELECT f.*,p.source_id,p.physical,p.printed,p.digest,b.raw,b.reconstructed,b.bbox,
       json_extract(c.fields,'$."'||f.path||'"') AS field_value
FROM pdf_review_field f JOIN pdf_review_page p USING(revision_id,page_id)
JOIN pdf_review_block b USING(revision_id,page_id,ordinal)
JOIN pdf_review_candidate c ON c.revision_id=f.revision_id AND c.id=f.candidate_id;

CREATE VIEW pdf_review_ownership AS
SELECT f.revision_id,f.page_id,f.ordinal,f.candidate_id,
       CASE
           WHEN f.path IN ('raw_name','name') THEN 'heading'
           WHEN f.path IN ('table_title','documentary_owner') THEN 'reference'
           WHEN f.path IN ('paragraphs','variant_paragraphs','benefits','higher_levels') THEN 'body'
           ELSE 'component'
       END AS role
FROM pdf_review_field f;
