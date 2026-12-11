"""Controles de extracción masiva, independientes de la incorporación."""
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from copy import copy

from checks.eligibility import audit_profiles
from checks.regression import evaluate, normalize, title, verify_failed_are_reviewed
from core.model import Check, Outcome, digest, read_json, records
from suites.phase01c2b import critical_transitions, metrics


ENUMERATED = {("mm","creature","profile-index"),("mpmm","creature","printed-contents"),
              ("mpmm","race","printed-contents"),("phb","class","pdf-outline"),("phb","race","pdf-outline")}


def input_folder(ctx):
    return ctx.references/"Privados"/"01c3a"/ctx.config["baseline_sha"][:12]


def manifest(ctx):
    metrics_row = ctx.main.execute("SELECT metrics FROM pdf_revision WHERE id=?",(ctx.revision,)).fetchone()
    return json.loads(metrics_row[0])


def inventory(ctx):
    path = input_folder(ctx)/"INVENTARIO_01C3A.json"
    if not path.is_file() or digest(path)!=manifest(ctx)["inventory_sha256"]:
        return Outcome("FAIL",None,"Falta el inventario independiente o difiere de su huella publicada.")
    books = read_json(path)
    if set(books)!=ctx.policy["pages"].keys():
        return Outcome("FAIL",books,"Falta al menos un manual.")
    for book,data in books.items():
        hashes = [row[0] for row in ctx.main.execute("""SELECT DISTINCT digest FROM pdf_review_page
                     WHERE revision_id=? AND source_id=?""",(ctx.revision,book))]
        if hashes!=[data["sha256"]] or not data["entries"]:
            return Outcome("FAIL",books,f"Inventario sin entradas o con huella incompatible para {book}.")
    return Outcome("PASS",books)


def coverage(ctx, books):
    if not books:
        return Outcome("FAIL",None,"El inventario independiente es necesario para medir la cobertura.")
    categories = defaultdict(Counter)
    anchors = defaultdict(list)
    chapter = {(book,page):lot["chapter"] for book,data in books.items() for lot in data["chapters"]
               for page in range(lot["pages"][0],lot["pages"][1]+1)}
    for row in records(ctx.db,"""SELECT id,source_id,physical,category,name,status,kind,provenance
                                 FROM pdf_review_candidate_page ORDER BY source_id,physical,category,name"""):
        source, page, category = row["source_id"],row["physical"],row["category"]
        documentary = row["kind"] in ("heading","reference","fragment","localizer")
        key = source,category,title(row["name"])
        if not documentary:
            anchors[key].append(row)
        else:
            category = json.loads(row["provenance"]).get("inventory_category",category)
        categories[source,chapter[source,page],category]["documentary" if documentary else "structured"] += 1
    missing, ambiguous, seen = [],[],set()
    for source,data in books.items():
        for entry in data["entries"]:
            category,page = entry["category"],entry["physical"]
            if not ctx.in_scope(source,category):
                continue
            key = source,category,title(entry["title"])
            location = *key,page
            if location in seen or not key[-1] or entry["method"] in ("outline","previous_index","printed_index",
                                                                      "printed-spell-list-token"):
                continue
            seen.add(location)
            row = categories[source,chapter[source,page],category]
            row["indexed_signals"] += 1
            population = (source,category,entry["method"]) in ENUMERATED
            row["index_population"] += population
            hits = [candidate for candidate in anchors[key] if candidate["physical"]==page]
            if len(hits)==1:
                row["unique_index_matches"] += 1
                row["population_matches"] += population
            else:
                item = {"source_id":source,**entry,"matching_ids":[candidate["id"] for candidate in hits]}
                (ambiguous if hits else missing).append(item)
    groups = []
    for (source,section,kind),counts in sorted(categories.items()):
        row = dict(counts)
        groups.append({"source_id":source,"chapter":section,"category":kind,**row,
                       "inventory_coverage":round(counts["population_matches"]/counts["index_population"],4)
                       if counts["index_population"] else None,"total_expected":None})
    return Outcome("EXECUTED",{"groups":groups,"unmatched_inventory":missing,"ambiguous_inventory":ambiguous},
                   "La cobertura mide coincidencias en las poblaciones enumeradas. El total de entidades verificadas "
                   "permanece desconocido. Una señal sin coincidencia requiere cotejo.")


