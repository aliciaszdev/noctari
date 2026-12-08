import re
import time
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator

from common import DATA, NORMALIZED, ORIGINALS, ROOT, compact, decode, digest, normalized, sha, write_json
from normalize import Index, approx_pairs, clean_url, description, document_records, match_srd_creatures, open5e_records, open5e_snapshot, snapshots, spanish

PHASES = {"special_abilities":"trait","traits":"trait","actions":"action","bonus_actions":"bonus_action",
          "reactions":"reaction","legendary_actions":"legendary_action","lair_actions":"lair_action",
          "regional_effects":"regional_effect"}
PROFILE_FIELDS = ("strength","dexterity","constitution","intelligence","wisdom","charisma","speed","senses",
                  "languages","damage_vulnerabilities","damage_resistances","damage_immunities","condition_immunities",
                  "proficiencies","proficiency_bonus","ability_scores","resistances_and_immunities","saving_throws",
                  "skill_bonuses","passive_perception","armor_detail","speed_all","hit_points_roll",
                  "speed_text","skills_text","senses_text","saving_throws_text","damage_vulnerabilities_text",
                  "damage_resistances_text","damage_immunities_text","condition_immunities_text","profile_role")
RECORD_SCHEMA = Draft202012Validator(decode(DATA / "Esquemas/record_schema.json"))


def audit_archive(index):
    baseline = {record.external_id: record.payload for record in index.records}
    downloaded, issues = 0, []
    for kind, external, _, payload in snapshots("bits-archive"):
        downloaded += 1
        key = f"{kind}:{external}"
        if key not in baseline:
            issues.append(("snapshot_difference",key,"ID del archivo ausente en la instantánea vigente"))
        elif {k:v for k,v in payload.items() if k != "url"} != {
                k:v for k,v in baseline[key].items() if k != "url"}:
            issues.append(("snapshot_difference",key,"Cambió el contenido del registro entre instantáneas"))
    return downloaded, issues


def proposals(index):
    yield "bits",index.records,[],len(index.records),[]
    versions, issues, total = spanish(index)
    yield "magical20",versions,issues,total,[]
    archive_count, archive_issues = audit_archive(index)
    yield "bits-archive",[],archive_issues,archive_count,[]
    versions, issues, total = open5e_records(index)
    if total:
        yield "open5e",versions,issues,total,[]
    versions, issues, total = open5e_snapshot(index)
    if total:
        yield "open5e-data",versions,issues,total,[]
    grouped = defaultdict(list)
    for path in sorted((NORMALIZED / "documents").glob("*.json")):
        doc = decode(path)
        if sha(ROOT / doc["file"]) != doc["sha256"]:
            raise ValueError(f"{path.name}: el PDF cambió después de la extracción")
        grouped[doc["metadata"].get("source_id",doc["source_id"])].append(doc)
    for doc in grouped["srd-es"]:
        match_srd_creatures(doc,index)
    for sid, documents in grouped.items():
        records, issues, total = [], [], 0
        for doc in documents:
            items, warnings, count = document_records(doc,index)
            records.extend(items)
            issues.extend(warnings)
            total += count
            for page, _, _, _, _, _, flags in doc["pages"]:
                if "ocr_candidate" in flags:
                    issues.append(("ocr_candidate",f"{Path(doc['file']).name}:p{page}","Capa de texto escasa. Revisar si contiene texto útil."))
        issues.extend(approx_pairs(records,index))
        yield sid,records,issues,total,documents


def source_files(source_id, documents):
    folder = ORIGINALS / source_id
    acquired = decode(folder / "acquisition.json") if (folder / "acquisition.json").exists() else {}
    paths = {ROOT / doc["file"] for doc in documents}
    paths.update(folder / name for name in acquired)
    for name in ("README.md","LICENSE.md"):
        if (folder / name).is_file():
            paths.add(folder / name)
    for file in sorted(paths):
        checksum = sha(file)
        metadata = acquired.get(file.relative_to(folder).as_posix(),{}) if file.is_relative_to(folder) else {}
        if metadata and checksum != metadata["sha256"]:
            raise ValueError(f"El archivo no coincide con su manifiesto: {file.name}")
        yield (source_id,file.relative_to(ROOT).as_posix(),checksum,file.stat().st_size,metadata.get("acquired"))


def scalar(value):
    if isinstance(value,dict):
        return value.get("index",value.get("key",value.get("name")))
    return value


def parse_flag(value):
    if isinstance(value,bool) or value is None:
        return value
    return {"si":1,"true":1,"verdadero":1,"no":0,"false":0,"falso":0}.get(normalized(str(value)))


