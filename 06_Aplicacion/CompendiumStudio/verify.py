"""Verifica Studio, genera la matriz de clases y emite AUD-01C3B1."""
import argparse
import html
import json
import sqlite3
import statistics
import sys
import tempfile
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from .catalog import Catalog
from .coverage import class_coverage
from .model import BASELINE, DATABASE, REPORTS, REVISION, WORK
from .server import Studio

from checks import performance, repository
from checks.integrity import migrations, row_differences, schema, schema_change
from core.model import AUDITOR, digest, readonly, read_json


ORIGINAL_SHA = "afe875ebc64089065fdbbba02b9c600c27d05a07f133adaf673f725986e7a777"
BACKUP_SHA = "053f4ef24dc40021f74fdc5afc88eaef0f79f2182cb36322badcc1afea6baee5"


def preservation(path, baseline):
    with closing(readonly(path)) as db:
        db.execute("ATTACH DATABASE ? AS baseline",(baseline.resolve().as_uri()+"?mode=ro",))
        old,new = schema(db,"baseline"),schema(db,"main")
        structural = schema_change(old,new)
        logical = {}
        for (kind,name),table in old.items():
            if kind!="table" or (kind,name) not in new:
                continue
            columns = [c["name"] for c in table["columns"] if c["hidden"]!=1]
            logical[name] = row_differences(db,name,columns,unique=any(c["pk"] for c in table["columns"]))
        return {
            "integrity":[row[0] for row in db.execute("PRAGMA integrity_check")],
            "foreign_keys":[tuple(row) for row in db.execute("PRAGMA foreign_key_check")],
            "backup_integrity":[row[0] for row in db.execute("PRAGMA baseline.integrity_check")],
            "backup_foreign_keys":[tuple(row) for row in db.execute("PRAGMA baseline.foreign_key_check")],
            "schema":structural,"tables":logical,"sha256":digest(path),"backup_sha256":digest(baseline),
            "bytes":path.stat().st_size,"backup_bytes":baseline.stat().st_size,
        }


def measure(operation, repeats=5):
    samples = []
    for _ in range(repeats):
        begin = time.perf_counter()
        operation()
        samples.append(round(1000*(time.perf_counter()-begin),3))
    return {"runs_ms":samples,"median_ms":statistics.median(samples),"max_ms":max(samples)}


