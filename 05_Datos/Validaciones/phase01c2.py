"""Compara el área PDF de 01C.2 con referencias locales independientes."""
import json
import statistics
import sys
import time
from collections import Counter
from contextlib import closing

import pymupdf

from common import REPORTS, ROOT, connect, decode, normalized, sha, write_json
from documents import bestiary, columns, lines, magic_headers, spell_headers
from manual_review import spell_blocks, statistics as legacy_statistics
from phase01c1 import inventory, verify_preservation
from reports import rows, validate

IDENTITY_TABLES = ("identity_run","identity_decision","identity_redirect","identity_context","identity_record",
                   "identity_name","identity_configuration","identity_issue")


def preservation(db,baseline):
    checks = verify_preservation(db,baseline)
    db.execute("ATTACH DATABASE ? AS qc_baseline",(baseline.resolve().as_uri()+"?mode=ro",))
    try:
        for table in IDENTITY_TABLES:
            checks[table] = sum(db.execute(f"SELECT count(*) FROM (SELECT * FROM {a}.{table} "
                                           f"EXCEPT SELECT * FROM {b}.{table})").fetchone()[0]
                                for a,b in (("main","qc_baseline"),("qc_baseline","main")))
    finally:
        db.execute("DETACH DATABASE qc_baseline")
    return checks


def old_page(page,sid):
    current = []
    begin = time.perf_counter()
    existing_layout = list(lines(page))
    for col in columns(page,existing_layout):
        rich = {}
        for item,idx in legacy_statistics(col,sid):
            rich[normalized(item["name"])] = item
        by_title = {normalized(item["name"]):item for item in spell_blocks(col)}
        for item in spell_headers(col):
            current.append(("spell",item["name"],{**item,**by_title.get(normalized(item["name"]),{})}))
        for item in bestiary(col):
            current.append(("creature",item["name"],{**item,**rich.get(normalized(item["name"]),{})}))
        for item in magic_headers(col):
            current.append(("magic_item",item["name"],item))
    return current,(time.perf_counter()-begin)*1000


def old_pilot(db,baseline,selectors):
    results = {}
    with closing(connect(baseline,readonly=True)) as prior:
        for sid,pages in selectors.items():
            path = prior.execute("SELECT path FROM document WHERE source_id=?",(sid,)).fetchone()[0]
            with pymupdf.open(ROOT/path) as document:
                for physical in sorted(pages):
                    if physical>len(document):
                        continue
                    items,ms = old_page(document[physical-1],sid)
                    original = rows(prior,"""SELECT e.category,l.name,v.payload
                        FROM entity_version v JOIN entity e ON e.id=v.entity_id
                        JOIN label l ON l.version_id=v.id AND l.role='name' AND l.lang='es'
                        WHERE v.active AND v.source_id=? AND v.page=? ORDER BY v.id,l.id""",(sid,physical))
                    items.extend((r["category"],r["name"],json.loads(r["payload"])) for r in original)
                    results[(sid,physical)] = (items,ms)
    return results


def contains(actual,expected):
    if isinstance(actual,(dict,list)):
        text = json.dumps(actual,ensure_ascii=False)
    else:
        text = str(actual)
    return normalized(expected) in normalized(text)


def evaluate_field(fields,check):
    key = check["path"]
    actual = fields.get(key)
    if actual is None:
        return "missing"
    if "equals" in check:
        expected = check["equals"]
        if isinstance(expected,str):
            return "correct" if isinstance(actual,str) and normalized(actual)==normalized(expected) else "incorrect"
        return "correct" if actual==expected else "incorrect"
    if "contains" in check:
        return "correct" if contains(actual,check["contains"]) else "incorrect"
    return "correct"


