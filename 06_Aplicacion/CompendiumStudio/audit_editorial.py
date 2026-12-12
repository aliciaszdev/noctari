"""Reproduce the 01C.3B.2 editorial, mechanical and preservation reports locally."""
import argparse
import hashlib
import html
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from .audit_reconciliation import all_profiles, fingerprint, load, measure, tests, verify_preservation
from .catalog import Catalog
from .editor import Editor
from .editorial import editorial_counts, inventory
from .model import DATA, DATABASE, REVISION, ROOT, WORK
from .verify import write
from .workspace import Workspace


BACKUP = DATA/"Backups/01c3b2"
PREVIOUS = DATA/"Informes/Privados/01c3b1b"
OUTPUT = DATA/"Informes/Privados/01c3b2"
OLD_AUDIT = DATA/"Auditoria/reports/20261212T142730.006304Z/audit.json"
MEASURES = ("identities","complete","partial","description_only","empty","bilingual_names",
            "bilingual_descriptions","logical_relations","configurations","progression_rows")
TITLES = {"identities":"Identidades","complete":"Núcleo completo","partial":"Parcial",
          "description_only":"Descripción","empty":"Nombre o referencia","bilingual_names":"Nombres bilingües",
          "bilingual_descriptions":"Descripciones bilingües","logical_relations":"Relaciones",
          "configurations":"Configuraciones","progression_rows":"Filas de progresión"}


def current_commit():
    return subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()


def snapshot(catalog, output, baseline):
    files = ("editorial.py",)
    signature = hashlib.sha256(fingerprint(catalog,REVISION,baseline).encode())
    for file in files:
        signature.update(Path(__file__).with_name(file).read_bytes())
    signature = signature.hexdigest()
    cached = output/"estado_auditor_editorial.json"
    if cached.is_file() and (saved := load(cached)).get("fingerprint")==signature:
        return saved
    result = {"fingerprint":signature,"profiles":all_profiles(catalog,REVISION,baseline),
              "index":inventory(catalog,REVISION)}
    write(cached,result)
    return result


def compare_fields(old,new):
    previous = {row["id"]:set(row["fields"]) for row in old}
    gained,lost = [],[]
    for row in new:
        before,after = previous.get(row["id"],set()),set(row["fields"])
        for records,keys in ((gained,after-before),(lost,before-after)):
            for key in sorted(keys):
                records.append({"id":row["id"],"category":row["category"],"field":key,
                                "sources":row["fields"].get(key,{}).get("sources",[])})
    return {"gained":gained,"lost":lost}


def documentary_checks(old,new):
    def failed(report):
        return {row["id"]:row for row in report["checks"] if row["status"]=="FAIL"}
    before,after = failed(old),failed(new)
    return {"previous_failures":sorted(before),"current_failures":sorted(after),
            "new_failures":sorted(set(after)-set(before)),
            "cases":[after[key] for key in ("SEM-002","B-CMP-003","01C3A-REG-02") if key in after]}


def encoding(catalog):
    results = {}
    with catalog.connection() as db:
        for key,query in {
            "canonical_names":"SELECT id,name_es,name_en FROM canonical_entity",
            "candidate_names":"SELECT id,name,'' FROM pdf_review_candidate WHERE revision_id=?",
        }.items():
            arguments = (REVISION,) if "?" in query else ()
            suspicious = []
            total = 0
            for identifier,*names in db.execute(query,arguments):
                total += 1
                if any("\ufffd" in value or re.search(r"(?<=\w)\?(?=\w)",value) for value in names if value):
                    suspicious.append(identifier)
            results[key] = {"checked":total,"suspect_ids":suspicious}
    old = (ROOT/"01_Documentacion/Auditorias/MATRIZ_01C3B1B.md").read_text(encoding="utf-8")
    results["historical_markdown"] = [index for index,line in enumerate(old.splitlines(),1)
                                     if re.search(r"(?<=\w)\?(?=\w)",line)]
    return results