def projection(db, version_id, record, index):
    data = record.payload
    level = data.get("level")
    if record.category=="spell" and str(level).isdigit():
        components = data.get("components")
        if "verbal" in data:
            components = {k:data.get(k) for k in ("verbal","somatic","material","material_specified","material_cost","material_consumed")}
        db.execute("INSERT OR REPLACE INTO spell VALUES(?,?,?,?,?,?,?,?,?)",
                   (version_id,int(level),scalar(data.get("school")),data.get("casting_time"),
                    data.get("range_text") if "range_text" in data else data.get("range"),
                    data.get("duration"),parse_flag(data.get("concentration")),parse_flag(data.get("ritual")),compact(components)))
    if record.category=="creature" and "hit_points" in data:
        ac = data.get("armor_class")
        if isinstance(ac,list):
            ac = next((part.get("value") for part in ac if isinstance(part,dict)),None)
        db.execute("INSERT OR REPLACE INTO creature VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (version_id,data.get("challenge_rating"),data.get("xp",data.get("experience_points")),
                    scalar(data.get("size")),scalar(data.get("type")),data.get("alignment"),ac,data.get("hit_points"),
                    data.get("hit_dice"),compact({k:data[k] for k in PROFILE_FIELDS if k in data})))
    if record.category=="progression":
        cls = data["class"]["index"]
        class_id = "class:artificer" if cls=="artificer" else index.by_external.get(("class",cls))
        subclass_id = index.by_external.get(("subclass",data.get("subclass",{}).get("index")))
        if class_id:
            db.execute("INSERT OR REPLACE INTO progression VALUES(?,?,?,?,?,?,?,?)",
                       (version_id,class_id,subclass_id,data["level"],data.get("prof_bonus"),
                        compact(data.get("features")),compact(data.get("spellcasting")),
                        compact({k:data[k] for k in ("class_specific","subclass_specific","ability_score_bonuses") if k in data})))
    if record.category=="creature":
        action_counts = defaultdict(int)
        for key, phase in PHASES.items():
            for action in data.get(key) or []:
                if isinstance(action,dict) and action.get("name"):
                    actual_phase = phase
                    if key == "actions":
                        phase_key = normalized(str(action.get("action_type",action.get("type","")))).replace(" ","_")
                        actual_phase = PHASES.get(phase_key+"s",phase_key if phase_key in PHASES.values() else phase)
                    ordinal = action_counts[actual_phase]
                    action_counts[actual_phase] += 1
                    db.execute("INSERT INTO action(version_id,phase,ordinal,name,payload) VALUES(?,?,?,?,?) "
                               "ON CONFLICT(version_id,phase,ordinal) DO NOTHING",
                               (version_id,actual_phase,ordinal,action["name"],compact(action)))