def evaluate(db,baseline,reference):
    cases = reference["cases"]
    selectors = {}
    for case in cases:
        selectors.setdefault(case["manual"],set()).add(case["page"])
    old = old_pilot(db,baseline,selectors)
    sample_new = []
    for sid,physical in old:
        page = db.execute("""SELECT p.geometry FROM pdf_page p JOIN pdf_document d ON d.id=p.document_id
                            WHERE d.source_id=? AND p.physical=? ORDER BY p.id DESC LIMIT 1""",(sid,physical)).fetchone()
        if page:
            sample_new.append(json.loads(page[0])["measured_ms"])
    tested = []
    for case in cases:
        source,physical,category,title = (case[k] for k in ("manual","page","category","name"))
        raw = rows(db,"SELECT * FROM pdf_candidate_page WHERE source_id=? AND physical=? AND category=?",
                   (source,physical,category))
        titles = {normalized(title),*(normalized(a) for a in case.get("aliases",[]))}
        new = [r for r in raw if normalized(r["name"]) in titles]
        old_same = [item for item in old.get((source,physical),([],0))[0]
                    if item[0]==category and normalized(item[1]) in titles]
        primary = next((r for r in new if normalized(r["name"])==normalized(title)),None)
        current = primary or (new[0] if new else None)
        after = json.loads(current["fields"]) if current else {}
        checks = []
        for check in case.get("checks",[]):
            prior_fields = [{**item[2],"name":item[1]} for item in old_same]
            outcomes = {evaluate_field(f,check) for f in prior_fields}
            before = "correct" if "correct" in outcomes else "incorrect" if "incorrect" in outcomes else "missing"
            checks.append({"check":check,"before":before,"after":evaluate_field(after,check)})
        if pages := case.get("continuation_pages"):
            observed = [r[0] for r in db.execute("""SELECT DISTINCT physical FROM pdf_evidence
                                            WHERE candidate_id=? AND path='paragraphs' ORDER BY physical""",
                                                (current["id"],))] if current else []
            checks.append({"check":{"path":"continuation_pages","equals":pages},"before":"missing",
                           "after":"missing" if not observed else "correct" if observed==pages else "incorrect"})
        tested.append({
            "case":case,"before_found":bool(old_same),"after_found":bool(new),"exact_name":primary is not None,
            "same_name_count":len(new),"false_positive":not case.get("exists",True) and bool(new),"checks":checks,
            "flags":json.loads(current["flags"]) if current else [],"record":current["id"] if current else None,
            "canonical":current["canonical_id"] if current else None,
        })
    summary = {}
    for group in ("tuning","evaluation","all"):
        subset = [r for r in tested if group=="all" or r["case"]["group"]==group]
        positives = [r for r in subset if r["case"].get("exists",True)]
        negatives = [r for r in subset if not r["case"].get("exists",True)]
        summary[group] = {
            "positive_cases":len(positives),"negative_cases":len(negatives),
            "detected_old":sum(r["before_found"] for r in positives),
            "detected_new":sum(r["after_found"] for r in positives),
            "missing_new":sum(not r["after_found"] for r in positives),
            "exact_names_new":sum(r["exact_name"] for r in positives),
            "negative_matches_old":sum(r["before_found"] for r in negatives),
            "negative_matches_new":sum(r["false_positive"] for r in negatives),
            "duplicates_within_case":sum(r["same_name_count"]>1 for r in positives),
            "fields_before":dict(Counter(c["before"] for r in positives for c in r["checks"])),
            "fields_after":dict(Counter(c["after"] for r in positives for c in r["checks"])),
        }
    reading_order = []
    for control in reference.get("reading_order",[]):
        source,physical = control["manual"],control["page"]
        phases = []
        for token in control["order"]:
            matches = [r for r in db.execute("""SELECT b.native_order,b.ordinal,b.reconstructed FROM pdf_block b
                                               JOIN pdf_page p ON p.id=b.page_id JOIN pdf_document d ON d.id=p.document_id
                                               WHERE d.source_id=? AND p.physical=? ORDER BY p.id DESC,b.ordinal""",
                                            (source,physical)) if normalized(r["reconstructed"]).startswith(normalized(token))]
            phases.append(tuple(matches[0][:2]) if matches else None)
        reading_order.append({"control":control,"found":all(mark is not None for mark in phases),
                              "phase_orders":phases,"original_correct":strict_order(phases,0),
                              "reconstructed_correct":strict_order(phases,1)})
    return {"summary":summary,"details":tested,"reading_order":reading_order,
            "old_ms_on_reference_pages":{"sample":len(old),"median_ms":statistics.median(v[1] for v in old.values()) if old else None},
            "new_ms_on_reference_pages":{"sample":len(sample_new),"capture_plus_layout_median_ms":
                                         statistics.median(v["capture"]+v["reconstruction"] for v in sample_new) if sample_new else None}}


def strict_order(phases,column):
    return all(left is not None and right is not None and left[column]<right[column]
               for left,right in zip(phases,phases[1:]))


