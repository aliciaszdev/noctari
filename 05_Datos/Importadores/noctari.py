"""Comandos de compilación y mantenimiento del compendio offline."""
import argparse
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator

from acquire import acquire, open5e
from common import DATA, DATABASE, REPORTS, compact, connect, decode, migrate, normalized, register, write_json

sys.path.insert(0,str(DATA / "Validaciones"))
from reports import generate, validate
from identity import reconcile


def mechanics(db):
    folder = DATA / "Mecanicas"
    catalog = decode(folder / "mechanics_catalog.json")
    cases = decode(folder / "mechanics_cases.json")
    schema = decode(folder / "mechanics_schema.json")
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(cases)
    if {r["id"] for r in catalog["mechanics"]} != {rule["properties"]["mechanic"]["const"]
            for rule in schema["$defs"]["step"]["oneOf"][0]["oneOf"]}:
        raise ValueError("El esquema y el catálogo de mecánicas difieren")
    with db:
        db.executemany("""INSERT INTO mechanic VALUES(?,?,?,?) ON CONFLICT(id,version) DO UPDATE SET
                          definition=excluded.definition,implementation=excluded.implementation""",(
            (r["id"],r["version"],compact(r),r["implementation"]) for r in catalog["mechanics"]))
        for case in cases["cases"]:
            entity = case.get("entity")
            if entity and not db.execute("SELECT 1 FROM current_entity WHERE id=?",(entity,)).fetchone():
                entity = None
            db.execute("""INSERT INTO mechanic_case VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                          entity_id=excluded.entity_id,source_id=excluded.source_id,evidence=excluded.evidence,
                          definition=excluded.definition""",
                       (case["id"],entity,case["source"],case["evidence"],compact(case)))
            db.execute("DELETE FROM mechanic_trigger WHERE case_id=?",(case["id"],))
            db.executemany("INSERT INTO mechanic_trigger VALUES(?,?,?,?,?)",
                           ((case["id"],i,t["event"],t["priority"],t["timing"]) for i,t in enumerate(case["triggers"])))


def prepare(db):
    migrate(db)
    with db:
        register(db)


def build(path, *, only=None, report=True, export_stage=True, include_enrichment=False, reconcile_identities=True):
    from import_data import import_all

    with closing(connect(path)) as db:
        prepare(db)
        result = import_all(db,only=only,export_stage=export_stage)
        if include_enrichment:
            from enrich import run
            result.update({f"01b:{source}":details for source,details in run(db,"all").items()})
        mechanics(db)
        identity = reconcile(db) if reconcile_identities else None
        db.execute("ANALYZE")
        db.commit()
        checks = validate(db)
        if not checks["ok"]:
            raise RuntimeError(compact(checks))
        return {"sources":result,"identity":identity,"totals":generate(db,path) if report else None}


