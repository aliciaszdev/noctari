"""Compara una base 01C.1 con la copia de restauración de 01B."""
import json
import statistics
import tempfile
import time
import tracemalloc
from contextlib import closing
from pathlib import Path

from common import REPORTS, connect, sha, write_json
from identity import reconcile
from noctari import build, search
from reports import count, rows, validate

ORIGINAL_TABLES = (
    "source","import_run","source_file","category","entity","entity_version","run_version","field_evidence",
    "label","relation","variant","spell","creature","progression","action","issue","document","document_page",
    "mechanic","mechanic_case","mechanic_trigger","source_review","manual_inventory","issue_resolution",
)


def inventory(db, path, *, reconciled):
    view = "canonical_entity" if reconciled else "current_entity"
    categories = rows(db,f"""SELECT category,count(*) AS total,
        sum(name_es IS NOT NULL AND name_en IS NOT NULL) AS bilingual,
        sum(name_es IS NOT NULL AND name_en IS NULL) AS es_only,
        sum(name_es IS NULL AND name_en IS NOT NULL) AS en_only,
        sum(name_es IS NULL AND name_en IS NULL) AS unlabeled FROM {view} GROUP BY category ORDER BY category""")
    metrics = {
        "identities": sum(r["total"] for r in categories),
        "bilingual": sum(r["bilingual"] for r in categories),
        "spanish": sum(r["bilingual"]+r["es_only"] for r in categories),
        "english": sum(r["bilingual"]+r["en_only"] for r in categories),
        "bytes":path.stat().st_size,
    }
    queries = {
        "original_identities":"SELECT count(*) FROM entity",
        "active_versions":"SELECT count(*) FROM entity_version WHERE active",
        "historical_versions":"SELECT count(*) FROM entity_version WHERE NOT active",
        "labels":"SELECT count(*) FROM label",
        "relations":"SELECT count(*) FROM relation",
        "active_relations":"SELECT count(*) FROM relation r JOIN entity_version v ON v.id=r.version_id WHERE v.active",
        "variants":"SELECT count(*) FROM variant",
        "evidence":"SELECT count(*) FROM field_evidence",
        "cases":"SELECT count(*) FROM mechanic_case",
        "entities_with_cases":"SELECT count(DISTINCT entity_id) FROM mechanic_case",
        "mechanics":"SELECT count(*) FROM mechanic",
        "open_issues":"SELECT count(*) FROM issue WHERE active",
        "inactive_issues":"SELECT count(*) FROM issue WHERE NOT active",
        "documented_resolutions":"SELECT count(*) FROM issue_resolution",
        "validated_versions":"SELECT count(*) FROM entity_version WHERE active AND review='validated'",
        "automated_versions":"SELECT count(*) FROM entity_version WHERE active AND automation IN ('implemented','tested')",
        "implemented_mechanics":"SELECT count(*) FROM mechanic WHERE implementation IN ('implemented','tested')",
    }
    if reconciled:
        queries.update({
            "redirects":"SELECT count(*) FROM identity_redirect",
            "contexts":"SELECT count(*) FROM identity_context",
            "excluded_headings":"SELECT count(DISTINCT historical_id) FROM canonical_record WHERE active AND kind='heading'",
            "excluded_fragments":"SELECT count(*) FROM canonical_record WHERE active AND kind='fragment'",
            "configurations":"SELECT count(*) FROM (SELECT DISTINCT family_id,parameter_key FROM identity_configuration)",
            "components":"SELECT count(*) FROM canonical_record WHERE active AND kind IN ('component','reference','localizer')",
            "ambiguous":"SELECT count(*) FROM identity_decision WHERE confidence='ambiguous'",
            "linked_issues":"SELECT count(*) FROM canonical_issue WHERE active AND identified_version_id IS NOT NULL",
            "added_names":"SELECT count(*) FROM identity_name",
            "relations_pending_context":"SELECT count(*) FROM canonical_relation WHERE target_needs_context",
        })
    else:
        queries["linked_issues"] = "SELECT count(*) FROM issue WHERE active AND version_id IS NOT NULL"
    metrics.update({key:count(db,sql) for key,sql in queries.items()})
    return {"metrics":metrics,"categories":categories,"schema":rows(db,"SELECT * FROM migration ORDER BY version"),
            "issues":rows(db,"SELECT kind,active,count(*) AS total FROM issue GROUP BY kind,active ORDER BY kind,active")}


