"""Revisión documental incremental de los seis ejemplares de 2014."""
import json
import re
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

import pymupdf

from common import DATA, REPORTS, compact, connect, decode, digest, normalized, sha, write_json
from noctari import snapshot
from pdf_semantic_review import VERSION as VALIDATOR_VERSION, inspect
from pdf_stage import VERSIONS, extraction_lock, manuals, record_inventory, stage_range, working_set
from phase01c2a import copy_review, summary
from phase01c2b import compare_to_backup


PARENT = "c0eca2f149e5ea31f1b68af701b987a4fa894dd2dd7c4f52545b235a3d4fd6ca"
BOOKS = {"phb":324,"mm":354,"dmg":325,"xge":193,"tce":195,"mpmm":291}
FOLDER = REPORTS / "Privados/01c3a"
BACKUP = DATA / "Backups/antes-fase-01c3a.sqlite"
SUPPLEMENTS = {
    "mm": {13:"Bestiario"},
    "xge": {8:"Opciones de personaje",78:"Herramientas del Dungeon Master",148:"Conjuros",176:"Nombres"},
    "tce": {9:"Opciones de personaje",85:"Patrones de grupo",107:"Miscelánea mágica",154:"Herramientas del DM"},
    "mpmm": {6:"Razas fantásticas",39:"Bestiario"},
}
LAYOUT = f"{VERSIONS['layout']}:{pymupdf.VersionBind}:native"
BATCH_SIZE = 24
HALO = 2
BASE_CACHE = REPORTS / "Privados/01c2b_final_cache/12ec8b60a259.sqlite"


def plan(source, pages, metadata):
    outline = {page:title for _,title,page in metadata["outline"] if 1<=page<=pages
               and re.match(r"(?:capitulo|apendice) ",normalized(title))}
    sections = {1:"Preliminares",**SUPPLEMENTS.get(source,{}),**outline}
    starts = sorted(sections)
    batches = []
    for first, next_start in zip(starts,[*starts[1:],pages+1]):
        for start in range(first,next_start,BATCH_SIZE):
            end = min(start+BATCH_SIZE,next_start)-1
            batches.append({"id":f"{source}:{start:03}-{end:03}","manual":source,
                            "chapter":sections[first],"pages":[start,end],
                            "context":[max(1,start-HALO),min(pages,end+HALO)]})
    return batches


def inventory(db, books):
    result = {}
    for source, (doc_id, checksum, _) in books.items():
        rows = [dict(row) for row in db.execute("""SELECT i.physical,p.printed,i.method,i.category,i.title,i.origin
             FROM pdf_inventory i JOIN pdf_page p ON p.document_id=i.document_id AND p.physical=i.physical
             AND p.layout_version=? WHERE i.document_id=? ORDER BY i.physical,i.category,i.title,i.method""",
                                               (LAYOUT,doc_id))]
        metadata = json.loads(db.execute("SELECT metadata FROM pdf_document WHERE id=?",(doc_id,)).fetchone()[0])
        result[source] = {"sha256":checksum,"chapters":plan(source,BOOKS[source],metadata),"entries":rows}
    return result


def documented_cells(prior, observations):
    """Reutiliza valores recuperados del piloto en las mismas coordenadas y edición."""
    for row in prior.execute("""SELECT p.source_id,p.physical,p.digest,t.bbox,t.value
        FROM pdf_review_cell t JOIN pdf_review_page p USING(revision_id,page_id)
        WHERE t.revision_id=? AND t.status='reconstructed' AND json_type(t.value)='integer'
        ORDER BY p.source_id,p.physical,t.row_no,t.column_no""",(PARENT,)):
        sid,page,checksum,bounds,value = tuple(row)
        x0,y0,x1,y1 = json.loads(bounds)
        book = observations.setdefault(sid,{"digest":checksum,"pages":{}})
        if book["digest"]!=checksum:
            raise ValueError(f"{sid}: no coinciden las huellas de las celdas históricas.")
        page_cells = book["pages"].setdefault(str(page),[])
        if not any(x0<=cell["x"]<x1 and y0<=cell["y"]<y1 for cell in page_cells):
            page_cells.append({"x":(x0+x1)/2,"y":(y0+y1)/2,"text":value,
                               "origin":"cotejo_reconstruido_01c2b"})


def confirmed(db, selected):
    return {entry["batch"]:entry for (metrics,) in db.execute("""
        SELECT r.metrics FROM pdf_recipe p JOIN pdf_run r ON r.id=p.run_id
        WHERE r.status='complete' AND json_extract(r.versions,'$.phase')='01C3A' ORDER BY r.id""")
            if (entry := json.loads(metrics))["batch"] in selected}