def performance(catalog,index):
    with tempfile.TemporaryDirectory() as temporary:
        editor = Editor(Workspace(Path(temporary)/"studio.sqlite",catalog))
        cold = measure(lambda:inventory(catalog,REVISION))
        editor.editorial.index(REVISION)
        return {
            "inventory_from_cacheable_sources":cold,"edition_and_candidates":len(index["candidates"]),
            "catalogue_25":measure(lambda:editor.catalogue(REVISION,{"view":"working","limit":25})),
            "search_25":measure(lambda:editor.catalogue(REVISION,{"view":"working","q":"alabarda"})),
            "class_summary":measure(lambda:editor.sheet(REVISION,"canonical:class:ranger",compact_reading=True)),
            "access_on_demand":measure(lambda:editor.sheet_links(REVISION,"canonical:class:ranger",None,"spell_access")),
        }


def markdown(report):
    rows = [
        "# Noctari · revisión técnica y funcional de 01C.3B.2", "",
        f"Revisión documental `{REVISION}`.", "",
        f"Commit evaluado `{report['commit']}`. Remoto verificado `{report['remote_sha'] or 'pendiente'}`.", "",
        "La aceptación técnica y la funcional corresponden al propietario.", "",
        "| Control | Resultado |", "|---|---|",
        *(f"| {key} | {'PASS' if passed else 'PENDIENTE O FAIL'} |" for key,passed in report["checks"].items()), "",
        "## Inventario y propuestas", "",
        f"Se examinaron {report['index_total']} entradas de índices y listados independientes. "
        f"Hay {report['matched_index']} coincidencias por título y página. El denominador por categoría se mantiene "
        "desconocido donde solo se disponga de un listado parcial, marcadores de navegación o repeticiones por acceso.", "",
        "| Destino de los candidatos | Número |","|---|---:|",
        *(f"| {key} | {value} |" for key,value in sorted(report["destinations"].items())), "",
        "Los expedientes incluyen registros estructurales. Las propuestas se consultan en su categoría y se editan en "
        "el espacio privado. La aptitud documental y la incorporación se rigen por la revisión de origen.", "",
        "## Cobertura mecánica y comparación", "",
        "| Categoría | Identidades | Núcleo antes | Núcleo actual | Parcial | Descripción | Referencia |",
        "|---|---:|---:|---:|---:|---:|---:|",
        *(f"| {key} | {data['after']['identities']} | {data['before']['complete']} | {data['after']['complete']} | "
          f"{data['after']['partial']} | {data['after']['description_only']} | {data['after']['empty']} |"
          for key,data in sorted(report["comparison"].items())), "",
        f"Campos ganados {report['gained']}. Campos perdidos {report['lost']}. El núcleo completo indica los campos "
        "que mide cada categoría. La ejecución efectiva de reglas se mantiene fuera de esta métrica.", "",
        "## Incidencias y aceptación funcional", "",
        "Los resultados documentales heredados, los cotejos y la distinción entre extracción y errata figuran en "
        "`INCIDENCIAS_01C3B2.json`. Las fichas con críticas conservan el bloqueo de la revisión publicada.", "",
        f"Escenarios de Chrome registrados {len(report['browser'].get('scenarios',[]))}. "
        "Las capturas de la aplicación con fuentes locales se conservan en el directorio privado del navegador.", "",
        "La correspondencia con los ST originales requiere la lista numerada del propietario. "
        "La matriz del repositorio conserva por separado la reconstrucción histórica y el encargo de esta fase.", "",
    ]
    return "\n".join(rows)