def references(db):
    """Comprueba los campos con IDs internos documentados. Las URLs de origen se conservan como texto."""
    typed = """
        SELECT 'payload.parent_entity' AS field,v.id AS row_id,json_extract(v.payload,'$.parent_entity') AS target
        FROM entity_version v WHERE json_type(v.payload,'$.parent_entity')='text'
        UNION ALL
        SELECT 'case.entity',c.id,json_extract(c.definition,'$.entity')
        FROM mechanic_case c WHERE json_type(c.definition,'$.entity')='text'
        UNION ALL
        SELECT 'inventory.matches',m.source_id||':'||m.entry_key,j.value
        FROM manual_inventory m,json_each(m.matches) j WHERE j.type='text'
    """
    return rows(db,f"""WITH refs AS ({typed})
        SELECT * FROM refs WHERE NOT EXISTS(SELECT 1 FROM entity e WHERE e.id=refs.target)
        ORDER BY field,row_id,target""")


def verify_preservation(db, baseline):
    db.execute("ATTACH DATABASE ? AS baseline",(baseline.resolve().as_uri()+"?mode=ro",))
    try:
        return {table: sum(count(db,f"SELECT count(*) FROM (SELECT * FROM {a}.{table} "
                                    f"EXCEPT SELECT * FROM {b}.{table})")
                           for a,b in (("main","baseline"),("baseline","main")))
                for table in ORIGINAL_TABLES}
    finally:
        db.execute("DETACH DATABASE baseline")


def timing(fn, repetitions=30):
    values = []
    for _ in range(repetitions):
        begin = time.perf_counter_ns()
        fn()
        values.append((time.perf_counter_ns()-begin)/1_000_000)
    return {"median_ms":round(statistics.median(values),4),"p95_ms":round(sorted(values)[int(.95*(len(values)-1))],4),
            "repetitions":repetitions}


def performance(db, path, *, reconciled):
    roles = {
        "identity":("spell:fireball", "SELECT id,entity_id,external_id FROM entity_version WHERE entity_id=? AND active",
                    """SELECT r.version_id,r.canonical_id,r.external_id FROM canonical_record r
                       WHERE r.active AND r.historical_id=?"""),
        "relations":("class:wizard", "SELECT version_id,target_id FROM relation WHERE target_id=? ORDER BY kind,version_id LIMIT 100",
                     "SELECT version_id,target_id FROM canonical_relation WHERE historical_target_id=? ORDER BY kind,version_id LIMIT 100"),
        "variants":("magic_item:vicious-weapon","SELECT version_id,base_entity_id FROM variant WHERE base_entity_id=?",
                    "SELECT version_id,base_item_id FROM identity_configuration WHERE family_id=?"),
    }
    output = {"bytes":path.stat().st_size,"cache":"Conexión reutilizada o nueva; caché del SO sin controlar","queries":{}}
    for name,(value,raw,canonical) in roles.items():
        sql = canonical if reconciled else raw
        db.execute(sql,(value,)).fetchall()
        def fresh():
            with closing(connect(path,readonly=True)) as session:
                session.execute(sql,(value,)).fetchall()
        output["queries"][name] = {
            "result_rows":len(db.execute(sql,(value,)).fetchall()),
            "warm":timing(lambda:db.execute(sql,(value,)).fetchall()),
            "fresh":timing(fresh),
            "plan":[r[3] for r in db.execute("EXPLAIN QUERY PLAN "+sql,(value,))],
            "queries_for_result":1,
        }
    for name,query,lang in (("search_es","Paso brumoso","es"),("search_en","Thunderwave","en")):
        output["queries"][name] = timing(lambda:search(path,query,lang,30,0))
    if reconciled:
        tracemalloc.start()
        try:
            output["preview_with_tracemalloc"] = timing(lambda:reconcile(db,"preview"),3)
            output["preview_peak_python_bytes"] = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        output["preview"] = timing(lambda:reconcile(db,"preview"),5)
    return output


