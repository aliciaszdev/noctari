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