def write_record(db, sid, run_id, record, index, issues):
    RECORD_SCHEMA.validate(asdict(record))
    payload = compact(record.payload)
    checksum = digest(asdict(record))
    db.execute("""INSERT INTO entity(id,category,canonical_key,original_language) VALUES(?,?,?,?)
                  ON CONFLICT(id) DO NOTHING""",
               (record.id,record.category,record.id.split(":",1)[1],"en" if record.id in index.by_external.values() else record.lang))
    version_id = db.execute("""INSERT INTO entity_version(entity_id,source_id,run_id,external_id,file,page,page_printed,digest,
                  payload,review,active) VALUES(?,?,?,?,?,?,?,?,?,?,1)
                  ON CONFLICT(source_id,external_id,digest) DO UPDATE SET active=1 RETURNING id""",
               (record.id,sid,run_id,record.external_id,record.file,record.page,record.printed,checksum,payload,record.review)).fetchone()[0]
    db.execute("INSERT INTO run_version VALUES(?,?)",(run_id,version_id))
    if record.name:
        db.execute("""INSERT INTO label(entity_id,version_id,lang,name,description,role) VALUES(?,?,?,?,?,'name')
                      ON CONFLICT(version_id,lang,name,role) DO NOTHING""",
                   (record.id,version_id,record.lang,record.name,description(record.payload)))
    for alias in record.aliases:
        db.execute("""INSERT INTO label(entity_id,version_id,lang,name,role) VALUES(?,?,?,?,'alias')
                      ON CONFLICT(version_id,lang,name,role) DO NOTHING""",(record.id,version_id,record.lang,alias))
    for field in record.payload:
        if field in {"url","index","image"}:
            continue
        db.execute("""INSERT INTO field_evidence(version_id,source_id,file,page,field_path,method,value,confidence)
                      VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(version_id,source_id,file,field_path) DO NOTHING""",
                   (version_id,sid,record.file,record.page,f"$.{field}",record.evidence,None,record.review))
    projection(db,version_id,record,index)
    for field, url in record.links:
        target = url.removeprefix("entity:") if url.startswith("entity:") else index.by_url.get(clean_url(url))
        if not target:
            issues.append(("unresolved_reference",f"{record.external_id}:{field}",url))
            continue
        db.execute("INSERT INTO relation VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                   (version_id,target,re.sub(r"\[\d+\]","",field).split(".")[-1],field))
        if field=="$.variant_of":
            db.execute("INSERT INTO variant VALUES(?,?,'official_variant') ON CONFLICT DO NOTHING",(version_id,target))
    return version_id


def store_documents(db,sid,documents):
    for document in documents:
        doc_key = document["source_id"]
        if doc_key != sid:
            db.execute("""INSERT INTO source(id,title,url,publisher,kind,language,version,content_license,code_license,access,authority,notes)
                       SELECT ?,?,url,publisher,kind,language,version,content_license,code_license,access,authority,notes
                       FROM source WHERE id=? ON CONFLICT(id) DO NOTHING""",(doc_key,Path(document["file"]).stem,sid))
        db.execute("""INSERT INTO document VALUES(?,?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET
                      path=excluded.path,sha256=excluded.sha256,page_count=excluded.page_count,
                      metadata=excluded.metadata,outline=excluded.outline""",
                   (doc_key,document["file"],document["sha256"],len(document["pages"]),compact(document["metadata"]),
                    compact(document["outline"])))
        db.executemany("""INSERT INTO document_page VALUES(?,?,?,?,?,?,?,?)
                          ON CONFLICT(source_id,page) DO UPDATE SET printed=excluded.printed,method=excluded.method,
                          text_length=excluded.text_length,confidence=excluded.confidence,image_count=excluded.image_count,
                          flags=excluded.flags""",
                       ((doc_key,*page[:-1],compact(page[-1])) for page in document["pages"]))


def load(db, sid, records, issues, total, documents, index):
    start = time.perf_counter()
    files = list(source_files(sid,documents))
    checksum = digest({"files":files,"records":[digest(asdict(r)) for r in records],"issues":issues,
                       "implementation": [sha(Path(__file__)),sha(Path(__file__).with_name("normalize.py")),
                                          sha(DATA / "Esquemas/record_schema.json")]})
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        db.execute("BEGIN IMMEDIATE")
        active = db.execute("SELECT fingerprint FROM import_run WHERE source_id=? AND status='complete' AND stage='base' ORDER BY id DESC LIMIT 1",(sid,)).fetchone()
        if active and active[0]==checksum:
            db.rollback()
            return "unchanged"
        known = {row[0] for row in db.execute("SELECT id FROM entity")}
        new_count = len({r.id for r in records} - known)
        run = db.execute("""INSERT INTO import_run(source_id,fingerprint,started,elapsed_ms,status,read_count,new_count,
                         duplicate_count) VALUES(?,?,?,?,?,?,?,?)""",
                         (sid,checksum,started,0.0,"complete",total,new_count,len(records)-new_count)).lastrowid
        db.executemany("INSERT OR IGNORE INTO source_file VALUES(?,?,?,?,?)",files)
        db.execute("""UPDATE entity_version SET active=0 WHERE source_id=? AND external_id NOT LIKE '01b:%'""",(sid,))
        db.execute("UPDATE issue SET active=0 WHERE source_id=?",(sid,))
        db.executemany("""INSERT INTO entity(id,category,canonical_key,original_language) VALUES(?,?,?,?)
                          ON CONFLICT(id) DO NOTHING""",
                       ((r.id,r.category,r.id.split(":",1)[1],r.lang) for r in records))
        store_documents(db,sid,documents)
        observed = set()
        for record in records:
            if record.external_id in observed:
                raise ValueError(f"Identificador repetido en {sid}: {record.external_id}")
            observed.add(record.external_id)
            write_record(db,sid,run,record,index,issues)
        db.executemany("""INSERT INTO issue(source_id,kind,location,detail) VALUES(?,?,?,?)
                          ON CONFLICT(source_id,kind,location,detail) DO UPDATE SET active=1""",
                       ((sid,*issue) for issue in issues))
        db.execute("UPDATE import_run SET elapsed_ms=? WHERE id=?",((time.perf_counter()-start)*1000,run))
        db.commit()
        return "complete"
    except Exception as error:
        db.rollback()
        with db:
            db.execute("""INSERT INTO import_run(source_id,fingerprint,started,elapsed_ms,status,read_count,new_count,
                         duplicate_count,error) VALUES(?,?,?,?,?,?,?,?,?)""",
                       (sid,checksum,started,(time.perf_counter()-start)*1000,"failed",total,0,0,str(error)))
        raise


def import_all(db, *, only=None, export_stage=True):
    index = Index()
    results = {}
    for sid, records, issues, total, docs in proposals(index):
        if only and sid not in only:
            continue
        if export_stage:
            # Stage batches by source. Original payloads stay in the local source store and SQLite.
            write_json(NORMALIZED / "batches" / f"{sid}.json",{
                "read":total,"planned":len(records),
                "records":[{"id":r.id,"external_id":r.external_id,"file":r.file,"page":r.page,"language":r.lang} for r in records],
                "issues":issues})
        results[sid] = load(db,sid,records,issues,total,docs,index)
    return results