def measure_imports(reference):
    results = {}
    with tempfile.TemporaryDirectory(dir=REPORTS) as directory:
        for enabled in (False,True):
            path = Path(directory)/("canonical.sqlite" if enabled else "historical.sqlite")
            options = {"report":False,"export_stage":False,"reconcile_identities":enabled}
            begin = time.perf_counter()
            build(path,include_enrichment=True,**options)
            build_seconds = time.perf_counter()-begin
            begin = time.perf_counter()
            repeated = build(path,only=["bits"],**options)
            results["canonical" if enabled else "historical"] = {
                "build_seconds":build_seconds,"reimport_bits_seconds":time.perf_counter()-begin,
                "reimport_identity":repeated["identity"],
            }
        with closing(connect(path,readonly=True)) as rebuilt:
            rebuilt.execute("ATTACH DATABASE ? AS reference",(reference.resolve().as_uri()+"?mode=ro",))
            expected = """SELECT source_id,external_id,digest,canonical_id,kind
                          FROM {schema}.canonical_record WHERE active"""
            results["active_record_differences"] = sum(count(
                rebuilt,"SELECT count(*) FROM ("+expected.format(schema=a)+" EXCEPT "+expected.format(schema=b)+")")
                for a,b in (("main","reference"),("reference","main")))
    results["ok"] = (not results["active_record_differences"]
                     and not results["canonical"]["reimport_identity"]["changed"])
    write_json(REPORTS/"phase01c1_import_performance.json",results)
    return results


def generate_phase(db,path,baseline):
    with closing(connect(baseline,readonly=True)) as previous:
        initial = inventory(previous,baseline,reconciled=False)
        before_references = references(previous)
        before_performance = performance(previous,baseline,reconciled=False)
    final = inventory(db,path,reconciled=True)
    after_references = references(db)
    original_changes = verify_preservation(db,baseline)
    details = rows(db,"SELECT key,kind,confidence,explanation,evidence FROM identity_decision ORDER BY key")
    for decision in details:
        decision["evidence"] = json.loads(decision["evidence"])
    added = set(tuple(row.values()) for row in after_references) - set(tuple(row.values()) for row in before_references)
    checks = validate(db)
    files = {
        "initial":{**initial,"backup_sha256":sha(baseline)},
        "final":final,
        "equivalences":[r for r in details if r["kind"] in ("merge","candidate")],
        "redirects":rows(db,"SELECT * FROM identity_redirect ORDER BY historical_id"),
        "contexts":rows(db,"""SELECT c.*,r.version_id,r.source_id,r.external_id,r.page
                              FROM identity_context c JOIN canonical_record r ON r.canonical_id=c.id
                              ORDER BY c.id,r.source_id,r.external_id"""),
        "headings":[r for r in details if r["kind"] in ("heading","fragment")],
        "variants":rows(db,"SELECT * FROM identity_configuration ORDER BY family_id,parameter_key,version_id"),
        "components":rows(db,"""SELECT * FROM canonical_record WHERE active AND kind
                                 IN ('component','reference','localizer','alias','partial') ORDER BY version_id"""),
        "translations":{
            "names":rows(db,"SELECT * FROM identity_name ORDER BY id"),
            "unpaired_spells":rows(db,"SELECT * FROM canonical_entity WHERE category='spell' AND (name_en IS NULL OR name_es IS NULL) ORDER BY id"),
            "decisions":[r for r in details if r["kind"] in ("label","translation")],
        },
        "extraction":[r for r in details if r["kind"] in ("extraction","fragment")],
        "ambiguous":[r for r in details if r["confidence"] in ("pending","ambiguous","probable")],
        "issues":rows(db,"""SELECT i.*,r.reason AS resolution FROM canonical_issue i
                            LEFT JOIN issue_resolution r ON r.issue_id=i.id ORDER BY i.id"""),
        "integrity":{**checks,"changed_original_rows":original_changes,"json_before":before_references,
                     "json_after":after_references,"new_json_dangling":sorted(added,key=str)},
        "migrations":final["schema"],
        "performance":{"initial":before_performance,"final":performance(db,path,reconciled=True)},
        "runs":rows(db,"SELECT id,operation,policy,started,fingerprint FROM identity_run ORDER BY id"),
        "comparison":{key:{"before":initial["metrics"].get(key),"after":value,
                           "difference":value-initial["metrics"][key] if key in initial["metrics"] else None}
                      for key,value in final["metrics"].items()},
    }
    for name,data in files.items():
        write_json(REPORTS/f"phase01c1_{name}.json",data)
    return {"ok":checks["ok"] and not any(original_changes.values()) and not added,
            "initial":initial["metrics"],"final":final["metrics"],
            "original_changes":{k:v for k,v in original_changes.items() if v},
            "new_json_dangling":len(added),"reports":len(files)}