def snapshot(source,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open("xb"):
        pass
    try:
        with closing(connect(source,readonly=True)) as src, closing(connect(target)) as dst:
            src.backup(dst)
            if not validate(dst)["ok"]:
                raise ValueError("La copia no supera la validación técnica")
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def search(path, text, lang, limit, offset):
    terms = [t for t in text.split() if any(ch.isalnum() for ch in t)]
    if not terms:
        return []
    query = " AND ".join('"' + t.replace('"','""') + '"' for t in terms)
    if limit not in range(1,201) or offset < 0:
        raise ValueError("Límite 1–200 y desplazamiento >= 0")
    with closing(connect(path,readonly=True)) as db:
        db.create_function("normalized",1,normalized,deterministic=True)
        name_query = normalized(text)
        canonical = db.execute("SELECT 1 FROM sqlite_schema WHERE name='identity_record'").fetchone()
        if canonical:
            return [dict(row) for row in db.execute("""
                WITH hits AS (
                    SELECT l.version_id,l.name,l.lang,v.source_id,l.id,0 AS added
                    FROM label_fts JOIN label l ON l.id=label_fts.rowid
                    JOIN entity_version v ON v.id=l.version_id
                    WHERE label_fts MATCH ? AND v.active AND (?='any' OR l.lang=?)
                    UNION ALL
                    SELECT n.version_id,n.name,n.lang,n.source_id,n.id,1
                    FROM identity_name_fts JOIN identity_name n ON n.id=identity_name_fts.rowid
                    WHERE identity_name_fts MATCH ? AND (?='any' OR n.lang=?)
                ), candidates AS (
                    SELECT coalesce(ir.context_id,d.canonical_id,v.entity_id) AS entity_id,
                           h.name,h.lang,h.source_id,h.id,h.added,
                           CASE WHEN normalized(h.name)=? THEN 0
                                WHEN instr(normalized(h.name),?)=1 THEN 1
                                WHEN instr(normalized(h.name),?)>0 THEN 2 ELSE 3 END AS relevance,
                           CASE s.authority WHEN 'publisher' THEN 0 WHEN 'publisher_local' THEN 1 ELSE 2 END AS authority
                    FROM hits h JOIN entity_version v ON v.id=h.version_id
                    JOIN source s ON s.id=h.source_id
                    LEFT JOIN identity_record ir ON ir.version_id=v.id
                    LEFT JOIN identity_redirect d ON d.historical_id=v.entity_id
                    WHERE v.active AND (ir.kind IS NULL OR ir.kind NOT IN ('heading','fragment'))
                ), matches AS (
                    SELECT *,row_number() OVER (PARTITION BY entity_id
                        ORDER BY relevance,authority,added DESC,id) AS preference FROM candidates
                )
                SELECT entity_id,name,lang,source_id FROM matches
                WHERE preference=1 ORDER BY relevance,name COLLATE NOCASE,entity_id LIMIT ? OFFSET ?
            """,(query,lang,lang,query,lang,lang,name_query,name_query,name_query,limit,offset))]
        return [dict(row) for row in db.execute("""
            WITH candidates AS (
                SELECT l.entity_id,l.name,l.lang,v.source_id,
                    CASE WHEN normalized(l.name)=? THEN 0
                         WHEN instr(normalized(l.name),?)=1 THEN 1
                         WHEN instr(normalized(l.name),?)>0 THEN 2 ELSE 3 END AS relevance,
                    CASE s.authority WHEN 'publisher' THEN 0 WHEN 'publisher_local' THEN 1 ELSE 2 END AS authority,
                    l.id
                FROM label_fts JOIN label l ON l.id=label_fts.rowid
                    JOIN entity_version v ON v.id=l.version_id JOIN source s ON s.id=v.source_id
                WHERE label_fts MATCH ? AND v.active AND (?='any' OR l.lang=?)
            ), matches AS (
                SELECT *,row_number() OVER (PARTITION BY entity_id ORDER BY relevance,authority,id) AS preference
                FROM candidates
            ) SELECT entity_id,name,lang,source_id FROM matches
            WHERE preference=1 ORDER BY relevance,name COLLATE NOCASE,entity_id LIMIT ? OFFSET ?
        """,(name_query,name_query,name_query,query,lang,lang,limit,offset))]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DATABASE)
    commands = parser.add_subparsers(dest="command",required=True)
    for command in ("register","migrate","validate","report","rebuild","normalize","update"):
        commands.add_parser(command)
    download = commands.add_parser("download")
    download.add_argument("sources",nargs="*")
    download.add_argument("--refresh",action="store_true")
    download.add_argument("--open5e",action="store_true")
    inventory = commands.add_parser("extract",aliases=["inventory"])
    inventory.add_argument("--ocr",action="store_true")
    inventory.add_argument("--windows-ocr",action="store_true")
    inventory.add_argument("--render",action="store_true")
    inventory.add_argument("--refresh",action="store_true")
    imp = commands.add_parser("import")
    imp.add_argument("sources",nargs="*")
    imp.add_argument("--dry-run",action="store_true")
    enrichment = commands.add_parser("enrich")
    enrichment.add_argument("--section",choices=("all","external","manuals"),default="all")
    comparison = commands.add_parser("phase-report")
    comparison.add_argument("--baseline",type=Path,default=DATA/"Backups/antes-fase-01b.sqlite")
    audit = commands.add_parser("identity-report")
    audit.add_argument("--baseline",type=Path,default=DATA/"Backups/antes-fase-01c1.sqlite")
    audit.add_argument("--measure-imports",action="store_true")
    pdf = commands.add_parser("pdf-stage")
    pdf.add_argument("scope",choices=("inventory","pilot","mass"))
    pdf.add_argument("manuals",nargs="*")
    pdf.add_argument("--batch",action="append",default=[],help="Acotar la preparación masiva a uno o varios lotes.")
    pdf.add_argument("--ocr",action="store_true",help="Probar OCR local solo en las páginas señaladas")
    pdf_review = commands.add_parser("pdf-review")
    pdf_review.add_argument("manual")
    pdf_review.add_argument("page",type=int)
    pdf_review.add_argument("--output",type=Path,required=True)
    pdf_review.add_argument("--overlay",type=Path)
    pdf_review.add_argument("--ocr-language",choices=("es-ES","en-US"))
    pdf_report = commands.add_parser("pdf-report")
    pdf_report.add_argument("--baseline",type=Path,default=DATA/"Backups/antes-fase-01c2.sqlite")
    pdf_report.add_argument("--reference",type=Path)
    pdf_audit = commands.add_parser("pdf-audit")
    pdf_audit.add_argument("--baseline",type=Path,default=DATA/"Backups/antes-fase-01c2a.sqlite")
    pdf_audit.add_argument("--no-cell-ocr",action="store_true")
    pdf_correct = commands.add_parser("pdf-correct")
    pdf_correct.add_argument("--baseline",type=Path)
    pdf_correct.add_argument("--manual",action="append")
    pdf_correct.add_argument("--work-only",action="store_true")
    pdf_correct.add_argument("--closure",action="store_true")
    identity = commands.add_parser("identity")
    identity.add_argument("operation",choices=("preview","apply","revert"))
    identity.add_argument("--output",type=Path)
    for name in ("backup","restore"):
        commands.add_parser(name).add_argument("file",type=Path)
    find = commands.add_parser("search")
    find.add_argument("text")
    find.add_argument("--lang",choices=("es","en","any"),default="es")
    find.add_argument("--limit",type=int,default=30)
    find.add_argument("--offset",type=int,default=0)
    args = parser.parse_args(argv)
    cmd, path = args.command,args.db
    if cmd == "download":
        failures = acquire(args.sources,args.refresh)
        if args.open5e:
            from normalize import OPEN5E
            failures += open5e(k for k in OPEN5E if k not in {"skills","services","races","itemsets"})
        write_json(REPORTS / "acquisition_issues.json",failures)
        result = {"errors":failures,"ok":not failures}
    elif cmd in ("inventory","extract"):
        from documents import extract
        errors = extract(ocr=args.ocr or args.windows_ocr,use_windows_ocr=args.windows_ocr,
                         render=args.render,refresh=args.refresh)
        result = {"errors":errors,"ok":not errors}
    elif cmd in ("normalize","import","update","rebuild"):
        only = getattr(args,"sources",None) or None
        simulate = cmd=="normalize" or getattr(args,"dry_run",False)
        if simulate or cmd=="rebuild":
            path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as temp:
                work = Path(temp)/"build.sqlite"
                if simulate and path.exists():
                    snapshot(path,work)
                result = build(work,only=only,report=False,export_stage=cmd!="import",
                               include_enrichment=cmd=="rebuild")
                if not simulate:
                    if path.exists():
                        stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
                        saved = DATA / "Backups" / f"before-rebuild-{stamp}.sqlite"
                        snapshot(path,saved)
                        result["backup"] = str(saved)
                    work.replace(path)
                    with closing(connect(path,readonly=True)) as db:
                        result["totals"] = generate(db,path)
        else:
            result = build(path,only=only,include_enrichment=cmd=="update")
    elif cmd=="enrich":
        from enrich import run
        with closing(connect(path)) as db:
            prepare(db)
            sources = run(db,args.section)
            mechanics(db)
            result = {"sources":sources, "identity":reconcile(db), "validation":validate(db)}
    elif cmd=="identity":
        if args.operation=="preview" and not args.output:
            parser.error("identity preview requiere --output para guardar las evidencias localmente")
        with closing(connect(path,readonly=args.operation=="preview")) as db:
            if args.operation!="preview":
                prepare(db)
            result = reconcile(db,args.operation)
        if args.output:
            write_json(args.output,result)
            result.pop("plan",None)
            result["file"] = str(args.output)
    elif cmd=="phase-report":
        from phase01b import phase_report
        with closing(connect(path,readonly=True)) as db:
            result = phase_report(db,path,args.baseline)
    elif cmd=="identity-report":
        from phase01c1 import generate_phase, measure_imports
        with closing(connect(path,readonly=True)) as db:
            result = generate_phase(db,path,args.baseline)
        if args.measure_imports:
            result["import_comparison"] = measure_imports(path)
            result["ok"] = result["ok"] and result["import_comparison"]["ok"]
    elif cmd=="pdf-stage":
        from pdf_stage import run
        baseline = DATA/"Backups/antes-fase-01c2a.sqlite"
        with closing(connect(path)) as db:
            if args.scope=="mass":
                from phase01c3a import execute
                result = execute(db,path,selected=args.manuals,only_batches=args.batch)
                result = {key:value for key,value in result.items() if key not in ("lots","confirmed")}
                if "execution" in result:
                    result["execution"].pop("previous_recipes",None)
            elif args.batch:
                parser.error("--batch requiere pdf-stage mass")
            elif path.resolve()==DATABASE.resolve() and baseline.exists():
                from phase01c2a import execute
                result = execute(db,path,baseline,scope=args.scope,selected=args.manuals,page_ocr=args.ocr)
            else:
                prepare(db)
                result = run(db,path,args.scope,args.manuals,ocr=args.ocr)
    elif cmd=="pdf-audit":
        from phase01c2a import execute
        with closing(connect(path)) as db:
            result = execute(db,path,args.baseline,cell_ocr=not args.no_cell_ocr)
    elif cmd=="pdf-correct":
        from phase01c2b import CLOSURE_MANUALS,MANUALS,execute
        baseline = args.baseline or DATA/"Backups"/("antes-cierre-01c2b.sqlite" if args.closure else "antes-fase-01c2b.sqlite")
        with closing(connect(path,readonly=args.work_only)) as db:
            result = execute(db,path,baseline,selected=tuple(args.manual or (CLOSURE_MANUALS if args.closure else MANUALS)),
                             work_only=args.work_only,closure=args.closure)
    elif cmd=="pdf-review":
        from pdf_stage import ocr_review, render_review, review
        with closing(connect(path,readonly=True)) as db:
            details = review(db,args.manual,args.page)
            if args.ocr_language:
                details["ocr_comparison"] = ocr_review(db,args.manual,args.page,args.ocr_language)
            write_json(args.output,details)
            if args.overlay:
                render_review(db,args.manual,args.page,args.overlay)
        result = {"ok":True,"file":str(args.output)}
    elif cmd=="pdf-report":
        from phase01c2 import report
        with closing(connect(path,readonly=True)) as db:
            result = report(db,path,args.baseline,args.reference)
    elif cmd in ("migrate","register"):
        with closing(connect(path)) as db:
            prepare(db)
        result = {"ok":True,"file":str(path)}
    elif cmd in ("validate","report"):
        with closing(connect(path,readonly=True)) as db:
            result = validate(db) if cmd=="validate" else generate(db,path)
    elif cmd=="search":
        result = search(path,args.text,args.lang,args.limit,args.offset)
    else:
        source,target = (path,args.file) if cmd=="backup" else (args.file,path)
        snapshot(source,target)
        result = {"ok":True,"file":str(target)}
    print(compact(result))
    return int(isinstance(result,dict) and result.get("ok") is False)


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (ValueError,OSError,RuntimeError,sqlite3.Error) as error:
        print(f"Noctari: {error}",file=sys.stderr)
        raise SystemExit(1) from error
