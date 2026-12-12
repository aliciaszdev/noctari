DROP VIEW IF EXISTS current_glossary;
DROP INDEX IF EXISTS draft_category;
DROP INDEX IF EXISTS draft_source_ref;

-- Studio 1 ignores the surviving glossary table and the typed fields in draft versions.
PRAGMA user_version=1;
