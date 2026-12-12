"""Audit every unified profile, matching the production resolver and local source inventory."""
import argparse
import hashlib
import html
import json
import re
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .catalog import Catalog
from .configurations import Configurations
from .inventory import OUT, collect
from .model import DATA, DATABASE, REPORTS, REVISION, ROOT, WORK
from .reconciliation import Reconciliation, editor_data
from .verify import preservation, write


BACKUPS = DATA/"Backups/01c3b1b"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def fingerprint(catalog,revision,baseline):
    engine = Path(__file__).parent
    files = ("reconciliation.py","reconcile_fields.py","reconcile_tables.py","reconcile_links.py",
             "configurations.py","inheritance.py","catalog.py","profiles.py","audit_reconciliation.py")
    digest = hashlib.sha256(revision.encode())
    with catalog.path.open("rb") as source:
        digest.update(hashlib.file_digest(source,"sha256").digest())
    for file in files:
        digest.update((engine/file).read_bytes())
    digest.update(json.dumps(baseline["independent_sample"],sort_keys=True).encode())
    return digest.hexdigest()


def measure(operation):
    timings = []
    for _ in range(5):
        begin = time.perf_counter()
        operation()
        timings.append(round((time.perf_counter()-begin)*1000,3))
    return {"runs_ms":timings,"median_ms":statistics.median(timings),"max_ms":max(timings)}


def verify_preservation(path, backup):
    result = preservation(path,backup)
    ok = result["integrity"]==result["backup_integrity"]==["ok"] and not any(
        result[key] for key in ("foreign_keys","backup_foreign_keys")
    ) and not any(result["schema"].values()) and not any(
        value for table in result["tables"].values() for value in table.values()
    )
    return ok,result


