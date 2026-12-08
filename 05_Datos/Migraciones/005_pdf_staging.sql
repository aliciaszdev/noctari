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
