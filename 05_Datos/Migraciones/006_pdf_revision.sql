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
