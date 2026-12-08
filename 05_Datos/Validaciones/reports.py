import csv
import json
import platform
import statistics
import sqlite3
import time
from collections import Counter

from common import DATA, RELEASE, REPORTS, decode, write_json


def rows(db, sql, parameters=()):
    return [dict(row) for row in db.execute(sql,parameters)]


def count(db, sql, parameters=()):
    return db.execute(sql,parameters).fetchone()[0]


def csv_report(file, records, fields):
    with (REPORTS / file).open("w",encoding="utf-8-sig",newline="") as out:
        writer = csv.DictWriter(out,fieldnames=fields,extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def validate(db):
    checks = {
        "integrity_check": [row[0] for row in db.execute("PRAGMA integrity_check")],
        "foreign_key_check": rows(db,"PRAGMA foreign_key_check"),
        "invalid_source": rows(db,"SELECT id FROM source WHERE trim(content_license)='' OR edition<>'2014'"),
        "invalid_key": rows(db,"SELECT id FROM entity WHERE id<>category||':'||canonical_key OR canonical_key=''"),
        "duplicate_active": rows(db,"""SELECT source_id,external_id,count(*) AS total FROM entity_version
                               WHERE active GROUP BY source_id,external_id HAVING count(*)>1"""),
        "missing_source_version": rows(db,"""SELECT e.id FROM current_entity e WHERE NOT EXISTS(
                                      SELECT 1 FROM entity_version v WHERE v.entity_id=e.id AND v.active)"""),
        "unsupported_document": rows(db,"""SELECT id FROM entity_version WHERE active AND source_id='open5e'
                                    AND coalesce(json_extract(payload,'$.document.key'),
                                    json_extract(payload,'$.document'),'') NOT LIKE '%srd-2014%'"""),
        "revised_api_path": rows(db,"SELECT id FROM entity_version WHERE json_extract(payload,'$.url') LIKE '/api/2024/%'"),
        "invalid_document_page": rows(db,"""SELECT v.id FROM entity_version v JOIN document d ON d.source_id=v.source_id
                                     WHERE v.page IS NOT NULL AND (v.page<1 OR v.page>d.page_count)"""),
        "missing_normal_fields": rows(db,"""SELECT v.id FROM entity_version v JOIN entity e ON e.id=v.entity_id
                                    WHERE source_id='bits' AND active AND (
                                    (e.category='spell' AND NOT EXISTS(SELECT 1 FROM spell s WHERE s.version_id=v.id))
                                    OR (e.category='creature' AND NOT EXISTS(SELECT 1 FROM creature c WHERE c.version_id=v.id))
                                    OR (e.category='progression' AND NOT EXISTS(SELECT 1 FROM progression p WHERE p.version_id=v.id)))""")
    }
    return {"ok":checks["integrity_check"]==["ok"] and not any(
        value for key,value in checks.items() if key!="integrity_check"),"checks":checks,
        "pending_issues":rows(db,"SELECT kind,count(*) AS total FROM issue WHERE active GROUP BY kind ORDER BY kind")}


QUERIES = {
    "spell_name_es": ("""SELECT e.id,l.name FROM label_fts JOIN label l ON l.id=label_fts.rowid
                       JOIN entity_version v ON v.id=l.version_id JOIN entity e ON e.id=l.entity_id
                       WHERE label_fts MATCH ? AND v.active AND l.lang='es' AND e.category='spell' LIMIT 20""",('"brumoso"',)),
    "spell_name_en": ("""SELECT e.id,l.name FROM label_fts JOIN label l ON l.id=label_fts.rowid
                       JOIN entity_version v ON v.id=l.version_id JOIN entity e ON e.id=l.entity_id
                       WHERE label_fts MATCH ? AND v.active AND l.lang='en' AND e.category='spell' LIMIT 20""",('"thunderwave"',)),
    "spell_class_and_level": ("""SELECT v.entity_id FROM spell s JOIN entity_version v ON v.id=s.version_id
                                 JOIN relation r ON r.version_id=v.id
                                 WHERE r.target_id=? AND r.kind='classes' AND v.active AND s.level=? LIMIT 50""",("class:wizard",3)),
    "creature_by_name": ("""SELECT * FROM current_entity WHERE id=? AND category='creature'""",("creature:aboleth",)),
    "creature_cr": ("""SELECT v.entity_id,c.hp,c.armor_class FROM creature c JOIN entity_version v ON v.id=c.version_id
                     WHERE cr BETWEEN ? AND ? AND v.active ORDER BY cr,version_id LIMIT 50""",(1,3)),
    "complete_profile": ("""SELECT v.source_id,v.payload,c.profile FROM entity_version v JOIN creature c ON c.version_id=v.id
                           WHERE v.entity_id=? AND v.active ORDER BY v.id""",("creature:aboleth",)),
    "features_by_level": ("""SELECT p.level,p.features,p.spellcasting FROM progression p
                           JOIN entity_version v ON v.id=p.version_id WHERE v.active AND p.class_id=?
                           AND p.level BETWEEN ? AND ?""",("class:druid",1,5)),
    "actions": ("""SELECT a.name,a.payload FROM entity_version v JOIN action a ON a.version_id=v.id
                 WHERE v.entity_id=? AND v.active LIMIT 50""",("creature:aboleth",)),
    "magic_items": ("""SELECT l.name,v.entity_id FROM label_fts JOIN label l ON l.id=label_fts.rowid
                      JOIN entity_version v ON v.id=l.version_id JOIN entity e ON e.id=l.entity_id
                      WHERE label_fts MATCH ? AND v.active AND e.category='magic_item' LIMIT 50""",('"weapon"',)),
    "relations": ("SELECT version_id,target_id FROM relation WHERE target_id=? ORDER BY kind,version_id LIMIT 100",("class:wizard",)),
    "effects": ("SELECT definition FROM mechanic_case c JOIN mechanic_trigger t ON t.case_id=c.id WHERE t.event=? ORDER BY t.priority",("concentration_lost",))
}


def benchmark(db,path, repeats=35):
    benchmarks = {}
    for key,(sql,params) in QUERIES.items():
        db.execute(sql,params).fetchall()
        elapsed = []
        for _ in range(repeats):
            start = time.perf_counter_ns()
            result = db.execute(sql,params).fetchall()
            elapsed.append((time.perf_counter_ns()-start)/1_000_000)
        benchmarks[key] = {"rows":len(result),"median_ms":round(statistics.median(elapsed),4),
                           "p95_ms":round(sorted(elapsed)[int(.95*(repeats-1))],4),
                           "plan":[row[3] for row in db.execute("EXPLAIN QUERY PLAN "+sql,params)]}
    return {"bytes":path.stat().st_size,"sqlite":sqlite3.sqlite_version,"python":platform.python_version(),
            "platform":platform.platform(),"repetitions":repeats,"cache":"warm, same connection",
            "tables":count(db,"SELECT count(*) FROM pragma_table_list WHERE schema='main' AND type IN ('table','virtual') AND name NOT LIKE 'sqlite_%'"),
            "indices":count(db,"SELECT count(*) FROM sqlite_schema WHERE type='index'"),
            "queries":benchmarks}


def source_report(db):
    output = []
    for source in rows(db,"SELECT * FROM source ORDER BY kind,id"):
        sid = source["id"]
        if sid.startswith("errata-"):
            continue
        files = rows(db,"SELECT path,sha256,byte_count,acquired FROM source_file WHERE source_id=? ORDER BY path",(sid,))
        imports = rows(db,"SELECT * FROM import_run WHERE source_id=? ORDER BY id",(sid,))
        active = next((r for r in reversed(imports) if r["status"]=="complete" and r.get("stage","base")=="base"),None)
        doc_rows = rows(db,"SELECT source_id,page_count FROM document WHERE source_id=? OR (?='errata' AND source_id LIKE 'errata-%')",(sid,sid))
        imported = count(db,"SELECT count(*) FROM entity_version WHERE source_id=? AND active",(sid,))
        non_records = sid in {"sage","errata","srd-en","srd-es"} or source["kind"]=="manual"
        issue_counts = {r["kind"]:r["total"] for r in rows(db,"SELECT kind,count(*) AS total FROM issue WHERE source_id=? AND active GROUP BY kind",(sid,))}
        available = active["read_count"] if active and not non_records else None
        output.append({**source,"files":files,"documents":doc_rows,"available_records":available,
                       "downloaded_records":available if source["kind"]=="dataset" else None,
                       "candidates":active["read_count"] if active and non_records else None,
                       "imported_records":imported,"new_entities":active["new_count"] if active else 0,
                       "matching_existing":active["duplicate_count"] if active else 0,
                       "pending_records":max(0,available-imported) if available is not None else None,
                       "errors":sum(r["status"]=="failed" for r in imports),"issues":issue_counts,
                       "status":"imported" if imported else "downloaded_or_inventoried" if files else "reference",
                       "categories":rows(db,"""SELECT e.category,count(*) AS total FROM entity_version v JOIN entity e
                                           ON e.id=v.entity_id WHERE v.source_id=? AND v.active GROUP BY e.category""",(sid,))})
    return output


def categories(db):
    definitions = decode(DATA / "Esquemas/categories.json")
    raw = defaultdict_counts(db)
    return [{"category":key,"label_es":name,**raw.get(key, dict(manuals=0,external=0,entities=0,pending=0,validated=0,components=0))}
            for key,name in definitions.items()]


def defaultdict_counts(db):
    result = {}
    for row in rows(db,"""WITH grouped AS(
          SELECT e.category,e.id,sum(s.kind='manual')>0 AS manual,sum(s.kind<>'manual')>0 AS external,
                 sum(v.review='validated')>0 AS validated
          FROM entity_version v JOIN entity e ON v.entity_id=e.id JOIN source s ON s.id=v.source_id
          WHERE v.active GROUP BY e.category,e.id)
          SELECT category,sum(manual) AS manuals,sum(external) AS external,count(*) AS entities,
                 sum(NOT validated) AS pending,sum(validated) AS validated FROM grouped GROUP BY category"""):
        result[row.pop("category")] = {**row,"components":0}
    for row in rows(db,"SELECT phase,count(*) AS total FROM action a JOIN entity_version v ON v.id=a.version_id WHERE v.active AND v.source_id='bits' GROUP BY phase"):
        result[row["phase"]] = dict(manuals=0,external=row["total"],entities=0,pending=row["total"],validated=0,components=row["total"])
    for key,sql in {
        "mechanic":"SELECT count(*) FROM mechanic",
        "variant":"SELECT count(*) FROM variant JOIN entity_version v ON v.id=variant.version_id WHERE v.active",
        "relation":"SELECT count(*) FROM relation r JOIN entity_version v ON v.id=r.version_id WHERE v.active",
        "translation":"SELECT count(DISTINCT l.entity_id) FROM label l JOIN entity_version v ON v.id=l.version_id WHERE v.active AND l.lang='es' AND l.role='name' AND EXISTS (SELECT 1 FROM label en JOIN entity_version e ON e.id=en.version_id WHERE en.entity_id=l.entity_id AND en.lang='en' AND en.role='name' AND e.active)"
    }.items():
        total = count(db,sql)
        result[key] = dict(manuals=0,external=0,entities=0,pending=total,validated=0,components=total)
    return result


def generate(db,path):
    REPORTS.mkdir(exist_ok=True,parents=True)
    sources = source_report(db)
    cats = categories(db)
    issues = rows(db,"SELECT source_id,kind,location,detail FROM issue WHERE active ORDER BY source_id,kind,location")
    write_json(REPORTS/"source_registry.json",sources)
    write_json(REPORTS/"import_report.json",rows(db,"SELECT * FROM import_run ORDER BY id"))
    validation = validate(db)
    performance = benchmark(db,path)
    write_json(REPORTS/"validation_report.json",validation)
    write_json(REPORTS/"performance_report.json",performance)
    docs = rows(db,"SELECT d.*,s.kind FROM document d JOIN source s ON s.id=d.source_id ORDER BY source_id")
    for doc in docs:
        meta = decode_json(doc.pop("metadata"))
        outline = decode_json(doc.pop("outline"))
        doc["outline_entries"] = len(outline)
        doc["identified_categories"] = meta.get("categories",[])
        doc["contents"] = meta.get("contents",[])
        doc["edition"] = {k:meta.get(k) for k in ("title_en","title_es","year","local_year","edition_publisher","isbn","possible_alteration","credit_notes")}
        doc["table_candidate_pages"] = meta.get("table_candidate_pages",[])
        doc["page_review"] = rows(db,"SELECT page,printed,method,text_length,confidence,image_count,flags FROM document_page WHERE source_id=?",(doc["source_id"],))
        doc["ocr_candidates"] = [p["page"] for p in doc["page_review"] if "ocr_candidate" in decode_json(p["flags"])]
        doc["ocr_processed"] = [p["page"] for p in doc["page_review"] if "ocr_reviewed" in decode_json(p["flags"])]
        doc["ocr_improved"] = [p["page"] for p in doc["page_review"] if p["method"] in {"ocr","windows-ocr"}]
        doc["expected_records"] = None
        doc["imported_by_category"] = rows(db,"""SELECT e.category,v.review,count(*) AS total FROM entity_version v
                                            JOIN entity e ON e.id=v.entity_id WHERE v.active AND v.source_id=?
                                            GROUP BY e.category,v.review""",(doc["source_id"],))
        doc["mechanical_pilots"] = count(db,"SELECT count(*) FROM mechanic_case WHERE source_id=?",(doc["source_id"],))
        doc["review"] = "pending"
    totals = {
        "manuals":sum(d["kind"]=="manual" for d in docs),
        "manual_pages":sum(d["page_count"] for d in docs if d["kind"]=="manual"),
        "external_sources_investigated":sum(s["kind"]!="manual" for s in sources),
        "external_sources_downloaded":sum(s["kind"]!="manual" and bool(s["files"]) for s in sources),
        "external_sources_imported":sum(s["kind"]!="manual" and s["imported_records"]>0 for s in sources),
        "external_dataset_records":sum(s["downloaded_records"] or 0 for s in sources),
        "local_candidate_records":sum(s["candidates"] or 0 for s in sources if s["kind"]=="manual"),
        "active_versions":count(db,"SELECT count(*) FROM entity_version WHERE active"),
        "unique_entities":sum(c["entities"] for c in cats),
        "entities_only_pending":count(db,"""SELECT count(*) FROM (SELECT entity_id FROM entity_version
                                            WHERE active GROUP BY entity_id HAVING sum(review IN('normalized','linked','contrasted','validated'))=0)"""),
        "translations":next(c["components"] for c in cats if c["category"]=="translation"),
        "aliases":count(db,"SELECT count(*) FROM label l JOIN entity_version v ON v.id=l.version_id WHERE v.active AND l.role='alias'"),
        "variants":next(c["components"] for c in cats if c["category"]=="variant"),
        "relations":next(c["components"] for c in cats if c["category"]=="relation"),
        "contrasted_records":count(db,"SELECT count(DISTINCT entity_id) FROM entity_version WHERE active AND review='contrasted'"),
        "validated_records":sum(c["validated"] for c in cats),
        "incomplete_or_pending_versions":count(db,"SELECT count(*) FROM entity_version WHERE active AND review IN('extracted','pending')"),
        "mechanics":count(db,"SELECT count(*) FROM mechanic"),
        "cases":count(db,"SELECT count(*) FROM mechanic_case"),
        "mechanics_pending":count(db,"SELECT count(*) FROM mechanic WHERE implementation='pending'"),
        "mechanics_implemented":count(db,"SELECT count(*) FROM mechanic WHERE implementation IN ('implemented','tested')"),
        "issues":len(issues),
        "discrepancies":sum(i["kind"]=="discrepancy" for i in issues),
        "duplicates":sum(i["kind"]=="duplicate" for i in issues)
    }
    write_json(REPORTS/"coverage_report.json",{"totals":totals,"documents":docs,"categories":cats})
    csv_report("catalog_counts.csv",cats,["category","label_es","manuals","external","entities","pending","validated","components"])
    for filename,kinds in {
        "duplicates_report.csv":{"duplicate","possible_duplicate"},
        "discrepancies_report.csv":{"discrepancy","snapshot_difference"},
        "missing_records.csv":{"missing_match","pending_match","untranslated","partial_translation","unresolved_reference","ocr_candidate"}
    }.items():
        csv_report(filename,(i for i in issues if i["kind"] in kinds),["source_id","kind","location","detail"])
    write_results(totals,sources,cats,docs,performance,validation)
    return totals


def decode_json(value):
    return json.loads(value)


def write_results(totals,sources,cats,docs,performance,validation):
    def cell(value):
        return "Desconocido" if value is None else str(value).replace("|","\\|").replace("\n"," ")

    def table(headers, data):
        return ["| "+" | ".join(headers)+" |", "| "+" | ".join("---" for _ in headers)+" |",
                *("| "+" | ".join(cell(v) for v in row)+" |" for row in data),""]

    totals_es = {
        "manuals":"Manuales locales", "manual_pages":"Páginas locales analizadas",
        "external_sources_investigated":"Fuentes externas investigadas", "external_sources_downloaded":"Fuentes externas descargadas",
        "external_sources_imported":"Fuentes externas con fichas incorporadas", "external_dataset_records":"Registros externos brutos procesados",
        "local_candidate_records":"Candidatos de los PDF locales", "active_versions":"Versiones activas",
        "unique_entities":"Identidades normalizadas activas", "entities_only_pending":"Identidades con revisión pendiente en todas sus versiones",
        "translations":"Entidades con etiqueta inglesa y española", "aliases":"Alias activos",
        "variants":"Variantes con vínculo explícito", "relations":"Relaciones activas",
        "contrasted_records":"Entidades con contraste documental de localizador o nombre",
        "validated_records":"Entidades con validación documental íntegra",
        "incomplete_or_pending_versions":"Versiones incompletas o pendientes",
        "mechanics":"Mecánicas catalogadas", "cases":"Casos declarativos", "mechanics_pending":"Mecánicas pendientes",
        "mechanics_implemented":"Mecánicas ejecutables implementadas", "issues":"Incidencias abiertas",
        "discrepancies":"Discrepancias de campos detectadas", "duplicates":"Duplicados internos exactos detectados"
    }
    doc_map = {s["id"]:s["title"] for s in sources}
    lines = [f"# Noctari {RELEASE} · resultados medidos","",
             "Los registros externos incluyen instantáneas y componentes solapados. Las identidades pendientes siguen sujetas a consolidación. "
             "Las coincidencias de importación cuentan versiones enlazadas a una identidad y pueden contener campos distintos.","",
             "## Totales","",*table(["Métrica","Total"],((label,totals[k]) for k,label in totals_es.items())),
             "## Fuentes","",
             *table(["Fuente","Disponibles","Descargados","Candidatos PDF","Importados","Nuevos","Coincidencias","Pendientes","Errores de lote"],
                    ((s["title"],s["available_records"],s["downloaded_records"],s["candidates"],s["imported_records"],s["new_entities"],
                      s["matching_existing"],s["pending_records"],s["errors"]) for s in sources)),
             "## Categorías","",
             *table(["Categoría","Manuales","Fuentes externas","Entidades","Pendientes","Validadas","Componentes"],
                    ((c["label_es"],c["manuals"],c["external"],c["entities"],c["pending"],c["validated"],c["components"]) for c in cats)),
             "Las columnas Manuales y Fuentes externas admiten solapamiento. Las filas de componentes cuentan relaciones, traducciones, "
             "variantes, mecánicas y las acciones de la fuente 5e Bits en sus perfiles vigentes. Se contabilizan por separado de las identidades.","",
             "## Cobertura local","",
             *table(["Manual","Páginas","OCR procesado","OCR con texto adicional","Tablas candidatas","Categorías extraídas"],
                    ((doc_map.get(d["source_id"],d["source_id"]),d["page_count"],len(d["ocr_processed"]),len(d["ocr_improved"]),
                      len(d["table_candidate_pages"]),", ".join(sorted({c["category"] for c in d["imported_by_category"]})))
                     for d in docs if d["kind"]=="manual")),
             "El informe JSON de cobertura incluye índice, metadatos de edición, recuento por categoría y revisión, y una fila por página. "
             "Los totales esperados requieren inventarios independientes. Los intervalos impresos de PDF retocados son provisionales.","",
             "## SQLite y rendimiento","",
             f"SQLite {performance['sqlite']} · Python {performance['python']} · {performance['platform']}. "
             f"{performance['bytes']:,} bytes, {performance['tables']} tablas y {performance['indices']} índices. "
             f"Integridad técnica {'correcta' if validation['ok'] else 'con errores'}. "
             f"Las latencias se midieron con {performance['repetitions']} repeticiones por consulta y caché de la conexión caliente.","",
             *table(["Consulta","Filas","Mediana (ms)","P95 (ms)"],
                    ((key,p["rows"],p["median_ms"],p["p95_ms"]) for key,p in performance["queries"].items()))]
    tests_path = REPORTS / "test_report.json"
    if tests_path.exists():
        tests = json.loads(tests_path.read_text(encoding="utf-8"))
        lines += ["## Pruebas","",f"{tests['passed']} superadas, {tests['failed']} fallidas, {tests['skipped']} omitidas.",""]
    (REPORTS/"RESULTADOS_LOCALES.md").write_text("\n".join(lines),encoding="utf-8")