def all_profiles(catalog, revision, baseline):
    resolver = Reconciliation(catalog)
    configurations = Configurations(catalog)
    with catalog.connection() as db:
        identities = [dict(row) for row in db.execute("SELECT * FROM canonical_entity ORDER BY category,id")]
        registered = dict(db.execute("SELECT id,edition FROM source"))
    coverage = defaultdict(Counter)
    empty, unused, matching, field_report, relation_report, translation_report, conflicts = ([] for _ in range(7))
    variant_report = []
    issues = []
    chosen_samples = {case for samples in baseline["independent_sample"].values() for case in samples}
    samples = []
    before = {row["id"]:row for row in baseline["identities"]}
    by_source = defaultdict(Counter)
    for offset in range(0,len(identities),100):
        batch = identities[offset:offset+100]
        for profile in resolver.profiles(revision,batch).values():
            identifier,category = profile["id"],profile["category"]
            state = profile["completion"]["state"]
            prior = before.get(identifier,{})
            stats = coverage[category]
            stats.update(identities=1,processed=1,complete=state=="complete",partial=state=="partial",
                         description_only=state=="description",empty=state=="name_or_reference",
                         recovered=prior.get("state")!="data" and state in ("complete","partial"),
                         sources_linked=bool(profile["documents"]))
            selected = {
                field:{"method":item["method"],"status":item["status"],"sources":item["sources"],
                       "conflict":item["conflict"],"alternatives":len(item["alternatives"])}
                for field,item in profile["fields"].items()
            }
            used_fields = {mark["field"] for item in selected.values() for mark in item["sources"] if "field" in mark}
            new_fields = sorted(used_fields-set(prior.get("available_fields",[])))
            if new_fields:
                stats["fields_from_reconciliation"] += len(new_fields)
            for field,item in selected.items():
                stats["conflicts"] += item["conflict"]
                if not item["sources"]:
                    issues.append({"id":identifier,"field":field,"code":"missing_provenance"})
                if any(registered.get(row["source_id"])!="2014" for row in item["sources"]):
                    issues.append({"id":identifier,"field":field,"code":"foreign_edition"})
                if item["conflict"]:
                    conflicts.append({"id":identifier,"field":field,"edition":profile["edition"],
                                      "sources":item["sources"],"alternatives":item["alternatives"]})
                for source in {row["source_id"] for row in item["sources"]}:
                    by_source[(category,source)]["resolved_fields"] += 1
            for source in {row["source_id"] for row in profile["sources"] if row.get("active",True)}:
                by_source[(category,source)]["identities"] += 1
            if "progression" in selected:
                progress = profile["fields"]["progression"]["value"]
                stats["progression_rows"] += len(progress)
                stats["progression_20"] += len(progress)==20
            for key in ("hit_die","effects","weight","cost","description_es","description_en","proficiencies","level","armor_class"):
                stats["with_"+key] += key in selected
            names = {language:bool(profile["fields"].get("name_"+language)) for language in ("es","en")}
            translated = all(names.values())
            stats["bilingual_names"] += translated
            stats["bilingual_descriptions"] += "description_es" in selected and "description_en" in selected
            if profile["versions"]:
                stats["official_profiles"] += len(profile["versions"])
            if category in ("weapon","armor","shield","magic_item"):
                options = configurations.options(revision,profile,editor_data(profile))
                stats["configurations"] += len(options)
                stats["derived_configurations"] += sum(row["kind"]=="derived_rule" for row in options)
                stats["with_variants"] += bool(options)
                if options:
                    variant_report.append({"id":identifier,"category":category,"options":options})
            stats["logical_relations"] += len(profile["relations"])
            stats["consolidated_evidence"] += sum(max(0,len(row["sources"])-1) for row in profile["relations"])
            stats["unresolved_relations"] += profile["relations_unresolved"]
            keys = {(r["kind"],r["origin"],r["target"],r["level"],r["context"]) for r in profile["relations"]}
            if len(keys)!=len(profile["relations"]):
                issues.append({"id":identifier,"code":"duplicate_relation"})
            field_report.append({"id":identifier,"category":category,"edition":profile["edition"],"fields":selected})
            if state in ("name_or_reference","description") or profile["completion"]["missing"]:
                empty.append({"id":identifier,"category":category,"state":state,
                              "missing":profile["completion"]["missing"],"sources":prior.get("sources",[])})
            if prior.get("fields_outside_selected_version"):
                unused.append({"id":identifier,"category":category,
                               "outside_before":prior["fields_outside_selected_version"],
                               "unresolved_observations":sorted(set(prior["fields_outside_selected_version"])-used_fields)})
            matching.append({"id":identifier,"category":category,"edition":profile["edition"],
                             "sources":len(profile["sources"]),"documents":profile["documents"],
                             "aliases":len(profile["aliases"]),"version_options":profile["versions"]})
            translation_report.append({"id":identifier,"category":category,"names":names,
                                       "description_es":"description_es" in selected,"description_en":"description_en" in selected})
            if profile["relations"]:
                relation_report.append({"id":identifier,"rows":profile["relations"]})
            if identifier in chosen_samples:
                samples.append({"id":identifier,"category":category,"state":state,
                                "fields":sorted(selected),"relations":len(profile["relations"])})
        if (offset+100)%1000==0:
            print(f"Identidades comprobadas: {min(offset+100,len(identities))}/{len(identities)}",flush=True)
    for category,stats in coverage.items():
        stats["unprocessed"] = stats["identities"]-stats["processed"]
        counts = baseline["categories"].get(category,{})
        stats["before_selected_has_data"] = counts.get("selected_version_has_data",0)
        stats["before_source_has_data"] = counts.get("historical_has_data",0)
        coverage[category] = {key:int(value) for key,value in stats.items()}
    return {"coverage":coverage,"identities":matching,"fields":field_report,"empty":empty,"unused":unused,
            "relations":relation_report,"translations":translation_report,"conflicts":conflicts,
            "variants":variant_report,"samples":samples,"issues":issues,
            "by_source":[{"category":category,"source":source,**counts} for (category,source),counts in sorted(by_source.items())]}


def tests(documentary,commit):
    for row in documentary["checks"]:
        actual = row.get("actual",{})
        if row["id"]=="TEST-001" and isinstance(actual,dict) and actual.get("commit")==commit and "returncode" in actual:
            return {"run":actual["total"],"passed":actual["passed"],"failed":actual["failed"],
                    "skipped":actual["skipped"],"exit_code":actual["returncode"],
                    "documentary_run":documentary["run_id"],"result":actual}
    cmd = [sys.executable,"-X","utf8","-m","unittest","discover","-s","07_Pruebas"]
    run = subprocess.run(cmd,cwd=ROOT,text=True,encoding="utf-8",capture_output=True,check=False)
    text = run.stdout+run.stderr
    executed = re.search(r"Ran (\d+) tests?",text)
    total = int(executed[1]) if executed else 0
    stats = {key:int(value) for key,value in re.findall(r"(failures|errors|skipped)=(\d+)",text)}
    failed = stats.get("errors",0)+stats.get("failures",0)
    skipped = stats.get("skipped",0)
    return {"run":total,"passed":max(0,total-failed-skipped),"failed":failed,"skipped":skipped,
            "exit_code":run.returncode,"log":text}