def run_batch(db, batch, book, document, metadata, doc_id, checksum, versions, observations):
    before = db.execute("""SELECT physical,id FROM pdf_page WHERE document_id=? AND layout_version=?
                         AND physical BETWEEN ? AND ? ORDER BY physical""",
                        (doc_id,LAYOUT,*batch["context"])).fetchall()
    if len(before)!=batch["context"][1]-batch["context"][0]+1:
        raise ValueError(f"{batch['id']}: geometría de referencia incompleta.")
    with db:
        run = db.execute("INSERT INTO pdf_run(scope,status,versions) VALUES('pilot','running',?)",
                         (compact(versions),)).lastrowid

    def validate(connection, run_id, recipe, elapsed, timings):
        begin = time.perf_counter()
        inspected = list(inspect(connection,layout_key=LAYOUT,batch=(doc_id,*batch["pages"])))
        categories = Counter(row["category"] for row,_ in inspected)
        severity = Counter(issue.severity for _,issues in inspected for issue in issues)
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError(f"{batch['id']}: referencias inconsistentes en el lote.")
        outcome = {**batch,"batch":batch["id"],"run":run_id,"recipe":recipe,"sha256":checksum,
                   "versions":versions,"status":"confirmed","geometry_hits":len(before),
                   "candidates":len(inspected),"categories":dict(categories),"issues":dict(severity),
                   "evidence":connection.execute("""SELECT count(*) FROM pdf_field f JOIN pdf_candidate c
                     ON c.id=f.candidate_id WHERE c.run_id=?""",(run_id,)).fetchone()[0],
                   "extractor_ms":timings,"seconds":elapsed/1000,"process_peak_bytes":working_set(),
                   "validation_seconds":time.perf_counter()-begin}
        connection.execute("""UPDATE pdf_run SET status='complete',metrics=?,
                            finished=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?""",(compact(outcome),run_id))

    try:
        stage_range(db,run,doc_id,book,document,metadata,[tuple(row) for row in before],LAYOUT,batch=batch,
                    cell_ocr=False,visual_cells=observations,recipe_tag=versions["recipe"],
                    validate_batch=validate)
    except BaseException:
        with db:
            db.execute("UPDATE pdf_run SET status='failed' WHERE id=?",(run,))
        raise


