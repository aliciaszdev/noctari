CREATE TABLE IF NOT EXISTS draft (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('proposal','variant','homebrew')),
    source_ref TEXT,
    created TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS draft_version (
    draft_id TEXT NOT NULL REFERENCES draft(id),
    version INTEGER NOT NULL CHECK(version>0),
    state TEXT NOT NULL CHECK(state IN ('draft','hidden','archived','inactive','discarded')),
    data TEXT NOT NULL CHECK(json_valid(data)),
    previous INTEGER,
    created TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(draft_id,version),
    FOREIGN KEY(draft_id,previous) REFERENCES draft_version(draft_id,version)
) STRICT;

CREATE TABLE IF NOT EXISTS decision (
    id INTEGER PRIMARY KEY,
    area TEXT NOT NULL CHECK(area IN ('issue','identity')),
    revision TEXT NOT NULL,
    subject TEXT NOT NULL,
    candidate TEXT NOT NULL,
    source_digest TEXT NOT NULL,
    action TEXT NOT NULL,
    data TEXT NOT NULL CHECK(json_valid(data)),
    previous INTEGER REFERENCES decision(id),
    reason TEXT NOT NULL,
    created TEXT NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS decision_subject ON decision(area,revision,subject,id DESC);
CREATE INDEX IF NOT EXISTS decision_candidate ON decision(revision,candidate,id DESC);

CREATE TABLE IF NOT EXISTS link (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    kind TEXT NOT NULL,
    CHECK(source<>target)
) STRICT;
CREATE INDEX IF NOT EXISTS link_source ON link(source);
CREATE INDEX IF NOT EXISTS link_target ON link(target);

CREATE TABLE IF NOT EXISTS link_version (
    link_id TEXT NOT NULL REFERENCES link(id),
    version INTEGER NOT NULL CHECK(version>0),
    active INTEGER NOT NULL CHECK(active IN (0,1)),
    data TEXT NOT NULL CHECK(json_valid(data)),
    reason TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY(link_id,version)
) STRICT;

CREATE VIEW IF NOT EXISTS current_draft AS
SELECT d.*,v.version,v.state,v.data,v.reason,v.created AS updated
FROM draft d JOIN draft_version v ON v.draft_id=d.id AND v.version=(
    SELECT max(version) FROM draft_version WHERE draft_id=d.id);

CREATE VIEW IF NOT EXISTS current_link AS
SELECT l.*,v.version,v.active,v.data,v.reason,v.created
FROM link l JOIN link_version v ON v.link_id=l.id AND v.version=(
    SELECT max(version) FROM link_version WHERE link_id=l.id);
