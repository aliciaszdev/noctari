CREATE TABLE IF NOT EXISTS glossary_version (
    id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK(version > 0),
    english TEXT NOT NULL,
    spanish TEXT NOT NULL,
    context TEXT NOT NULL,
    source TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY(id, version)
) STRICT;

CREATE VIEW IF NOT EXISTS current_glossary AS
SELECT entry.*
FROM glossary_version entry
WHERE entry.version = (
    SELECT max(version) FROM glossary_version prior WHERE prior.id = entry.id
);

CREATE INDEX IF NOT EXISTS draft_category ON draft(category, id);
CREATE INDEX IF NOT EXISTS draft_source_ref ON draft(source_ref, id);

PRAGMA user_version=2;