def lots(ctx):
    published = manifest(ctx)
    batch = published["lots"]
    pages = defaultdict(Counter)
    for key, entry in batch.items():
        first,last = entry["pages"]
        if entry["status"]!="confirmed" or entry["batch"]!=key:
            return Outcome("FAIL",key,"Se encontró un lote no confirmado.")
        pages[entry["manual"]].update(range(first,last+1))
    expected = {book:Counter(range(1,n+1)) for book,n in ctx.policy["pages"].items()}
    if pages!=expected:
        return Outcome("FAIL",{"pages":{book:dict(counts) for book,counts in pages.items()}},
                       "La planificación dejó páginas repetidas o sin procesar.")
    path = input_folder(ctx)/"PUBLICACION_01C3A.json"
    local = read_json(path)
    retry = local.get("retry") if local.get("revision")==ctx.revision else None
    if not retry or retry["processed"] or retry["avoided_batches"]!=len(batch):
        return Outcome("MANUAL_REVIEW",{"lots":batch},"Falta una repetición observada sin reextracción.")
    by_manual = defaultdict(Counter)
    extractor_time = Counter()
    for entry in batch.values():
        by_manual[entry["manual"]].update({k:entry[k] for k in ("seconds","validation_seconds","candidates","evidence")})
        extractor_time.update(entry["extractor_ms"])
    trials = records(ctx.main,"""SELECT id,json_extract(metrics,'$.elapsed_seconds') AS seconds,
                                 json_extract(metrics,'$.execution.processed') AS processed
                  FROM pdf_revision WHERE json_extract(versions,'$.phase')='01C3A' ORDER BY created,id""")
    for trial in trials:
        trial["processed"] = json.loads(trial["processed"] or "null")
    return Outcome("PASS",{"lots":batch,"retry":retry,"revision":ctx.revision,
                          "by_manual":{book:dict(counts) for book,counts in by_manual.items()},
                          "extractor_ms":dict(extractor_time),"trials":trials,
                          "selective":published.get("execution"),"max_bytes":published["memory_bytes"]})


def comparison(ctx):
    before_id = ctx.policy["01c3a"]["parent_revision"]
    before, after = metrics(ctx.main,before_id),metrics(ctx.main,ctx.revision)
    return Outcome("EXECUTED",{"parent":before_id,"current":ctx.revision,"before":before,"after":after,
                              "delta":{key:after[key]-n for key,n in before.items() if isinstance(n,int)}})


def issues(ctx):
    rows = records(ctx.db,"""SELECT i.id,i.candidate_id,c.source_id,p.physical,p.printed,c.category,c.name,
           i.field,i.value AS observed,i.code,i.severity,i.explanation, i.status,c.status AS candidate_status,
           b.bbox,b.raw AS original,p.digest,c.provenance
           FROM pdf_review_issue i JOIN pdf_review_candidate_page c ON (c.revision_id,c.id)=(i.revision_id,i.candidate_id)
           LEFT JOIN pdf_review_field f ON (f.revision_id,f.candidate_id,f.path,f.sequence)=
                (i.revision_id,i.candidate_id,i.field,0) AND i.code='ability_modifier_inconsistent'
           JOIN pdf_review_page p ON p.revision_id=i.revision_id AND p.page_id=coalesce(f.page_id,i.page_id)
           JOIN pdf_review_block b ON b.revision_id=i.revision_id AND b.page_id=p.page_id
                AND b.ordinal=coalesce(f.ordinal,i.ordinal)
           WHERE i.status='open' ORDER BY c.source_id,p.physical,i.severity,i.id""")
    for row in rows:
        row["observed"] = json.loads(row["observed"])
        row["provenance"] = json.loads(row["provenance"])
        row["proposed"] = None
        row["alternatives"] = ["contrastar_lectura","corregir_extraccion_en_revision_nueva","conservar_bloqueo"]
    bad = [row["id"] for row in rows if row["severity"]=="critical" and row["candidate_status"]!="blocked"]
    return Outcome("FAIL" if bad else "PASS",{"by_severity":dict(Counter(row["severity"] for row in rows)),
                   "by_code":dict(Counter(row["code"] for row in rows)),"critical_without_block":bad,"rows":rows})


def duplicates(ctx):
    rows = records(ctx.db,"""SELECT source_id,physical,category,name,count(*) AS records,
        count(DISTINCT id) AS ids,count(DISTINCT bbox) AS bounds
        FROM pdf_review_candidate_page GROUP BY source_id,physical,category,name HAVING count(*)>1
        ORDER BY source_id,physical,category,name""")
    return Outcome("MANUAL_REVIEW" if rows else "PASS",rows,
                   "Comparar título, variante, propietario y coordenadas de los grupos repetidos.")


def historical_drow(ctx):
    parent = copy(ctx)
    parent.revision = ctx.policy["01c3a"]["parent_revision"]
    return critical_transitions(parent)


