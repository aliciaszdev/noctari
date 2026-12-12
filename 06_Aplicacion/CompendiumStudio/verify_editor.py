"""Verify the Studio editor and write private delivery reports."""
import argparse
import html
import json
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .editor import Editor
from .model import DATA, DATABASE, REPORTS, REVISION, ROOT, WORK
from .verify import measure, preservation, write
from .workspace import Workspace
from .catalog import Catalog


BACKUPS = DATA/"Backups/01c3b1a"
PRIVATE = DATA/"Informes/Privados/01c3b1a"


def unchanged(details, check_schema=True):
    return (
        details["integrity"] == details["backup_integrity"] == ["ok"]
        and not details["foreign_keys"] and not details["backup_foreign_keys"]
        and not any(number for table in details["tables"].values() for number in table.values())
        and (not check_schema or not any(details["schema"].values()))
    )


def copy_sqlite(source, target):
    with (closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as original,
          closing(sqlite3.connect(target)) as backup):
        original.backup(backup)


def run_tests():
    command = [sys.executable,"-X","utf8","-m","unittest","discover","-s","07_Pruebas"]
    result = subprocess.run(command,cwd=ROOT,encoding="utf-8",capture_output=True,check=False)
    return {"exit_code":result.returncode,"output":result.stdout+result.stderr}


