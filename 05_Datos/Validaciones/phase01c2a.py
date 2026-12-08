"""Publicación local e inmutable de una extracción, comparada con el piloto histórico."""
import json
import time
from collections import Counter
from contextlib import closing

from common import REPORTS, compact, connect, decode, digest, migrate, normalized, sha, write_json
from noctari import snapshot
from pdf_semantic_review import VERSION as VALIDATOR_VERSION, cell_status, inspect
from pdf_stage import PILOT_QUALITY, VERSIONS, extraction_lock, run


def preservation(db,baseline):
    with closing(connect(baseline,readonly=True)) as prior:
        tables = [r[0] for r in prior.execute("""SELECT name FROM sqlite_schema WHERE type='table'
                                               AND name NOT LIKE 'sqlite_%' AND name<>'migration' ORDER BY name""")]
    db.execute("ATTACH DATABASE ? AS old",(baseline.resolve().as_uri()+"?mode=ro",))
    try:
        return {table:sum(db.execute(f'SELECT count(*) FROM (SELECT * FROM {a}."{table}" '
                                     f'EXCEPT SELECT * FROM {b}."{table}")').fetchone()[0]
                          for a,b in (("main","old"),("old","main"))) for table in tables}
    finally:
        db.execute("DETACH DATABASE old")


def layout_key(db,run_id):
    return db.execute("""SELECT p.layout_version FROM pdf_run_page r JOIN pdf_page p ON p.id=r.page_id
                         WHERE r.run_id=? LIMIT 1""",(run_id,)).fetchone()[0]


def summary(inspected):
    totals = Counter()
    severities = Counter()
    codes = Counter()
    blocked = Counter()
    for candidate,findings in inspected:
        totals[candidate["category"]] += 1
        severities.update(item.severity for item in findings)
        codes.update(item.code for item in findings)
        blocked[candidate["status"]] += 1
    return {"total":sum(totals.values()),"categories":dict(totals),"issues":dict(severities),
            "codes":dict(codes),"status":dict(blocked)}


def notable_flags(flags,geometry,physical,page_count):
    if "sparse_text" not in flags:
        return "structural_review" if flags else "native_text"
    if "front_or_back_matter_review" in flags or physical<=3 or physical>=page_count-1:
        return "front_or_back_matter_probable"
    if "image_or_scan_review" in flags or geometry.get("images"):
        return "illustration_or_scan_pending"
    if not geometry.get("graphics"):
        return "blank_probable"
    return "vector_or_sparse_pending"


def grid_aliases(db,candidate,fields,*,review):
    keys = fields.get("column_keys",[])
    if not keys:
        return
    table = "pdf_review_cell" if review else "pdf_table_cell"
    condition = " AND revision_id=?" if review else ""
    args = (candidate["id"],candidate["revision_id"]) if review else (candidate["id"],)
    entries = {}
    for cell in db.execute(f"""SELECT row_no,column_no,value FROM {table}
          WHERE candidate_id=?{condition} ORDER BY row_no,column_no""",args):
        if cell["value"] is not None:
            entries.setdefault(cell["row_no"],{})[cell["column_no"]] = json.loads(cell["value"])
    for cells in entries.values():
        number = cells.get(0)
        if type(number) is int:
            for col,data in cells.items():
                if 0<col<len(keys):
                    fields[f"grid.{number}.{keys[col]}"] = data


def evaluate(db,prior,revision,reference):
    """Evalúa campos documentales explícitos de grupos congelados, no mera presencia."""
    data = decode(reference)
    reports = []
    for needed in data["cases"]:
        params = (needed["source"],needed["page"],needed["category"])
        original = prior.execute("""SELECT * FROM pdf_candidate_page
                                     WHERE source_id=? AND physical=? AND category=?""",params).fetchall()
        revised = db.execute("""SELECT * FROM pdf_review_candidate_page
                          WHERE source_id=? AND physical=? AND category=? AND revision_id=?""",(*params,revision)).fetchall()
        key = normalized(needed["name"]).replace(" ","")
        before = next((r for r in original if normalized(r["name"]).replace(" ","")==key),None)
        after = next((r for r in revised if normalized(r["name"]).replace(" ","")==key),None)
        expected = needed.get("exists",True)
        checks = []
        mismatches = []
        for connection,candidate,is_review in ((prior,before,False),(db,after,True)):
            fields = json.loads(candidate["fields"]) if candidate is not None else {}
            if candidate is not None and needed["category"]=="table":
                grid_aliases(connection,candidate,fields,review=is_review)
            outcomes = []
            for field,operator,target in needed.get("checks",[]):
                actual = fields.get(field)
                text = normalized(actual if isinstance(actual,str) else compact(actual))
                if operator=="has":
                    passed = normalized(target) in text
                elif operator=="excludes":
                    passed = candidate is not None and normalized(target) not in text
                elif operator=="count":
                    passed = isinstance(actual,list) and len(actual)==target
                else:
                    passed = normalized(actual)==normalized(target) if isinstance(actual,str) and isinstance(target,str) else actual==target
                outcomes.append(passed)
                if is_review and not passed:
                    mismatches.append({"field":field,"expected":target,"actual":actual})
            checks.append(outcomes)
        status = after["status"] if after else None
        reports.append({"case":needed,"before_found":before is not None,"after_found":after is not None,
                        "expected_positive":expected,"status":status,"before_checks":checks[0],
                        "after_checks":checks[1],"failures":mismatches})
    summaries = {}
    for group in ("regression","independent"):
        sample = [r for r in reports if r["case"]["group"]==group]
        positives = [r for r in sample if r["expected_positive"]]
        negatives = [r for r in sample if not r["expected_positive"]]
        summaries[group] = {
            "positives":len(positives),"negatives":len(negatives),
            "true_positives_before":sum(r["before_found"] for r in positives),
            "true_positives_after":sum(r["after_found"] for r in positives),
            "false_positives_before":sum(r["before_found"] for r in negatives),
            "false_positives_after":sum(r["after_found"] for r in negatives),
            "field_checks":sum(len(r["after_checks"]) for r in positives),
            "correct_before":sum(sum(r["before_checks"]) for r in positives),
            "correct_after":sum(sum(r["after_checks"]) for r in positives),
            "incorrect_without_review":sum(bool(r["failures"]) and r["status"]=="extracted" for r in positives),
        }
    return {"reference":sha(reference),"summary":summaries,"cases":reports}


