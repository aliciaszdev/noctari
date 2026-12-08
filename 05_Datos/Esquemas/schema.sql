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