def report(db,path,baseline,reference_path):
    with closing(connect(baseline,readonly=True)) as previous:
        initial = inventory(previous,baseline,reconciled=True)
    final = inventory(db,path,reconciled=True)
    invariants = preservation(db,baseline)
    docs = rows(db,"""SELECT d.*,count(DISTINCT p.physical) AS processed FROM pdf_document d
                       LEFT JOIN pdf_page p ON p.document_id=d.id GROUP BY d.id ORDER BY d.source_id""")
    for doc in docs:
        doc["metadata"] = json.loads(doc["metadata"])
    logical = {
        "unresolved_canonical_targets":rows(db,"""SELECT id,canonical_id FROM pdf_candidate
            WHERE canonical_id IS NOT NULL AND canonical_id NOT IN (SELECT id FROM canonical_entity)"""),
        "inconsistent_evidence_page":rows(db,"""SELECT f.candidate_id,f.path,f.page_id FROM pdf_field f
            JOIN pdf_candidate c ON c.id=f.candidate_id JOIN pdf_page a ON a.id=c.page_id
            JOIN pdf_page b ON b.id=f.page_id WHERE a.document_id<>b.document_id"""),
        "missing_values":rows(db,"SELECT candidate_id,path FROM pdf_field WHERE json_type(value)='null'"),
        "different_original_rows":{k:v for k,v in invariants.items() if v},
    }
    result = {
        "initial":initial["metrics"],"final":final["metrics"],"baseline_sha256":sha(baseline),
        "versions":{"python":sys.version.split()[0],"sqlite":db.execute("SELECT sqlite_version()").fetchone()[0],
                    "pymupdf":pymupdf.VersionBind},
        "documents":len(docs),"physical_pages":sum(r["page_count"] for r in docs),
        "processed_pages":sum(r["processed"] for r in docs),
        "candidates":db.execute("SELECT count(*) FROM pdf_candidate").fetchone()[0],
        "evidence_locators":db.execute("SELECT count(*) FROM pdf_field").fetchone()[0],
        "table_cells":db.execute("SELECT count(*) FROM pdf_table_cell").fetchone()[0],
        "checks":logical,
        "integrity":validate(db)["checks"],
    }
    files = {
        "documents":docs,
        "pages":rows(db,"""SELECT d.source_id,d.digest,p.physical,p.printed,p.printed_method,p.layout,p.method,p.flags,p.geometry
                   FROM pdf_page p JOIN pdf_document d ON d.id=p.document_id ORDER BY d.source_id,p.physical"""),
        "inventory":rows(db,"""SELECT d.source_id,i.* FROM pdf_inventory i JOIN pdf_document d ON d.id=i.document_id
                    ORDER BY d.source_id,i.method,i.physical,i.title"""),
        "categories":rows(db,"""SELECT source_id,category,kind,resolution,count(*) AS total FROM pdf_candidate_page
                     GROUP BY source_id,category,kind,resolution ORDER BY source_id,category,kind,resolution"""),
        "candidates":rows(db,"""SELECT id,source_id,physical,printed,bbox,raw_heading,category,name,kind,resolution,
                  canonical_id,origin_version_id,flags,provenance FROM pdf_candidate_page ORDER BY source_id,physical,ordinal"""),
        "fields":rows(db,"""SELECT c.category,f.path,f.state,count(DISTINCT f.candidate_id) AS fields,count(*) AS locators
                    FROM pdf_field f JOIN pdf_candidate c ON c.id=f.candidate_id GROUP BY c.category,f.path,f.state"""),
        "tables":rows(db,"""SELECT c.id,c.name,c.source_id,c.physical,count(*) AS occupied_or_empty_cells,
                    sum(t.raw IS NULL) AS empty_cells,max(t.row_no)+1 AS rows,max(t.column_no)+1 AS cols
                    FROM pdf_candidate_page c JOIN pdf_table_cell t ON t.candidate_id=c.id GROUP BY c.id"""),
        "issues":rows(db,"""SELECT c.id,c.source_id,c.physical,c.category,c.name,j.value AS flag FROM pdf_candidate_page c
                    JOIN json_each(c.flags) j ORDER BY c.source_id,c.physical,c.id"""),
        "performance":rows(db,"SELECT * FROM pdf_run ORDER BY id"),
        "migration":final["schema"],
        "integrity":{**result,"all_preservation_checks":invariants},
    }
    if reference_path:
        evaluated = evaluate(db,baseline,decode(reference_path))
        files["pilot"] = evaluated
        result["pilot"] = evaluated["summary"]
        result["old_timing"] = evaluated["old_ms_on_reference_pages"]
        result["new_timing"] = evaluated["new_ms_on_reference_pages"]
    for suffix,data in files.items():
        write_json(REPORTS/f"phase01c2_{suffix}.json",data)
    result["ok"] = not any(logical.values()) and result["integrity"]["integrity_check"]==["ok"] and not any(
        values for name,values in result["integrity"].items() if name!="integrity_check")
    return result