def synthetic(size):
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/"growing.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE pdf_revision(id TEXT PRIMARY KEY);
                CREATE TABLE source(id TEXT PRIMARY KEY,title TEXT);
                CREATE TABLE pdf_review_page(revision_id TEXT,page_id INTEGER,source_id TEXT,physical INTEGER,printed TEXT,
                    PRIMARY KEY(revision_id,page_id));
                CREATE TABLE pdf_review_candidate(revision_id TEXT,id TEXT,page_id INTEGER,category TEXT,
                    name TEXT,status TEXT,resolution TEXT,kind TEXT,canonical_id TEXT,fields TEXT,
                    PRIMARY KEY(revision_id,id));
                CREATE INDEX candidates_category ON pdf_review_candidate(revision_id,category,status);
                CREATE TABLE canonical_label(canonical_id TEXT,lang TEXT,name TEXT);
                INSERT INTO pdf_revision VALUES('growth');
                INSERT INTO source VALUES('phb','Manual de prueba');
                INSERT INTO pdf_review_page VALUES('growth',1,'phb',1,'1');
            """)
            db.executemany("INSERT INTO pdf_review_candidate VALUES('growth',?,1,?,?, 'extracted','pending','entity',NULL,'{}')",
                           ((str(i),"spell" if i%4==0 else "equipment",f"Muestra {i:05}") for i in range(size)))
            db.commit()
        catalog=Catalog(path)
        filters={"category":"spell","q":"muestra 02","lang":"es","page":2}
        result=measure(lambda:catalog.list("growth",filters))
        return {"source":"synthetic","candidates":size,"returned":len(catalog.list("growth",filters)["rows"]),**result}


def bench(catalog):
    issue = catalog.list(REVISION,{"severity":"critical","limit":1},"issues")["rows"][0]
    return {"real_candidates":catalog.dashboard(REVISION)["candidates"],
            "documentary_page":measure(lambda:catalog.list(REVISION,{"page":3})),
            "bilingual_search":measure(lambda:catalog.list(REVISION,{"q":"misty","lang":"en"})),
            "critical_queue":measure(lambda:catalog.list(REVISION,{"severity":"critical"},"issues")),
            "evidence":measure(lambda:catalog.evidence(REVISION,issue["id"],issue["field"])),
            "canonical_page":measure(lambda:catalog.list(REVISION,{"category":"spell","limit":25},"canonical")),
            "pdf_cold":measure(lambda:catalog.render(REVISION,issue["source_id"],issue["physical"],"normal"),1),
            "pdf_cached":measure(lambda:catalog.render(REVISION,issue["source_id"],issue["physical"],"normal")),
            "synthetic":[synthetic(2852),synthetic(28520)]}


def write(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not isinstance(data,str):
        data=json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    temporary=path.with_suffix(path.suffix+".tmp")
    temporary.write_text(data,encoding="utf-8")
    temporary.replace(path)


def class_markdown(coverage):
    lines=["# Cobertura de clases y acceso a conjuros · 01C.3B.1","",
           f"Revisión {coverage['revision']}.",coverage["notes"],"",
           "| Clase | Extracción | Ancla | Subclases de staging | Rasgos de staging | Progresión en staging | Niveles históricos | Conjuros históricos | Recursos | Opciones | Prerrequisitos | Reglas opcionales | Contraste |",
           "|---|---|---|---:|---:|---|---:|---:|---|---|---|---|---|"]
    for row in coverage["classes"]:
        loc = ", ".join(f"{r['source_id'].upper()} {r['physical']}" for r in row["anchors"]) or "Sin ancla"
        progression = ", ".join(f"{r['source_id'].upper()} {r['physical']}" for r in row["progressions"]) or "Por localizar"
        lines.append(f"| {row['name_es']} | {row['extraction']} | {loc} | {len(row['subclasses'])} | "
                     f"{len(row['features'])} | {progression} | {row['historical_levels']} | "
                     f"{row['historical_links'].get('spell',0)} | A cotejar | A cotejar | A cotejar | A cotejar | Pendiente |")
    lines.extend(["","## Incidencias de clasificación","",
                  "Monje y Artífice figuran como encabezados en el Manual del Jugador y Tasha, respectivamente. "
                  "Las escuelas siguientes tienen anclas clasificadas como rasgos.",
                  *[f"- {r['name']} · {r['source_id'].upper()} {r['physical']}" for r in coverage["wizard_schools"]],
                  "","La lista histórica cuenta vínculos activos únicos por conjuro. La lista por subclase queda pendiente "
                  "de cotejo con los índices impresos."])
    return "\n".join(lines)+"\n"


def main(argv=None):
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--offline",action="store_true")
    args.add_argument("--db",type=Path,default=DATABASE)
    args.add_argument("--baseline",type=Path,default=BASELINE)
    options=args.parse_args(argv)
    stamp=datetime.now(timezone.utc)
    run_id=stamp.strftime("%Y%m%dT%H%M%S.%fZ")
    folder=REPORTS/run_id
    git=repository.repository()
    ctx=SimpleNamespace(git=git,args=SimpleNamespace(offline=options.offline,run_tests=True),
                        policy=read_json(AUDITOR/"baselines/v1.json"))
    catalog=Catalog(options.db)
    integrity=preservation(options.db,options.baseline)
    consistent=(integrity["integrity"]==["ok"] and not integrity["foreign_keys"]
                and integrity["backup_integrity"]==["ok"] and not integrity["backup_foreign_keys"]
                and not any(integrity["schema"].values()) and not any(
                    n for row in integrity["tables"].values() for n in row.values())
                and integrity["sha256"]==ORIGINAL_SHA and integrity["backup_sha256"]==BACKUP_SHA)
    controls=[]
    def control(identifier,title,status,actual,explanation=""):
        controls.append({"id":identifier,"description":title,"status":status,"severity":"high",
                         "actual":actual,"explanation":explanation})
    control("STUDIO-001","Integridad y conservación exacta del compendio y sus revisiones",
            "PASS" if consistent else "FAIL",integrity)
    with closing(readonly(options.db)) as db:
        migration=migrations(db,ctx.policy,6)
    control("STUDIO-002","Migraciones 001–006",migration.status,migration.actual,migration.explanation)
    tests=performance.check_tests(ctx)
    control("TEST-001","Pruebas automatizadas",tests.status,tests.actual,tests.explanation)
    remote=repository.remote(ctx)
    control("GIT-002","Coincidencia con la rama oficial",remote.status,remote.actual,remote.explanation)
    protected=repository.scan_changes(ctx)
    control("GIT-004","Contenido protegido y alcance Git",protected.status,protected.actual,protected.explanation)
    coverage=class_coverage(catalog,REVISION)
    control("STUDIO-003","Matriz de clases y conjuros","EXECUTED",{
        "classes":len(coverage["classes"]),"structured":sum(row["extraction"]=="class" for row in coverage["classes"]),
        "wizard_schools":len(coverage["wizard_schools"])})
    with tempfile.TemporaryDirectory() as workspace:
        studio=Studio(options.db,Path(workspace)/"audit.sqlite")
        eligible=studio.publication(REVISION)
        control("STUDIO-004","Preparación documental sin publicación activa",
                "PASS" if len(eligible["eligible"])==3 and not eligible["authorized"] else "FAIL",
                {"profiles":[{"name":r["name"],"candidate_id":r["id"]} for r in eligible["eligible"]],
                 "authority":eligible["run_id"],"authorized":eligible["authorized"]})
    timings=bench(catalog)
    control("STUDIO-005","Rendimiento real y sintético","EXECUTED",timings)
    issue=catalog.dashboard(REVISION)["severity"]
    control("STUDIO-006","Bloqueos documentales heredados","MANUAL_REVIEW",issue,
            "Las decisiones de Studio no cambian la extracción ni la gravedad que registra la revisión.")
    counts=dict(Counter(row["status"] for row in controls))
    result={"schema":1,"phase":"01C3B1","suite":"AUD-01C3B1","suite_version":"1.0.0",
            "created_utc":stamp.isoformat(),"run_id":run_id,"revision":REVISION,
            "database":str(options.db),"scope":{"mode":"full","manual":None,"category":None,"severity":[]},
            "dictamen":"Revisión de Studio" if not counts.get("FAIL") else "Bloqueada","git":git,
            "summary":counts,"checks":controls,"performance":timings}
    checks="\n".join(f"| {x['id']} | {x['description']} | {x['status']} |" for x in controls)
    tests_count = tests.actual.get("total",0)
    doc=f"""# Noctari Auditor · AUD-01C3B1

