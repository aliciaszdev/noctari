CREATE TABLE IF NOT EXISTS effective_version (
    revision TEXT NOT NULL,
    reference TEXT NOT NULL,
    edition TEXT NOT NULL,
    version INTEGER NOT NULL CHECK(version > 0),
    previous INTEGER,
    catalogue INTEGER NOT NULL CHECK(catalogue IN (0,1)),
    data TEXT NOT NULL CHECK(json_valid(data)),
    created TEXT NOT NULL,
    PRIMARY KEY(revision, reference, edition, version),
    FOREIGN KEY(revision, reference, edition, previous)
        REFERENCES effective_version(revision, reference, edition, version)
) STRICT;

CREATE VIEW IF NOT EXISTS current_effective AS
SELECT item.* FROM effective_version item
WHERE item.version=(
    SELECT max(v.version) FROM effective_version v
    WHERE (v.revision,v.reference,v.edition)=(item.revision,item.reference,item.edition)
);

PRAGMA user_version=3;
