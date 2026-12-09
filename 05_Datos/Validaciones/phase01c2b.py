"""Reprocesamiento selectivo de 01C.2B y publicación acumulativa de evidencia."""
from contextlib import closing

from common import DATA, REPORTS, connect, decode, digest, sha, write_json
from noctari import snapshot
from pdf_stage import PILOT_QUALITY, VERSIONS, extraction_lock, run
from pdf_semantic_review import VERSION as VALIDATOR_VERSION, inspect
from phase01c2a import copy_review, layout_key, summary


PARENT = "be658a5ad6f945cb9a27a81180161691b6ff10101f06819f013088230d5abac8"
BEFORE_CLOSURE = "e264850a3d35d63086d499fa572db3dc04c9d64734829be64ce25cb23e2ff5da"
MANUALS = ("phb", "mm", "mpmm", "xge", "tce")
CLOSURE_MANUALS = ("dmg","mpmm","tce")
BOOKS = {*MANUALS, "dmg"}


def recipes(db):
    return {r[0]: {"edition": r[1], "recipe": r[2], "run": r[3], "candidates": r[4]}
            for r in db.execute("""SELECT d.source_id,d.digest,r.fingerprint,r.run_id,r.candidate_count
                                   FROM pdf_recipe r JOIN pdf_document d ON d.id=r.document_id
                                   ORDER BY d.source_id,d.id""")}


def compare_to_backup(db, baseline):
    db.execute("ATTACH DATABASE ? AS qc_prior",(baseline.resolve().as_uri()+"?mode=ro",))
    try:
        differences = {}
        for (table,) in db.execute("""SELECT name FROM qc_prior.sqlite_schema WHERE type='table'
                                      AND name NOT LIKE 'sqlite_%' ORDER BY name""").fetchall():
            identifier = '"' + table.replace('"','""') + '"'
            old = f"SELECT * FROM qc_prior.{identifier}"
            where = ""
            if table=="pdf_revision":
                where = " WHERE id IN (SELECT id FROM qc_prior.pdf_revision)"
            elif table.startswith("pdf_review_"):
                where = " WHERE revision_id IN (SELECT id FROM qc_prior.pdf_revision)"
            current = f"SELECT * FROM main.{identifier}{where}"
            differences[table] = sum(db.execute(f"SELECT count(*) FROM ({a} EXCEPT {b})").fetchone()[0]
                                     for a,b in ((old,current),(current,old)))
        return differences
    finally:
        db.execute("DETACH DATABASE qc_prior")


def execute(db,path,baseline,*,selected=MANUALS,work_only=False,closure=False):
    folder = REPORTS/"Privados"/("01c2b_final_cache" if closure else "01c2b_cache")
    folder.mkdir(parents=True,exist_ok=True)
    if path.resolve()==baseline.resolve():
        raise ValueError("Se necesita una copia independiente y anterior a 01C.2B.")
    expected_parent = BEFORE_CLOSURE if closure else PARENT
    with closing(connect(baseline,readonly=True)) as old:
        parent = old.execute("SELECT id,baseline_sha FROM pdf_revision ORDER BY created DESC,id DESC LIMIT 1").fetchone()
        if (parent is None or parent["id"]!=expected_parent or old.execute("PRAGMA integrity_check").fetchone()[0]!="ok"
                or old.execute("PRAGMA foreign_key_check").fetchone()):
            raise ValueError("El respaldo no corresponde a la revisión íntegra de partida.")
    baseline_sha = sha(baseline)
    prior_cache = REPORTS/"Privados"/("01c2b_cache" if closure else "01c2a_cache")/(parent["baseline_sha"][:12]+".sqlite")
    cache = folder/(baseline_sha[:12]+".sqlite")
    visual_path = REPORTS/"phase01c2b_visual_cells_v2.json"
    observations = decode(visual_path)
    files = ("pdf_extractors.py","pdf_profiles.py","pdf_stage.py","pdf_tables.py","pdf_text_review.py")
    recipe_tag = digest([sha(DATA/"Importadores"/leaf) for leaf in files]+[sha(visual_path)])
    versions = {**VERSIONS,"pilot":PILOT_QUALITY,"validator":VALIDATOR_VERSION,"phase":"01C2B",
                "recipe_inputs":recipe_tag}
    if closure:
        versions["stage"] = "closure"
    with extraction_lock(path):
        if not cache.exists():
            seed = prior_cache if prior_cache.exists() else baseline
            snapshot(seed,cache)
        with closing(connect(cache)) as work:
            before = recipes(work)
            if set(before)!=BOOKS or not prior_cache.exists():
                selected = tuple(sorted(BOOKS))
            performance = run(work,cache,"pilot",selected,cell_ocr=True,report_folder=folder,
                              visual_cells=observations,recipe_tag=recipe_tag)
            after = recipes(work)
            layout = layout_key(work,performance["run"])
            if set(after)!=BOOKS:
                raise ValueError("Falta al menos un manual en la revisión de preparación.")
            version_key = digest([baseline_sha,expected_parent,versions,layout,after])
            candidates = list(inspect(work,layout_key=layout))
        recipe_delta = {sid: {"before":before.get(sid),"after":value} for sid,value in after.items()
                        if before.get(sid)!=value}
        report = {"revision":version_key,"parent_revision":expected_parent,"performance":performance,
                  "after":summary(candidates),"baseline_sha":baseline_sha,"cache":cache.name,"selected":list(selected),
                  "recipes_before":before,"recipes_after":after,"recipe_delta":recipe_delta,"published_locally":False}
        if not work_only:
            differences = compare_to_backup(db,baseline)
            if any(differences.values()):
                raise ValueError("La base activa difiere del respaldo en registros históricos.")
            report["published_locally"] = copy_review(db,cache,version_key,baseline_sha,versions,report,candidates,layout)
            report["preservation"] = compare_to_backup(db,baseline)
            if any(report["preservation"].values()):
                raise RuntimeError("Falló la conservación histórica tras guardar la revisión.")
        prefix = "phase01c2b_final" if closure else "phase01c2b"
        name = f"{prefix}_work.json" if work_only else f"{prefix}_publication.json"
        write_json(REPORTS/name,report)
        write_json(folder/f"iteration-{performance['run']}.json",report)
        report["ok"] = True
        return report