**Dictamen · {result['dictamen']}**

Revisión documental {REVISION}. Rama {git['branch']} · commit {git['commit']}.

| Control | Descripción | Estado |
|---|---|---|
{checks}

## Evidencia

- Pruebas ejecutadas {tests_count}. Tablas comparadas {len(integrity['tables'])}. Base auditada {integrity['bytes']} bytes.
- SHA-256 de la base {integrity['sha256']}. SHA-256 del respaldo {integrity['backup_sha256']}.
- La preparación documental enlaza el informe {eligible['run_id']}. Perfiles aptos en ese informe {len(eligible['eligible'])}.
- Incidencias heredadas {issue.get('critical',0)} críticas, {issue.get('high',0)} altas y {issue.get('medium',0)} medias.
- Studio guarda borradores, cotejos y relaciones en su propio SQLite. La aprobación de una publicación corresponde al propietario.

La matriz de clases y las mediciones de búsqueda real, PDF local y crecimiento sintético acompañan a esta ejecución.
"""
    page_rows="".join("<tr>"+"".join("<td>"+html.escape(str(row[k]))+"</td>" for k in ("id","description","status"))+"</tr>"
                      for row in controls)
    html_result=("<!doctype html><html lang='es'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
                 "<title>Noctari Auditor · 01C.3B.1</title><style>body{background:#17141e;color:#f4eef9;font:16px system-ui;"
                 "max-width:65rem;margin:3rem auto;padding:0 1.5rem}th,td{text-align:left;padding:.6rem 1rem;"
                 "border-bottom:1px solid #51425f}code{overflow-wrap:anywhere;color:#d8b8fb}</style>"
                 "<h1>AUD-01C3B1 · Compendium Studio</h1><p>"+html.escape(result["dictamen"])+
                 "</p><p>Revisión <code>"+REVISION+"</code></p><table><thead><tr>"
                 "<th>Control</th><th>Descripción</th><th>Estado</th></tr></thead><tbody>"+page_rows+
                 "</tbody></table><p>Pruebas ejecutadas: "+str(tests_count)+" · Tablas comparadas: "+
                 str(len(integrity["tables"]))+"</p></html>")
    write(folder/"AUDIT_REVIEW_01C3B1.md",doc)
    write(folder/"audit.md",doc)
    write(folder/"audit.html",html_result)
    write(folder/"MATRIZ_CLASES_CONJUROS_01C3B1.json",coverage)
    write(folder/"MATRIZ_CLASES_CONJUROS_01C3B1.md",class_markdown(coverage))
    write(folder/"RENDIMIENTO_01C3B1.json",timings)
    write(folder/"audit.json",result)
    write(WORK/"REANUDACION.json",{"revision":REVISION,"commit":git["commit"],"report":str(folder),
          "outcomes":counts,"next":"Revisión externa y aprobación del propietario"})
    print(folder)
    return int(bool(counts.get("FAIL")))


if __name__=="__main__":
    raise SystemExit(main())
