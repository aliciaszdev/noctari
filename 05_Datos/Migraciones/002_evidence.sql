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