def copy_review(db,work_path,revision,baseline_sha,versions,metrics,candidates,layout_version):
    db.execute("ATTACH DATABASE ? AS work",(work_path.resolve().as_uri()+"?mode=ro",))
    try:
        db.execute("BEGIN IMMEDIATE")
        exists = db.execute("SELECT id FROM pdf_revision WHERE id=?",(revision,)).fetchone()
        if exists:
            db.rollback()
            return False
        db.execute("INSERT INTO pdf_revision(id,versions,baseline_sha,metrics) VALUES(?,?,?,?)",
                   (revision,compact(versions),baseline_sha,compact(metrics)))
        page_rows = db.execute("""SELECT p.*,d.source_id,d.digest,d.page_count,
                       coalesce((SELECT previous.flags FROM main.pdf_page previous
                         JOIN main.pdf_document old_doc ON old_doc.id=previous.document_id
                         WHERE old_doc.source_id=d.source_id AND previous.physical=p.physical
                         ORDER BY previous.id DESC LIMIT 1),'[]') AS previous_flags
                       FROM work.pdf_page p JOIN work.pdf_document d ON d.id=p.document_id
                       WHERE p.layout_version=? AND d.id=(SELECT max(s.id) FROM work.pdf_document s WHERE s.source_id=d.source_id)""",
                               (layout_version,)).fetchall()
        db.executemany("INSERT INTO pdf_review_page VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(
            (revision,p["id"],p["source_id"],p["digest"],p["physical"],p["printed"],p["method"],p["layout"],p["flags"],
             p["geometry"],p["previous_flags"],notable_flags(json.loads(p["flags"]),json.loads(p["geometry"]),
                                                             p["physical"],p["page_count"])) for p in page_rows
        ))
        db.execute("""INSERT INTO pdf_review_block
            SELECT ?,b.page_id,b.ordinal,b.native_order,b.region,b.kind,b.bbox,b.raw,b.reconstructed
            FROM work.pdf_block b JOIN pdf_review_page p ON p.page_id=b.page_id AND p.revision_id=?""",(revision,revision))
        db.executemany("INSERT INTO pdf_review_candidate VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(
            (revision,r["id"],r["page_id"],r["ordinal"],r["category"],r["name"],r["kind"],
             {"matched":"proposed","new_candidate":"pending"}.get(r["resolution"],r["resolution"]),
             r["canonical_id"],r["origin_version_id"],r["provenance"],r["fields"],r["flags"],r["status"])
            for r,_ in candidates
        ))
        db.execute("""INSERT INTO pdf_review_field
             SELECT ?,f.candidate_id,f.path,f.sequence,f.page_id,f.ordinal,f.value,f.state,f.method,f.confidence
             FROM work.pdf_field f JOIN pdf_review_candidate c ON c.revision_id=? AND c.id=f.candidate_id""",(revision,revision))
        table_fields = {r["id"]:json.loads(r["fields"]) for r,_ in candidates if r["category"]=="table"}
        def copy_cells():
            for t in db.execute("""SELECT t.* FROM work.pdf_table_cell t
                JOIN pdf_review_candidate c ON c.revision_id=? AND c.id=t.candidate_id""",(revision,)):
                fields = table_fields[t["candidate_id"]]
                keys = fields.get("column_keys",[])
                key = keys[t["column_no"]] if t["column_no"]<len(keys) else None
                status = cell_status(t["raw"],json.loads(t["value"]) if t["value"] is not None else None,
                                     t["row_span"],t["column_span"],key,header=t["row_no"]<fields.get("header_rows",0))
                yield (revision,*tuple(t),status)
        db.executemany("INSERT INTO pdf_review_cell VALUES(?,?,?,?,?,?,?,?,?,?,?)",copy_cells())
        db.executemany("""INSERT OR IGNORE INTO pdf_review_issue
              (revision_id,id,candidate_id,page_id,ordinal,code,severity,explanation,field,value)
              VALUES(?,?,?,?,?,?,?,?,?,?)""",(
            (revision,digest([r["digest"],r["physical"],r["category"],r["name"],f.code,f.field,f.ordinal,f.value]),
             r["id"],f.page_id if f.page_id is not None else r["page_id"],
             f.ordinal if f.ordinal is not None else r["ordinal"],f.code,f.severity,f.explanation,f.field,compact(f.value))
            for r,findings in candidates for f in findings
        ))
        broken_evidence = db.execute("""SELECT 1 FROM pdf_review_field f
            JOIN pdf_review_candidate c ON c.revision_id=f.revision_id AND c.id=f.candidate_id
            JOIN pdf_review_page a ON a.revision_id=c.revision_id AND a.page_id=c.page_id
            JOIN pdf_review_page b ON b.revision_id=f.revision_id AND b.page_id=f.page_id
            WHERE f.revision_id=? AND (a.digest<>b.digest OR a.source_id<>b.source_id) LIMIT 1""",(revision,)).fetchone()
        if broken_evidence or db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("La revisión contiene referencias documentales inconsistentes")
        db.commit()
        return True
    except BaseException:
        db.rollback()
        raise
    finally:
        db.execute("DETACH DATABASE work")