def finish(args, folder, coverage, baseline):
    git = {"branch":subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip(),
           "commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
           "remote_sha":args.remote_sha}
    compendium_ok,compendium = verify_preservation(args.db,BACKUPS/"compendium.sqlite")
    studio_ok,studio = verify_preservation(args.workspace,BACKUPS/"studio.sqlite")
    baseline_manifest = load(BACKUPS/"baseline.json")
    browser = load(args.browser)
    documentary = load(args.documentary)
    previous = load(args.previous)
    test = tests(documentary,git["commit"])
    before_fail = {row["id"] for row in previous["checks"] if row["status"]=="FAIL"}
    after_fail = {row["id"] for row in documentary["checks"] if row["status"]=="FAIL"}
    checks = [
        ("Compendio original y copia",compendium_ok and compendium["sha256"]==baseline_manifest["compendium"]["sha256"]),
        ("Studio privado y copia",studio_ok and studio["sha256"]==baseline_manifest["studio"]["sha256"]),
        ("Perfiles recorridos y procedencia válida",not coverage["issues"] and
         all(not x["unprocessed"] for x in coverage["coverage"].values())),
        ("Muestra independiente congelada",sorted(item["id"] for item in coverage["samples"])==
         sorted(item for rows in baseline["independent_sample"].values() for item in rows)),
        ("Pruebas automatizadas",test["exit_code"]==0 and test["skipped"]==0),
        ("Pruebas en navegador",browser["status"]=="pass"),
        ("Fallos documentales nuevos",documentary["revision"]==args.revision and not after_fail-before_fail),
        ("Rama sincronizada",git["commit"]==args.remote_sha and git["branch"]=="fase/01c3b1b"),
    ]
    resolver = Reconciliation(Catalog(args.db))
    timing = {"ficha_clase_ms":measure(lambda:resolver.sheet(args.revision,"class:barbarian")),
              "ficha_arma_ms":measure(lambda:resolver.sheet(args.revision,"weapon:halberd")),
              "ficha_raza_ms":measure(lambda:resolver.sheet(args.revision,"race:mpmm-replicante"))}
    summary = {"phase":"01C3B1B","suite":"AUD-01C3B1B","revision":args.revision,"run_id":folder.name,
               "scope":{"mode":"full"},"git":git,"tests":test,"browser":browser,
               "checks":[{"id":f"RECON-{i:02}","description":label,"status":"PASS" if ok else "FAIL"}
                         for i,(label,ok) in enumerate(checks,1)],
               "compare_doc":{"run_id":documentary["run_id"],"inherited_failures":sorted(after_fail&before_fail),
                              "new_failures":sorted(after_fail-before_fail)},
               "compendium":compendium,"workspace":studio,"coverage":coverage["coverage"],"performance":timing,
               "dictamen":"Alcance funcional parcial, pendiente de aprobación"}
    md_rows = "\n".join(f"| {row['id']} | {row['description']} | {row['status']} |" for row in summary["checks"])
    coverage_rows = [(category,stats["identities"],stats["before_selected_has_data"],stats["complete"],stats["partial"],
                      stats["description_only"],stats["empty"],stats["unprocessed"])
                     for category,stats in sorted(coverage["coverage"].items())]
    md_coverage = "\n".join("| "+" | ".join(map(str,row))+" |" for row in coverage_rows)
    md = f"""# AUD-01C3B1B · Reconciliación de fuentes

**{summary['dictamen']}** · Rama \`{git['branch']}\` · commit \`{git['commit']}\`

Revisión documental \`{args.revision}\`. GitHub \`{args.remote_sha}\`.

| Control | Descripción | Resultado |
|---|---|---|
{md_rows}

## Cobertura medida

«Antes» cuenta identidades con datos en el registro elegido por 01C.3B.1A. Las columnas actuales clasifican el núcleo medido por los campos exigidos a cada categoría. La cobertura editorial del manual requiere un denominador independiente.

| Categoría | Identidades | Antes | Núcleo completo | Parcial | Descripción | Nombre o referencia | Sin procesar |
|---|---:|---:|---:|---:|---:|---:|---:|
{md_coverage}

## Verificación

Pruebas automatizadas ejecutadas {test['run']}. Superadas {test['passed']}. Fallidas {test['failed']}. Omitidas {test['skipped']}.
La auditoría documental \`{documentary['run_id']}\` mantiene los controles heredados \`{', '.join(sorted(after_fail&before_fail))}\`. Nuevos fallos documentales \`{', '.join(sorted(after_fail-before_fail)) or 'ninguno'}\`.
Las pruebas de navegador y la comparación exacta de ambas bases están en el JSON.
"""
    page_rows = "".join("<tr>"+"".join("<td>"+html.escape(str(item))+"</td>" for item in row)+"</tr>"
                        for row in coverage_rows)
    check_rows = "".join("<li>"+html.escape(row["id"]+" · "+row["description"]+" · "+row["status"])+"</li>"
                         for row in summary["checks"])
    html_report = ("<!doctype html><html lang='es'><meta charset='utf-8'><title>AUD-01C3B1B</title>"
                   "<meta name='viewport' content='width=device-width'><style>body{font:16px system-ui;color:#eee8f5;"
                   "background:#18151e;max-width:76rem;margin:2rem auto;padding:0 1rem}"
                   "td,th{text-align:left;padding:.45rem;border-bottom:1px solid #554467}</style>"
                   "<h1>AUD-01C3B1B</h1><p>"+html.escape(summary["dictamen"])+"</p><ul>"+check_rows+"</ul>"
                   "<h2>Cobertura medida por categoría</h2><table><thead><tr><th>Categoría</th><th>Identidades</th><th>Antes</th>"
                   "<th>Núcleo completo</th><th>Parcial</th><th>Descripción</th><th>Nombre o referencia</th><th>Sin procesar</th>"
                   "</tr></thead><tbody>"+page_rows+"</tbody></table></html>")
    write(folder/"AUDIT_REVIEW_01C3B1B.md",md)
    write(folder/"audit.md",md)
    write(folder/"audit.html",html_report)
    write(folder/"audit.json",summary)
    write(folder/"RENDIMIENTO_01C3B1B.json",timing)
    return int(any(not ok for _,ok in checks))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DATABASE)
    parser.add_argument("--revision",default=REVISION)
    parser.add_argument("--workspace",type=Path,default=WORK/"studio.sqlite")
    parser.add_argument("--baseline",type=Path,default=OUT/"INVENTARIO_ANTES.json")
    parser.add_argument("--documentary",type=Path)
    parser.add_argument("--previous",type=Path)
    parser.add_argument("--browser",type=Path)
    parser.add_argument("--remote-sha")
    parser.add_argument("--output",type=Path)
    parser.add_argument("--reuse",action="store_true")
    args = parser.parse_args(argv)
    catalog = Catalog(args.db)
    baseline = load(args.baseline) if args.baseline.is_file() else collect(catalog,args.revision)
    if baseline["revision"]!=args.revision:
        parser.error("El inventario corresponde a otra revisión documental.")
    folder = args.output or REPORTS/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    marker = folder/"RESULTADO_RECONCILIACION.json"
    signature = fingerprint(catalog,args.revision,baseline)
    if args.reuse:
        coverage = load(marker)
        if coverage.get("fingerprint")!=signature:
            parser.error("La reconciliación guardada proviene de otros datos o adaptadores.")
    else:
        coverage = all_profiles(catalog,args.revision,baseline)
        coverage["fingerprint"] = signature
        write(marker,coverage)
        for key in ("coverage","identities","fields","empty","unused","relations","translations","conflicts","variants","samples","by_source"):
            write(folder/(key.upper()+"_01C3B1B.json"),coverage[key])
        write(folder/"FUENTES_01C3B1B.json",{"sources":baseline["sources"],"candidates":baseline["candidates"]})
    print(folder,flush=True)
    if all((args.documentary,args.previous,args.browser)):
        return finish(args,folder,coverage,baseline)
    return int(bool(coverage["issues"]))


if __name__=="__main__":
    raise SystemExit(main())