def audit(args):
    stamp = datetime.now(timezone.utc)
    run_id = stamp.strftime("%Y%m%dT%H%M%S.%fZ")
    folder = REPORTS/run_id
    revision = REVISION
    commit = subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    branch = subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()
    docs = json.loads(args.documentary.read_text(encoding="utf-8-sig"))
    prior = json.loads(args.previous.read_text(encoding="utf-8-sig"))
    browser = json.loads(args.browser.read_text(encoding="utf-8-sig"))
    baseline = json.loads((BACKUPS/"baseline.json").read_text(encoding="utf-8-sig"))
    compendium = preservation(DATABASE,BACKUPS/"compendium.sqlite")
    workspace = preservation(args.workspace,BACKUPS/"studio.sqlite")
    tests = run_tests()
    catalog = Catalog(DATABASE)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp)/"studio.sqlite"
        copy_sqlite(args.workspace,copy)
        private = Workspace(copy,catalog)
        editor = Editor(private)
        migrated = preservation(copy,BACKUPS/"studio.sqlite")
        weapon = editor.sheet(revision,"canonical:weapon:halberd")
        source = weapon["provenance"]
        queries = {
            "armas_canonicas":measure(lambda:editor.catalogue(revision,{"category":"weapon","limit":25})),
            "busqueda_bilingue":measure(lambda:editor.catalogue(revision,{"category":"spell","q":"fireball","limit":25})),
            "ficha_alabarda":measure(lambda:editor.sheet(revision,"canonical:weapon:halberd")),
            "lote_normalizaciones":measure(lambda:editor.normalizations(revision,{"limit":25})),
            "visor_pdf_local":measure(lambda:catalog.render(revision,source["source_id"],source["physical"],"normal")),
            "cobertura_traducciones":measure(lambda:editor.translations({})),
            "guardado_privado":measure(lambda:editor.save({"category":"weapon","data":{"name_es":"Prueba de rendimiento"}})),
        }
    previous_fails = {check["id"] for check in prior["checks"] if check["status"]=="FAIL"}
    documentary_fails = {check["id"] for check in docs["checks"] if check["status"]=="FAIL"}
    checks = [
        ("STUDIO-A-001","Compendio y revisiones conservados",unchanged(compendium)
         and compendium["sha256"]==baseline["compendium"]["original_sha256"]),
        ("STUDIO-A-002","Registros previos de Studio conservados",unchanged(workspace,False) and unchanged(migrated,False)),
        ("STUDIO-A-003","Suite de pruebas automatizadas",tests["exit_code"]==0),
        ("STUDIO-A-004","Recorridos documentados en Chrome",browser["status"]=="pass"),
        ("STUDIO-A-005","Coincidencia con la rama remota",branch=="fase/01c3b1a" and args.remote_sha==commit),
        ("STUDIO-A-006","Sin nuevos fallos documentales",docs["revision"]==revision and not documentary_fails-previous_fails),
    ]
    result = {"phase":"01C3B1A","suite":"AUD-01C3B1A","run_id":run_id,"revision":revision,
              "created_utc":stamp.isoformat(),"scope":{"mode":"full"},
              "git":{"commit":commit,"branch":branch,"remote_sha":args.remote_sha},
              "dictamen":"Entrega parcial para revisión",
              "checks":[{"id":key,"description":title,"status":"PASS" if passed else "FAIL"} for key,title,passed in checks],
              "compendium":compendium,"workspace":workspace,"migration_copy":migrated,"tests":tests,
              "browser":browser,"performance":queries,"documentary":{"run_id":docs["run_id"],
                  "previous_run":prior["run_id"],"remaining_failures":sorted(documentary_fails & previous_fails),
                  "new_failures":sorted(documentary_fails-previous_fails)}}
    checks_md = "\n".join(f"| {row['id']} | {row['description']} | {row['status']} |" for row in result["checks"])
    timing_md = "\n".join(f"| {key.replace('_',' ')} | {timing['median_ms']:.3f} | {timing['max_ms']:.3f} |"
                          for key,timing in queries.items())
    scenarios = "\n".join(f"- {scenario}" for scenario in browser["scenarios"])
    review = f"""# AUD-01C3B1A · Compendium Studio

**{result['dictamen']}** · Rama \`{branch}\` · commit \`{commit}\`

Revisión documental \`{revision}\`. GitHub \`{args.remote_sha or 'sin comprobar'}\`.

| Control | Descripción | Resultado |
|---|---|---|
{checks_md}

## Conservación

El compendio conserva {len(compendium['tables'])} tablas comparadas. Huella SHA-256 \`{compendium['sha256']}\`.
La copia de Studio migrada conserva los registros de {len(migrated['tables'])} tablas originales.
Consulta el JSON para la comparación de esquema, filas e infracciones referenciales.

## Auditoría documental

La ejecución completa \`{docs['run_id']}\` se comparó con \`{prior['run_id']}\`.
Fallos heredados \`{', '.join(sorted(documentary_fails & previous_fails))}\`.
Fallos nuevos \`{', '.join(sorted(documentary_fails-previous_fails)) or 'ninguno'}\`.
Los criterios de aptitud y los registros documentales permanecen bajo la autoridad del Auditor.

## Navegador

{scenarios}

## Rendimiento local

| Operación | Mediana, ms | Máximo, ms |
|---|---:|---:|
{timing_md}

Se midieron cinco ejecuciones contra los datos locales. El visor incluye la primera carga y las llamadas con caché.
Consulte la matriz de requisitos para las funciones parciales y pendientes antes de aprobar la fase.
"""
    page_rows = "".join("<tr>"+"".join("<td>"+html.escape(row[key])+"</td>" for key in ("id","description","status"))+
                        "</tr>" for row in result["checks"])
    output = ("<!doctype html><html lang='es'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
              "<title>AUD-01C3B1A</title><style>body{background:#17141e;color:#f4eef9;font:16px system-ui;"
              "max-width:70rem;margin:2rem auto;padding:0 1rem}th,td{text-align:left;padding:.55rem;border-bottom:1px solid #554365}"
              "pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}</style><h1>AUD-01C3B1A · Compendium Studio</h1>"
              "<table><thead><tr><th>Control</th><th>Descripción</th><th>Resultado</th></tr></thead><tbody>"
              +page_rows+"</tbody></table><details><summary>Conservación, rendimiento y navegador</summary><pre>"
              +html.escape(review.split("## Conservación",1)[1])+"</pre></details></html>")
    write(folder/"AUDIT_REVIEW_01C3B1A.md",review)
    write(folder/"audit.md",review)
    write(folder/"audit.json",result)
    write(folder/"audit.html",output)
    write(folder/"RENDIMIENTO_01C3B1A.json",queries)
    print(folder)
    return 0 if all(passed for _,_,passed in checks) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documentary",type=Path,required=True)
    parser.add_argument("--previous",type=Path,required=True)
    parser.add_argument("--browser",type=Path,default=PRIVATE/"navegador/NAVEGADOR_01C3B1A.json")
    parser.add_argument("--workspace",type=Path,default=WORK/"studio.sqlite")
    parser.add_argument("--remote-sha")
    return audit(parser.parse_args(argv))


if __name__=="__main__":
    raise SystemExit(main())