def report_html(report):
    def cells(class_name,items):
        return "<tr class='"+class_name+"'>"+"".join("<td>"+html.escape(str(item))+"</td>" for item in items)+"</tr>"
    checks = "".join(cells("pass" if ok else "pending",(title,"PASS" if ok else "Pendiente o FAIL"))
                     for title,ok in report["checks"].items())
    rows = "".join(cells("",[category,*[data["after"][key] for key in MEASURES]])
                   for category,data in sorted(report["comparison"].items()))
    headers = "".join("<th>"+title+"</th>" for title in TITLES.values())
    scenarios = "".join("<li>"+html.escape(scenario)+"</li>" for scenario in report["browser"].get("scenarios",[]))
    failures = ", ".join(report["documentary_failures"])
    return f"""<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Noctari · 01C.3B.2</title><style>
body{{font:16px/1.5 system-ui;background:#17141e;color:#f4eef9;margin:2rem auto;max-width:85rem;padding:0 1rem}}
table{{border-collapse:collapse;width:100%;margin-bottom:2rem}}td,th{{border-bottom:1px solid #51425f;text-align:left;padding:.6rem}}
th{{background:#352846}} .pass td:last-child{{color:#a7dfc3}} .pending td:last-child{{color:#f2c578}}
.table{{overflow:auto}} a{{color:#d8b8fb}}</style>
<h1>Noctari · Auditoría 01C.3B.2</h1><p>La aceptación técnica y funcional corresponde al propietario.</p>
<p>Commit {html.escape(report['commit'])} · <a href="AUDIT_REVIEW_01C3B2.md">Informe Markdown</a> ·
<a href="audit.json">Informe JSON</a></p>
<h2>Controles</h2><table><thead><tr><th>Control</th><th>Resultado</th></tr></thead><tbody>{checks}</tbody></table>
<p>Controles documentales con fallo en la revisión auditada · {html.escape(failures or 'ninguno')}.</p>
<p><a href="INCIDENCIAS_01C3B2.json">Incidencias y cotejos</a></p>
<h2>Cobertura mecánica</h2><div class="table"><table><thead><tr><th>Categoría</th>{headers}</tr></thead>
<tbody>{rows}</tbody></table></div><h2>Pruebas funcionales</h2><ol>{scenarios}</ol></html>"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documentary",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=OUTPUT/"auditoria")
    parser.add_argument("--browser",type=Path,default=OUTPUT/"navegador/NAVEGADOR_01C3B2.json")
    parser.add_argument("--cotejos",type=Path,default=OUTPUT/"cotejos/INCIDENCIAS_COTEJADAS.json")
    parser.add_argument("--remote-sha")
    args = parser.parse_args(argv)
    output = args.output.resolve()
    catalog = Catalog(DATABASE)
    baseline = load(PREVIOUS/"INVENTARIO_ANTES.json")
    previous = PREVIOUS/"reconciliacion"
    before = load(previous/"COVERAGE_01C3B1B.json")
    saved = snapshot(catalog,output,baseline)
    profiles,index = saved["profiles"],saved["index"]
    coverage = profiles["coverage"]
    field_delta = compare_fields(load(previous/"FIELDS_01C3B1B.json"),profiles["fields"])
    comparison = {category:{point:{key:int(data.get(key,0)) for key in MEASURES}
                            for point,data in (("before",before[category]),("after",values))}
                  for category,values in coverage.items()}
    documentary = load(args.documentary)
    issues = documentary_checks(load(OLD_AUDIT),documentary)
    issues["cotejos"] = load(args.cotejos) if args.cotejos.is_file() else []
    browser = load(args.browser) if args.browser.is_file() else {}
    regressions = {}
    for phase in ("1a","1b"):
        evidence = args.browser.parent/f"regresion-01c3b{phase}"/f"NAVEGADOR_01C3B{phase.upper()}.json"
        if evidence.is_file():
            regressions[phase] = load(evidence)
    compendium_ok,compendium = verify_preservation(DATABASE,BACKUP/"compendium.sqlite")
    workspace_ok,workspace = verify_preservation(WORK/"studio.sqlite",BACKUP/"studio.sqlite")
    manifest = load(BACKUP/"baseline.json")
    commit = current_commit()
    suite = tests(documentary,commit)
    samples = profiles["samples"]
    sample_ids = {row["id"] for row in samples}
    destinations = Counter(row["state"] for row in index["candidates"])
    utf8 = encoding(catalog)
    checks = {
        "Compendio y copia exactos":compendium_ok and compendium["sha256"]==manifest["compendium"]["sha256"],
        "Espacio privado y copia exactos":workspace_ok and workspace["sha256"]==manifest["studio"]["sha256"],
        "Categorías recorridas y procedencia":set(coverage)==set(before) and not profiles["issues"],
        "Muestra congelada de todas las categorías":all(set(group)<=sample_ids for group in baseline["independent_sample"].values()),
        "Pruebas automatizadas en el commit":suite["exit_code"]==0 and suite["run"]>=103,
        "Escenarios de Chrome":browser.get("status")=="pass" and len(browser.get("scenarios",[]))>=18,
        "Regresiones funcionales de Studio":set(regressions)=={"1a","1b"} and all(
            result.get("status")=="pass" for result in regressions.values()),
        "Regresiones documentales nuevas":not issues["new_failures"],
        "Rama sincronizada":args.remote_sha==commit,
    }
    data = {"commit":commit,"remote_sha":args.remote_sha,"checks":checks,"revision":REVISION,
            "index_total":len(index["independent"]),"matched_index":sum(bool(r["associated_candidates"]) for r in index["independent"]),
            "destinations":dict(destinations),"comparison":comparison,"gained":len(field_delta["gained"]),
            "lost":len(field_delta["lost"]),"browser":browser,"browser_regressions":regressions,
            "tests":suite,"documentary_failures":issues["current_failures"],
            "editorial":editorial_counts(index,coverage),"encoding":utf8}
    deliverables = {
        "INVENTARIO_EDITORIAL":{"entries":index["independent"],"measured":index["measured"]},
        "COBERTURA_EDITORIAL":data["editorial"],
        "COBERTURA_MECANICA":comparison,"IDENTIDADES_Y_CANDIDATOS":index["candidates"],"CAMPOS_RECUPERADOS":field_delta,
        "PERFILES":profiles["empty"],"PROGRESIONES":{key:values for key,values in coverage.items()
                                                   if key in ("class","subclass","progression")},
        "CLASES_SUBCLASES":{key:coverage[key] for key in ("class","subclass","class_feature","progression")},
        "RAZAS_Y_RASGOS":{key:coverage.get(key,{"identities":0,"processed":0})
                         for key in ("race","subrace","lineage","racial_trait")},
        "DOTES_Y_TRASFONDOS":[row for row in index["candidates"] if row["category"] in ("feat","background")],
        "CONJUROS_Y_ACCESOS":[{"id":entry["id"],"rows":[row for row in entry["rows"] if row["kind"]=="spell_access"]}
                             for entry in profiles["relations"] if any(row["kind"]=="spell_access" for row in entry["rows"])],
        "TRADUCCIONES":profiles["translations"],"VARIANTES":profiles["variants"],"INCIDENCIAS":issues,
        "FUENTES_Y_LICENCIAS":baseline["sources"],"PRUEBAS":{"automated":suite,"browser":browser,
                                                          "browser_regressions":regressions,"samples":samples},
        "RENDIMIENTO":performance(catalog,index),"CONSERVACION":{"compendium":compendium,"studio":workspace},
    }
    for name,value in deliverables.items():
        write(output/f"{name}_01C3B2.json",value)
    write(output/"audit.json",data)
    (output/"AUDIT_REVIEW_01C3B2.md").write_text(markdown(data),encoding="utf-8")
    (output/"audit.html").write_text(report_html(data),encoding="utf-8")
    print(output,flush=True)
    return int(not all(checks.values()))


if __name__=="__main__":
    raise SystemExit(main())
