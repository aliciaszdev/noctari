-- Apply to a separate mutable database. Compendium references are stable text IDs.
PRAGMA foreign_keys=ON;
CREATE TABLE campaign(id TEXT PRIMARY KEY, title TEXT NOT NULL, format_version TEXT NOT NULL);
CREATE TABLE campaign_source(
    campaign_id TEXT NOT NULL REFERENCES campaign ON DELETE CASCADE,
    source_id TEXT NOT NULL, selected_version TEXT, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    PRIMARY KEY(campaign_id,source_id)
);
CREATE TABLE actor_instance(
    id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaign ON DELETE CASCADE,
    template_id TEXT, template_digest TEXT, name TEXT NOT NULL,
    faction TEXT, controller TEXT, initiative_group TEXT,
    current_hp INTEGER, initiative REAL, mutable_state TEXT NOT NULL CHECK(json_valid(mutable_state))
);
CREATE TABLE actor_profile(
    actor_id TEXT NOT NULL REFERENCES actor_instance ON DELETE CASCADE, profile_key TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('identity','cosmetic','mechanical','equipment','phase')),
    template_id TEXT, patch TEXT NOT NULL CHECK(json_valid(patch)),
    preserve TEXT NOT NULL CHECK(json_valid(preserve)), restore TEXT NOT NULL CHECK(json_valid(restore)),
    PRIMARY KEY(actor_id,profile_key)
);
CREATE TABLE homebrew_template(
    id TEXT PRIMARY KEY, category TEXT NOT NULL, format_version TEXT NOT NULL,
    definition TEXT NOT NULL CHECK(json_valid(definition))
);
