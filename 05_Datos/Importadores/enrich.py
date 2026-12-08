"""Incremental phase 01B evidence, independent of the original import stage."""
import time
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime

from common import NORMALIZED, compact, digest, normalized, slug
from correspondence import catalogue_titles, add_profile_names
from external_review import archive, magical, open5e_review
from import_data import source_files, write_record
from licensed_rules import foundry, licensed_markdown
from manual_review import MANUALS, review_manual, title_key
from normalize import Index
from official_notes import errata_index


def existing_names(db,index):
    for row in db.execute("""SELECT l.entity_id,e.category,l.lang,l.name
        FROM label l JOIN entity e ON e.id=l.entity_id JOIN entity_version v ON v.id=l.version_id
        WHERE v.active AND l.role='name' AND v.external_id NOT LIKE '01b:%'"""):
        index.by_name[row["lang"],row["category"],normalized(row["name"])].add(row["entity_id"])


def save(db,batch,index,inventory=()):
    sid = batch.source
    files = list(source_files(sid,[])) if batch.evidence else []
    fingerprint = digest({"input":files,"evidence":[asdict(row) for row in batch.evidence],
                          "records":[asdict(record) for record in batch.records],
                          "inventory":[asdict(entry) for entry in inventory]})
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    start = time.perf_counter()
    warnings = []
    try:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("""SELECT fingerprint FROM import_run
            WHERE source_id=? AND stage='01b' AND status='complete' ORDER BY id DESC LIMIT 1""",(sid,)).fetchone()
        if previous and previous[0]==fingerprint:
            db.rollback()
            return {"status":"unchanged","reviews":len(batch.evidence),"versions":len(batch.records),"inventory":len(inventory)}
        existing = {row[0] for row in db.execute("SELECT id FROM entity")}
        latest = {row[0]:row[1] for row in db.execute("""SELECT external_id,digest FROM entity_version
            WHERE source_id=? AND external_id LIKE '01b:%' AND active""",(sid,))}
        new_ids = {record.id for record in batch.records} - existing
        db.executemany("INSERT INTO entity(id,category,canonical_key,original_language) VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                       ((r.id,r.category,r.id.split(":",1)[1],r.lang) for r in batch.records))
        existing.update(new_ids)
        keys = set()
        run = db.execute("""INSERT INTO import_run(source_id,fingerprint,started,elapsed_ms,status,read_count,new_count,
                          duplicate_count,stage) VALUES(?,?,?,?,?,?,?,?,?)""",
                         (sid,fingerprint,started,0,"complete",len(batch.evidence) or len(batch.records),len(new_ids),
                          sum(e.disposition=="duplicate" for e in batch.evidence),"01b")).lastrowid
        db.executemany("INSERT OR IGNORE INTO source_file VALUES(?,?,?,?,?)",files)
        for record in batch.records:
            if record.external_id in keys:
                raise ValueError(f"{sid}: clave 01B repetida: {record.external_id}")
            keys.add(record.external_id)
            valid_links = []
            for path,target in record.links:
                if target.startswith("entity:") and target[7:] not in existing:
                    warnings.append(("unresolved_reference",f"{record.external_id}:{path}",target))
                else:
                    valid_links.append((path,target))
            record.links = valid_links
            if record.external_id in latest and latest[record.external_id]!=digest(asdict(record)):
                db.execute("UPDATE entity_version SET active=0 WHERE source_id=? AND external_id=? AND active",
                           (sid,record.external_id))
            write_record(db,sid,run,record,index,warnings)
        db.executemany("UPDATE entity_version SET active=0 WHERE source_id=? AND external_id=? AND active",
                       ((sid,key) for key in latest.keys()-keys))
        for entry in batch.evidence:
            db.execute("""INSERT INTO source_review VALUES(?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(source_id,file,external_key) DO UPDATE SET model=excluded.model,
                disposition=excluded.disposition,entity_id=excluded.entity_id,parent_key=excluded.parent_key,
                rationale=excluded.rationale,digest=excluded.digest,detail=excluded.detail""",
                       (sid,entry.file,entry.key,entry.model,entry.disposition,entry.entity,entry.parent,
                        entry.rationale,entry.checksum,compact(entry.detail) if entry.detail is not None else None))
        db.executemany("""INSERT INTO issue(source_id,kind,location,detail) VALUES(?,?,?,?)
                          ON CONFLICT(source_id,kind,location,detail) DO UPDATE SET active=1""",
                       ((sid,*row) for row in warnings))
        if inventory:
            store_inventory(db,sid,inventory)
        db.execute("UPDATE import_run SET elapsed_ms=? WHERE id=?",((time.perf_counter()-start)*1000,run))
        db.commit()
        return {"status":"complete","reviews":len(batch.evidence),"versions":len(batch.records),
                "new":len(new_ids),"inventory":len(inventory)}
    except Exception as error:
        db.rollback()
        with db:
            db.execute("""INSERT INTO import_run(source_id,fingerprint,started,elapsed_ms,status,read_count,new_count,
                          duplicate_count,error,stage) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                       (sid,fingerprint,started,(time.perf_counter()-start)*1000,"failed",0,0,0,str(error),"01b"))
        raise


def store_inventory(db,sid,inventory):
    labels = defaultdict(set)
    spell_titles = defaultdict(set)
    for row in db.execute("""SELECT e.category,v.page,l.name,v.entity_id
        FROM entity_version v JOIN entity e ON e.id=v.entity_id JOIN label l ON l.version_id=v.id
        WHERE v.active AND v.source_id=? AND l.role='name'""",(sid,)):
        labels[row["category"],row["page"],title_key(row["name"])].add(row["entity_id"])
        if row["category"]=="spell":
            spell_titles[title_key(row["name"])].add(row["entity_id"])
    db.execute("DELETE FROM manual_inventory WHERE source_id=?",(sid,))
    for item in inventory:
        key = title_key(item.title)
        found = (spell_titles.get(key,set()) if item.method=="printed-spell-list-token"
                 else labels.get((item.category,item.page,key),set()))
        matches = sorted(found)
        db.execute("""INSERT INTO manual_inventory VALUES(?,?,?,?,?,?,?,?,?)
                      ON CONFLICT(source_id,category,chapter,entry_key) DO NOTHING""",
                   (sid,item.category,item.chapter,f"{slug(item.title)}:p{item.page}",item.title,item.index_page,
                    item.page,item.method,compact(matches)))


def resolve_deterministic(db):
    with db:
        db.execute("""INSERT INTO issue_resolution(issue_id,reason,source_id,file,external_key)
            SELECT i.id,
                   CASE i.kind WHEN 'untranslated' THEN 'Se recuperó al menos un campo en español'
                       WHEN 'missing_match' THEN 'Equivalencia explícita de identificador verificada por nivel'
                       ELSE 'El valor histórico está conservado y separado de la ficha vigente' END,
                   r.source_id,r.file,r.external_key
            FROM issue i JOIN source_review r ON r.source_id=i.source_id AND r.external_key=i.location
            WHERE (i.source_id='magical20' AND i.kind IN ('untranslated','missing_match') AND r.disposition='translation')
               OR (i.source_id='bits-archive' AND i.kind='snapshot_difference' AND r.disposition='historical')
            ON CONFLICT(issue_id) DO NOTHING""")
        db.execute("UPDATE issue SET active=0 WHERE active AND id IN (SELECT issue_id FROM issue_resolution)")


def run(db,section):
    index = Index()
    existing_names(db,index)
    results = {}
    if section in {"all","external"}:
        for make in (lambda:archive(index),lambda:magical(db,index),lambda:open5e_review(db,index),
                     lambda:licensed_markdown(index),lambda:foundry(index),lambda:errata_index(index)):
            batch = make()
            if batch.evidence or batch.records:
                results[batch.source] = save(db,batch,index)
    if section in {"all","manuals"}:
        for sid in MANUALS:
            if not (NORMALIZED/"documents"/f"{sid}.json").exists():
                continue
            batch,inventory = review_manual(db,index,sid)
            if sid in {"phb","mm"}:
                add_profile_names(db,batch)
            results[sid] = save(db,batch,index,inventory)
        titles = catalogue_titles(db)
        results[titles.source] = save(db,titles,index)
    resolve_deterministic(db)
    db.execute("ANALYZE")
    db.commit()
    return results