def execute(db, path, *, baseline=BACKUP, selected=(), only_batches=()):
    started = time.perf_counter()
    if path.resolve()==baseline.resolve():
        raise ValueError("Se necesita un respaldo independiente.")
    baseline_sha = sha(baseline)
    with closing(connect(baseline,readonly=True)) as prior:
        last = prior.execute("SELECT id FROM pdf_revision ORDER BY created DESC,id DESC LIMIT 1").fetchone()
        if not last or last[0]!=PARENT or prior.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise ValueError("El respaldo no corresponde a la revisión inicial de 01C.3A.")
    folder = FOLDER / baseline_sha[:12]
    cache = folder / "extraccion.sqlite"
    visual_path = REPORTS / "phase01c2b_visual_cells_v2.json"
    observations = decode(visual_path)
    with closing(connect(baseline,readonly=True)) as prior:
        documented_cells(prior,observations)
    inputs = [DATA/"Importadores"/f"pdf_{module}.py" for module in
              ("layout","extractors","profiles","stage","tables","text_review")]
    inputs += [DATA/"Validaciones"/"pdf_semantic_review.py",__file__,visual_path]
    versions = {**VERSIONS,"phase":"01C3A","normalizer":VERSIONS["extractors"],"validator":VALIDATOR_VERSION,
                "recipe":digest([sha(Path(file)) for file in inputs])}
    if set(selected)-BOOKS.keys():
        raise ValueError("Manual desconocido.")
    with extraction_lock(path):
        if not cache.is_file():
            snapshot(BASE_CACHE if BASE_CACHE.is_file() else baseline,cache)
        with closing(connect(cache)) as work:
            books = {}
            for book,file,previous in manuals(work,()):
                sid = book["id"]
                checksum = sha(file)
                expected = db.execute("""SELECT DISTINCT digest FROM pdf_review_page
                                     WHERE revision_id=? AND source_id=?""",(PARENT,sid)).fetchall()
                row = work.execute("""SELECT id,page_count,metadata FROM pdf_document
                                     WHERE source_id=? AND digest=?""",(sid,checksum)).fetchone()
                if not row or row[1]!=BOOKS[sid] or [item[0] for item in expected]!=[checksum]:
                    raise ValueError(f"{sid}: el PDF o su geometría no son los del piloto auditado.")
                metadata = json.loads(row[2])
                with work:
                    record_inventory(work,row[0],metadata)
                books[sid] = (row[0],checksum,(book,file,metadata))
            initial = inventory(work,books)
            write_json(folder/"INVENTARIO_01C3A.json",initial)
            all_batches = {batch["id"]:batch for sid in BOOKS for batch in initial[sid]["chapters"]}
            if set(only_batches)-all_batches.keys():
                raise ValueError("Lote desconocido.")
            if set(books)!=BOOKS.keys():
                raise ValueError("Falta un ejemplar de referencia.")
            with work:
                work.execute("""UPDATE pdf_run SET status='interrupted' WHERE status='running'
                              AND json_extract(versions,'$.phase')='01C3A'""")
            done = confirmed(work,all_batches)
            prior_recipes = {key:entry["recipe"] for key,entry in done.items()}
            processed = []
            def checkpoint():
                pending = sorted(all_batches.keys()-done.keys())
                last = max(done.values(),key=lambda entry:entry["run"],default=None)
                progress = {"parent":PARENT,"baseline_sha":baseline_sha,"confirmed":done,"pending":pending,
                            "last_confirmed":last["batch"] if last else None,"processed":processed,
                            "tests":[],"next_operation":pending[0] if pending else "validate_and_publish"}
                write_json(folder/"PROGRESO_01C3A.json",progress)
                return progress

            checkpoint()
            for sid in BOOKS:
                chosen = [batch for key,batch in all_batches.items() if batch["manual"]==sid
                          and (not selected or sid in selected) and (not only_batches or key in only_batches)
                          and (key not in done or (done[key]["versions"]!=versions and (selected or only_batches)))]
                if not chosen:
                    continue
                doc_id,checksum,(book,file,metadata) = books[sid]
                visual = observations.get(sid,{})
                if visual and visual["digest"]!=checksum:
                    raise ValueError(f"{sid}: cambió la fuente de las observaciones locales.")
                with pymupdf.open(file) as document:
                    for batch in chosen:
                        run_batch(work,batch,book,document,metadata,doc_id,checksum,versions,
                                  {int(page):rows for page,rows in visual.get("pages",{}).items()})
                        done.update(confirmed(work,{batch["id"]}))
                        processed.append(batch["id"])
                        checkpoint()
            if set(done)!=set(all_batches):
                return {"ok":True,"published":False,**checkpoint()}
            revision = digest([PARENT,baseline_sha,[(key,entry["recipe"]) for key,entry in sorted(done.items())]])
            publication = folder/"PUBLICACION_01C3A.json"
            previous = decode(publication) if publication.is_file() else {}
            if db.execute("SELECT 1 FROM pdf_revision WHERE id=?",(revision,)).fetchone() and previous:
                result = previous | {"retry":{"seconds":time.perf_counter()-started,"processed":processed,
                                               "avoided_batches":len(done)-len(processed)}}
                write_json(publication,result)
                write_json(folder/"PROGRESO_01C3A.json",checkpoint() | {"revision":revision,"next_operation":"audit"})
                return result
            candidates = list(inspect(work,layout_key=LAYOUT))
            report = {"revision":revision,"parent":PARENT,"baseline_sha":baseline_sha,"lots":done,
                      "summary":summary(candidates),"elapsed_seconds":time.perf_counter()-started,
                      "execution":{"processed":processed,"previous_recipes":prior_recipes,
                                   "changed_recipes":[key for key,entry in done.items()
                                                      if entry["recipe"]!=prior_recipes.get(key)]},
                      "memory_bytes":working_set(),"inventory_sha256":sha(folder/"INVENTARIO_01C3A.json")}
        if any(compare_to_backup(db,baseline).values()):
            raise RuntimeError("La base activa difiere de su respaldo en registros históricos.")
        drow = [(json.loads(row["fields"]),row["status"],issues) for row,issues in candidates
                if row["source_id"]=="mpmm" and row["physical"]==104 and normalized(row["name"])=="inquisidor drow"]
        if (len(drow)!=1 or drow[0][0].get("abilities.strength")!={"score":11,"modifier":1}
                or drow[0][0].get("challenge_rating")!=14 or drow[0][1]!="blocked"
                or not any(issue.code=="ability_modifier_inconsistent" for issue in drow[0][2])):
            raise ValueError("El lote del Inquisidor no conserva su valor documental y bloqueo.")
        copy_review(db,cache,revision,baseline_sha,versions,report,candidates,LAYOUT)
        if any(compare_to_backup(db,baseline).values()):
            raise RuntimeError("Falló la conservación de registros históricos.")
        report.update(ok=True,published=True,database_bytes=path.stat().st_size,baseline_bytes=baseline.stat().st_size)
        write_json(publication,report)
        write_json(folder/"PROGRESO_01C3A.json",checkpoint() | {"revision":revision,"next_operation":"audit"})
        return report