def storage(ctx):
    sql = """SELECT d.name,s.type,sum(d.pgsize) AS bytes,count(*) AS pages
        FROM dbstat d JOIN sqlite_schema s ON s.name=d.name
        WHERE s.type IN ('table','index') GROUP BY d.name,s.type ORDER BY bytes DESC,d.name"""
    driver = "sqlite3"
    try:
        rows = records(ctx.main,sql)
    except sqlite3.OperationalError as error:
        if "no such table: dbstat" not in str(error):
            raise
        try:
            import apsw
        except ImportError:
            return Outcome("WARNING",{"database_bytes":ctx.path.stat().st_size},
                           "Este SQLite no expone dbstat. APSW permite medir el espacio por objeto.")
        driver = f"APSW {apsw.apswversion()}"
        with closing(apsw.Connection(str(ctx.path.resolve()),flags=apsw.SQLITE_OPEN_READONLY)) as connection:
            connection.execute("PRAGMA query_only=ON")
            rows = [dict(zip(("name","type","bytes","pages"),row)) for row in connection.execute(sql)]
    return Outcome("EXECUTED",{"tables":[r for r in rows if r["type"]=="table"],
                               "indexes":[r for r in rows if r["type"]=="index"],
                               "driver":driver,
                               "database_bytes":ctx.path.stat().st_size,"baseline_bytes":ctx.baseline.stat().st_size})


def evaluate_sample(ctx, spec):
    case = normalize(spec)
    after = evaluate(ctx.db,case,True)
    good = after["found"]==int(case["exists"]) and all(field["passed"] for field in after["fields"])
    return Outcome("PASS" if good else "FAIL",{"name":case["name"],"physical":case["page"],
                   "source_id":case["source"],"category":case["category"],"group":case["group"],
                   "expected_present":case["exists"],"before":None,"after":after})


def checks(ctx, results):
    def previous(key):
        return next((row["actual"] for row in results if row["id"]==key),None)

    definitions = (
        ("MASS-001","Inventario documental independiente","critical","Ejemplares y huella de inventario",lambda:inventory(ctx)),
        ("MASS-002","Cobertura por capítulo, categoría e índice","informative","Coincidencias y ausencias con localizador",
         lambda:coverage(ctx,previous("MASS-001"))),
        ("MASS-003","Lotes, caché y repetición real","high","Una confirmación por página y repetición sin duplicados",lambda:lots(ctx)),
        ("MASS-004","Comparativa documental con el cierre anterior","informative","Cierre congelado de 01C.2B",lambda:comparison(ctx)),
        ("MASS-005","Incidencias, estado y resolución documental","critical","Cero críticas sin bloqueo",lambda:issues(ctx)),
        ("MASS-006","Coincidencias de título y anclaje","medium","Duplicidades y segmentos revisables",lambda:duplicates(ctx)),
        ("MASS-007","Ocupación de tablas e índices","informative","Medición con dbstat",lambda:storage(ctx)),
        ("CLOSE-004","Aptitud por perfil, campo y dependencia","critical","Incorporación independiente de staging",
         lambda:audit_profiles(ctx)),
        ("B-CMP-003","Trazabilidad histórica de las 25 críticas iniciales","critical","Conservar fallo histórico del Inquisidor",
         lambda:historical_drow(ctx)),
    )
    for key,label,severity,expected,fn in definitions:
        yield Check(key,label,"Extracción masiva",severity,expected,"Revisión 01C.3A y artefactos locales",
                    fn if not ctx.document_filter else lambda:Outcome("SKIPPED",None,"Se requiere alcance completo."))
    sample_path = ctx.references/"Privados/01c3a/muestra_independiente.json"
    frozen = ctx.policy["01c3a"].get("holdout_sha256")
    exists = bool(frozen and sample_path.is_file() and digest(sample_path)==frozen)
    yield Check("MASS-REF","Huella de muestra independiente","Regresión","high",frozen,sample_path.name,
                lambda:Outcome("PASS" if exists else "FAIL",frozen))
    if exists:
        for index,spec in enumerate(read_json(sample_path)["cases"],1):
            yield Check(f"01C3A-REG-{index:02}",spec["name"],"Regresión","medium",spec.get("checks"),
                        "Cotejo local independiente",lambda spec=spec:evaluate_sample(ctx,spec))
    yield Check("MASS-008","Aislamiento de discrepancias de la muestra completa","Extracción masiva","high",[],
                "Resultados históricos y nueva muestra independiente",
                lambda:verify_failed_are_reviewed(results,("01C2-REG-","01C2A-REG-","01C2B-REG-","01C3A-REG-")))