def execute(db,path,baseline,*,scope="pilot",selected=(),cell_ocr=True,page_ocr=False):
    with extraction_lock(path):
        baseline_sha = sha(baseline)
        migrate(db)
        cache = REPORTS/"Privados"/"01c2a_cache"
        cache.mkdir(parents=True,exist_ok=True)
        cached_path = cache/(baseline_sha[:12]+".sqlite")
        if not cached_path.exists():
            snapshot(baseline,cached_path)
        with closing(connect(cached_path)) as work:
            performance = run(work,cached_path,scope,selected,ocr=page_ocr,cell_ocr=cell_ocr,report_folder=cache)
            version = layout_key(work,performance["run"])
            docs = [tuple(r) for r in work.execute("""SELECT d.source_id,d.digest FROM pdf_document d
                WHERE d.id=(SELECT max(new.id) FROM pdf_document new WHERE new.source_id=d.source_id)
                ORDER BY d.source_id""")]
            recipes = [tuple(r) for r in work.execute("""SELECT d.source_id,d.digest,r.fingerprint
                FROM pdf_recipe r JOIN pdf_document d ON d.id=r.document_id
                WHERE d.id=(SELECT max(new.id) FROM pdf_document new WHERE new.source_id=d.source_id)
                ORDER BY d.source_id""")]
            versions = {**VERSIONS,"pilot":PILOT_QUALITY,"validator":VALIDATOR_VERSION}
            revision = digest([baseline_sha,versions,version,docs,recipes])
            started = time.perf_counter()
            current = list(inspect(work,layout_key=version))
            with closing(connect(baseline,readonly=True)) as initial:
                historic_data = list(inspect(initial,historical=True))
            previous = summary(historic_data)
            report = {"revision":revision,"performance":performance,"before":previous,"after":summary(current),
                      "validation_seconds":time.perf_counter()-started}
            report["published_locally"] = copy_review(db,cached_path,revision,baseline_sha,versions,report,current,version)
        preservation_started = time.perf_counter()
        report["original_differences"] = {name:count for name,count in preservation(db,baseline).items() if count}
        report["preservation_seconds"] = time.perf_counter()-preservation_started
        if report["original_differences"]:
            raise RuntimeError("El contenido de las tablas anteriores difiere del respaldo")
        report["integrity"] = db.execute("PRAGMA integrity_check").fetchone()[0]
        report["foreign_key_violations"] = len(db.execute("PRAGMA foreign_key_check").fetchall())
        report["ok"] = report["integrity"]=="ok" and not report["foreign_key_violations"]
        report["database_bytes"] = path.stat().st_size
        reference = REPORTS/"phase01c2a_reference.json"
        if reference.exists():
            with closing(connect(baseline,readonly=True)) as prior:
                evaluation = evaluate(db,prior,revision,reference)
            write_json(REPORTS/"phase01c2a_evaluation.json",evaluation)
            report["evaluation"] = evaluation["summary"]
        marker = "initial" if report["published_locally"] else "cached"
        write_json(REPORTS/f"phase01c2a_{marker}.json",report)
        write_json(REPORTS/"phase01c2a_issues.json",[
            {"id":r["id"],"name":r["name"],"source":r["source_id"],"page":r["physical"],"status":r["status"],
             "findings":[vars(f) for f in findings]} for r,findings in current
        ])
        write_json(REPORTS/"phase01c2a_previous_issues.json",[
            {"id":r["id"],"name":r["name"],"source":r["source_id"],"page":r["physical"],"status":r["status"],
             "findings":[vars(f) for f in findings]} for r,findings in historic_data
        ])
        return report
