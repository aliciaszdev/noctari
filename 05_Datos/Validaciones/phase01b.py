"""Reproduce the phase comparison, retaining evidence and all unknowns."""
import json
import time
from collections import Counter, defaultdict
from contextlib import closing

from common import REPORTS, connect, decode, normalized, write_json
from reports import QUERIES, benchmark, count, rows, validate

MANUALS = ("phb","dmg","mm","mpmm","xge","tce")
STATS = ("strength","dexterity","constitution","intelligence","wisdom","charisma")
COMPLETE = "completo"
INCOMPLETE = "incompleto"
UNKNOWN = "desconocido"
NOT_APPLICABLE = "no_aplica"


def json_table(db,table):
    return bool(db.execute("SELECT 1 FROM sqlite_schema WHERE name=?",(table,)).fetchone())


def profile_status(db):
    by_id = defaultdict(list)
    actions = defaultdict(set)
    for r in rows(db,"SELECT a.version_id,a.phase FROM action a JOIN entity_version v ON v.id=a.version_id WHERE v.active"):
        actions[r["version_id"]].add(r["phase"])
    sql = """SELECT e.id,e.name_es,e.name_en,v.id AS version_id,v.source_id,v.payload,c.*
        FROM current_entity e JOIN entity_version v ON v.entity_id=e.id AND v.active
        LEFT JOIN creature c ON c.version_id=v.id WHERE e.category='creature' ORDER BY e.id,v.id"""
    for r in rows(db,sql):
        body = json.loads(r.pop("payload"))
        parsed = json.loads(r.pop("profile") or "{}")
        status = {}
        scores = parsed.get("ability_scores",parsed)
        if not isinstance(scores,dict):
            scores = {}
        status["characteristics"] = (COMPLETE if all(isinstance(scores.get(k),int) for k in STATS)
                                     else INCOMPLETE if any(k in scores for k in STATS) else UNKNOWN)
        for field in ("armor_class","hp","hit_dice","cr","xp","size","creature_type","alignment"):
            status[field] = COMPLETE if r.get(field) not in (None,"") else UNKNOWN
        source_fields = {
            "movement":("speed","speed_text","speed_all"),"senses":("senses","senses_text","passive_perception"),
            "languages":("languages",),"saving_throws":("saving_throws","saving_throws_text","proficiencies"),
            "skills":("skill_bonuses","skills_text","proficiencies"),
        }
        for k,options in source_fields.items():
            status[k] = field_state(parsed,*options)
        defenses = parsed.get("resistances_and_immunities")
        defenses = defenses if isinstance(defenses,dict) else parsed
        for key in ("damage_vulnerabilities","damage_resistances","damage_immunities","condition_immunities"):
            status[key] = field_state(defenses,key,key+"_text")
        components = {"traits":("trait","traits","special_abilities"),"actions":("action","actions"),
                      "bonus_actions":("bonus_action","bonus_actions"),"reactions":("reaction","reactions"),
                      "legendary_actions":("legendary_action","legendary_actions"),
                      "lair_actions":("lair_action","lair_actions"),"regional_effects":("regional_effect","regional_effects")}
        for k,(phase,*keys) in components.items():
            state = field_state(body,*keys)
            # An Open5e actions array can contain several phases. Trust an explicit phase row,
            # and do not infer absent phases from a possibly incomplete external model.
            if phase in actions[r["version_id"]]:
                state = INCOMPLETE if body.get("extraction_limits") else COMPLETE
            status[k] = state
        description = compact_activity(body)
        status["spells"] = (COMPLETE if isinstance(body.get("spellcasting"),list) and body["spellcasting"]
                            else INCOMPLETE if any(k in description for k in ("spellcasting","lanzamiento de conjuros","innate spellcasting"))
                            else field_state(body,"spellcasting"))
        status["resources"] = (INCOMPLETE if any(k in description for k in ("recarga","recharge","legendary resistance","resistencia legendaria"))
                               else field_state(body,"resources"))
        status["special_capabilities"] = (INCOMPLETE if status["traits"]==INCOMPLETE else
                                           field_state(body,"traits","special_abilities"))
        core_keys = ("characteristics","armor_class","hp","hit_dice","cr","size","creature_type","movement","senses")
        served = sum(status[k]==COMPLETE for k in core_keys)
        complete = all(v in {COMPLETE,NOT_APPLICABLE} for v in status.values())
        r.update(fields=status,full=complete,basic=served==len(core_keys),core_covered=served)
        by_id[r["id"]].append(r)
    result = []
    for identity,profiles in by_id.items():
        best = max(profiles,key=lambda v:(v["full"],v["core_covered"],
                   sum(s in {COMPLETE,NOT_APPLICABLE} for s in v["fields"].values()),
                   v["source_id"] in {"bits","open5e"},-v["version_id"]))
        result.append({k:best[k] for k in ("id","name_es","name_en","version_id","source_id","fields","full","basic","core_covered")})
    return result


def compact_activity(body):
    return normalized(json.dumps({k:v for k,v in body.items() if k in
        {"actions","special_abilities","traits","legendary_actions","bonus_actions","reactions"}},ensure_ascii=False))


def field_state(payload,*options):
    present = [payload[k] for k in options if k in payload]
    if any(v not in (None,"","—","-",[],{}) for v in present):
        return COMPLETE
    if any(v in ([],{},"—","-") for v in present):
        return NOT_APPLICABLE
    return UNKNOWN


def spell_summary(db):
    header = set()
    full = set()
    for row in rows(db,"""SELECT v.entity_id,v.source_id,v.payload,p.level,p.school,p.casting_time,
                   p.range_text,p.duration,p.components FROM spell p JOIN entity_version v ON v.id=p.version_id
                   WHERE v.active"""):
        if not all(row[key] not in {None,"","null"} for key in ("school","casting_time","range_text","duration","components")):
            continue
        header.add(row["entity_id"])
        payload = json.loads(row["payload"])
        if payload.get("desc") and row["source_id"] in {"bits","open5e","magical20"}:
            full.add(row["entity_id"])
    return {"headers":len(header),"structured_with_description":len(full)}


def metrics(db):
    counts = {r["category"]:r["n"] for r in rows(db,"""SELECT c.id AS category,count(e.id) AS n
                    FROM category c LEFT JOIN current_entity e ON e.category=c.id GROUP BY c.id""")}
    profiles = profile_status(db)
    phases = {r["phase"]:r["n"] for r in rows(db,"""SELECT phase,count(*) AS n FROM action a
                 JOIN entity_version v ON v.id=a.version_id WHERE v.active GROUP BY phase""")}
    progression = rows(db,"""SELECT class_id,v.source_id,count(DISTINCT p.level) AS levels
                  FROM progression p JOIN entity_version v ON v.id=p.version_id
                  WHERE v.active AND p.subclass_id IS NULL GROUP BY class_id,v.source_id""")
    spells = spell_summary(db)
    data = {
        "identities":count(db,"SELECT count(*) FROM current_entity"),
        "versions":count(db,"SELECT count(*) FROM entity_version WHERE active"),
        "bilingual":count(db,"SELECT count(*) FROM current_entity WHERE name_es IS NOT NULL AND name_en IS NOT NULL"),
        "relationships":count(db,"SELECT count(*) FROM relation r JOIN entity_version v ON v.id=r.version_id WHERE v.active"),
        "issues":count(db,"SELECT count(*) FROM issue WHERE active"),
        "issue_resolutions":count(db,"SELECT count(*) FROM issue_resolution") if json_table(db,"issue_resolution") else 0,
        "mechanics":count(db,"SELECT count(*) FROM mechanic"),
        "cases":count(db,"SELECT count(*) FROM mechanic_case"),
        "validated":count(db,"SELECT count(DISTINCT entity_id) FROM entity_version WHERE active AND review='validated'"),
        "profile_core":sum(p["basic"] for p in profiles),"profile_full":sum(p["full"] for p in profiles),
        "spell_headers":spells["headers"],"spell_complete":spells["structured_with_description"],
        "progressions_20":len({p["class_id"] for p in progression if p["levels"]==20}),
        "actions_all":sum(phases.values()),"traits_all":phases.get("trait",0),
        "manuals":count(db,"SELECT count(*) FROM document WHERE source_id IN ('phb','dmg','mm','mpmm','tce','xge')"),
        "external_base":count(db,"""SELECT sum(i.read_count) FROM import_run i JOIN source s ON s.id=i.source_id
            WHERE s.kind='dataset' AND i.id IN (SELECT max(id) FROM import_run WHERE status='complete'
              AND source_id IN ('bits','bits-archive','magical20','open5e','open5e-data') GROUP BY source_id)""")
    }
    return data,counts,profiles,phases,progression


def performance(db,path):
    warm = benchmark(db,path)
    for key,(sql,params) in QUERIES.items():
        with closing(connect(path,readonly=True)) as cold:
            tick = time.perf_counter_ns()
            cold.execute(sql,params).fetchall()
            warm["queries"][key]["new_connection_ms"] = round((time.perf_counter_ns()-tick)/1e6,4)
    return warm


def phase_report(db,path,baseline):
    with closing(connect(baseline,readonly=True)) as prior:
        before,prior_cat,_,prior_phases,prior_progression = metrics(prior)
        old_times = performance(prior,baseline)
    after,cats,profiles,phases,progression = metrics(db)
    summaries = rows(db,"""SELECT source_id,model,disposition,count(*) AS total FROM source_review
                          GROUP BY source_id,model,disposition ORDER BY source_id,model,disposition""")
    evidence = rows(db,"""SELECT source_id,file,external_key,model,disposition,entity_id,parent_key,rationale,digest
                         FROM source_review ORDER BY source_id,file,external_key""")
    coverage = rows(db,"""SELECT source_id,category,chapter,method,count(*) AS inventoried,
                       sum(json_array_length(matches)>0) AS located
                       FROM manual_inventory GROUP BY source_id,category,chapter,method
                       ORDER BY source_id,chapter,category""")
    actual = rows(db,"""SELECT v.source_id,e.category,count(*) AS versions,count(DISTINCT e.id) AS identities,
        sum(v.external_id LIKE '01b:%') AS extra_versions FROM entity_version v JOIN entity e ON e.id=v.entity_id
        WHERE v.active AND v.source_id IN ('phb','dmg','mm','mpmm','xge','tce') GROUP BY v.source_id,e.category""")
    locator_rows = rows(db,"SELECT * FROM manual_inventory ORDER BY source_id,page,category,title")
    body = defaultdict(set)
    for r in rows(db,"""SELECT source_id,entity_id,external_id,payload FROM entity_version
        WHERE active AND source_id IN ('phb','dmg','mm','mpmm','xge','tce')"""):
        payload = json.loads(r["payload"])
        if any(key in payload for key in ("local_excerpt","hit_points","level","price_text","list_locator",
                                          "rarity_and_type","rarity_es","die","table_row")):
            body[r["source_id"],r["entity_id"]].add(r["external_id"])
    for entry in locator_rows:
        entry["matches"] = json.loads(entry["matches"])
        extraction_refs = [ref for eid in entry["matches"] for ref in body[entry["source_id"],eid]]
        entry["extraction_refs"] = sorted(set(extraction_refs))
        entry["state"] = ("normalizado" if extraction_refs else "localizado" if entry["matches"] else "pendiente")
    missing = rows(db,"""SELECT id,category,name_es,name_en,CASE WHEN name_es IS NULL THEN 'es' ELSE 'en' END AS missing
        FROM current_entity WHERE name_es IS NULL OR name_en IS NULL ORDER BY
        CASE category WHEN 'spell' THEN 0 WHEN 'creature' THEN 1 WHEN 'class' THEN 2 WHEN 'subclass' THEN 3
          WHEN 'race' THEN 4 WHEN 'feat' THEN 5 WHEN 'background' THEN 6 WHEN 'magic_item' THEN 7 ELSE 8 END,id""")
    label_sources = rows(db,"""SELECT l.lang,s.authority,v.source_id,count(DISTINCT l.entity_id) AS identities
        FROM label l JOIN entity_version v ON v.id=l.version_id JOIN source s ON s.id=v.source_id
        WHERE v.active AND l.role='name' GROUP BY l.lang,s.authority,v.source_id ORDER BY l.lang,v.source_id""")
    issues = rows(db,"""SELECT kind,count(*) AS total FROM issue WHERE active GROUP BY kind ORDER BY total DESC""")
    resolved = rows(db,"""SELECT i.kind,i.source_id,i.location,r.reason,r.file,r.external_key FROM issue_resolution r
                          JOIN issue i ON i.id=r.issue_id ORDER BY i.source_id,i.kind,i.location""")
    new_times = performance(db,path)
    payload = {"before":before,"after":after,"category_before":prior_cat,"category_after":cats,
               "actions_before":prior_phases,"actions_after":phases,"progressions_before":prior_progression,
               "progressions":progression,"recovery":summaries,"manual_inventory":coverage,
               "manual_extraction":actual,"active_issues":issues,"resolved_incidents":resolved,"benchmark_before":old_times,
               "manual_inventory_status":dict(Counter(r["state"] for r in locator_rows)),
               "benchmark_after":new_times,"validation":validate(db)}
    for name,value in [
        ("phase01b_comparison.json",payload),("phase01b_creatures.json",profiles),
        ("phase01b_source_disposition.json",evidence),("phase01b_translation_missing.json",missing),
        ("phase01b_translation_sources.json",label_sources),("phase01b_manual_inventory.json",locator_rows),
        ("phase01b_issues.json",rows(db,"""SELECT source_id,kind,location,detail,active,
            CASE kind WHEN 'ocr_candidate' THEN 'ocr' WHEN 'untranslated' THEN 'traduccion'
                 WHEN 'partial_translation' THEN 'traduccion' WHEN 'missing_match' THEN 'correspondencia'
                 WHEN 'pending_match' THEN 'correspondencia' WHEN 'possible_duplicate' THEN 'duplicado_potencial'
                 WHEN 'unresolved_reference' THEN 'referencia' WHEN 'snapshot_difference' THEN 'version_historica'
                 WHEN 'discrepancy' THEN 'discrepancia' ELSE 'revision' END AS review_category
                 FROM issue ORDER BY source_id,kind,location"""))
    ]:
        write_json(REPORTS/name,value)
    phase_markdown(payload)
    return {"before":before,"after":after,"source_rows":len(evidence),"inventory_rows":sum(r["inventoried"] for r in coverage)}


def table(headers,data):
    def row(values):
        return "| "+" | ".join(str(v).replace("|","\\|") for v in values)+" |"
    return [row(headers),row(["---"]*len(headers)),*(row(values) for values in data),""]


def phase_markdown(report):
    titles = {"identities":"Identidades activas","versions":"Versiones activas","bilingual":"Identidades bilingües",
              "relationships":"Relaciones","issues":"Incidencias activas","issue_resolutions":"Incidencias cerradas con evidencia",
              "mechanics":"Mecánicas",
              "cases":"Casos declarativos","validated":"Validación documental íntegra",
              "profile_core":"Criaturas con núcleo estadístico completo",
              "profile_full":"Criaturas con todos los campos evaluables resueltos",
              "spell_headers":"Conjuros con cabecera normalizada","spell_complete":"Conjuros con cabecera y descripción abierta",
              "progressions_20":"Clases con niveles 1–20 en una fuente","actions_all":"Filas de acción o rasgo activas",
              "traits_all":"Filas de rasgo de criatura activas","manuals":"Manuales locales",
              "external_base":"Registros del conjunto externo inicial"}
    before,after = report["before"],report["after"]
    a,b = report["category_before"],report["category_after"]
    group = defaultdict(Counter)
    for row in report["recovery"]:
        group[row["source_id"]][row["disposition"]]+=row["total"]
    dispositions = sorted({d for counts in group.values() for d in counts})
    lines = ["# Noctari · comparación de fase 01B","",
             "Los resultados proceden de una copia de la base anterior y de la base activa. Las acciones se cuentan por versión. "
             "La completitud técnica comprueba campos disponibles dentro de una sola versión de criatura.","",
             "## Totales","",*table(["Métrica","Antes","Después","Incremento"],
             ((label,before[key],after[key],after[key]-before[key]) for key,label in titles.items())),
             "## Categorías","",*table(["Categoría","Antes","Después","Incremento","Esperados","Pendientes"],
             ((cat,a.get(cat,0),b.get(cat,0),b.get(cat,0)-a.get(cat,0),"Desconocido","Desconocido")
              for cat in sorted(a.keys()|b.keys()))),
             "## Destino de filas externas","",*table(["Fuente","Filas",*dispositions],
             ((sid,sum(c.values()),*(c[d] for d in dispositions)) for sid,c in sorted(group.items()))),
             "## Inventarios documentales","",
             "Un índice editorial puede contener familias, referencias cruzadas y títulos con errores OCR. "
             "Los tokens de la lista de conjuros del Manual del Jugador son un inventario de localización parcial. "
             "Los totales esperados por manual siguen siendo desconocidos donde no hay un catálogo independiente verificable.",""]
    local = defaultdict(Counter)
    for row in report["manual_inventory"]:
        local[row["source_id"]]["inventoried"]+=row["inventoried"]
        local[row["source_id"]]["located"]+=row["located"]
    lines += table(["Manual","Entradas de índice","Correspondencias de índice","Versiones de extracción adicionales"],
                   ((sid,counts["inventoried"],counts["located"],
                     sum(r["extra_versions"] for r in report["manual_extraction"] if r["source_id"]==sid))
                    for sid,counts in sorted(local.items())))
    warm_before,warm_after = report["benchmark_before"],report["benchmark_after"]
    lines += ["## Rendimiento","",
              f"La base pasa de {warm_before['bytes']} a {warm_after['bytes']} bytes. "
              "La prueba de primera consulta abre una conexión SQLite nueva por operación. La caché del sistema operativo no se purgó.","",
              *table(["Consulta","Mediana antes (ms)","Mediana después (ms)","Primera antes (ms)","Primera después (ms)"],
                     ((key,warm_before["queries"][key]["median_ms"],value["median_ms"],
                       warm_before["queries"][key]["new_connection_ms"],value["new_connection_ms"])
                      for key,value in warm_after["queries"].items())), "## Pruebas",""]
    test = REPORTS/"test_report.json"
    if test.exists():
        results = decode(test)
        lines += [f"{results['passed']} superadas, {results['failed']} fallidas, {results['skipped']} omitidas.",""]
    (REPORTS/"COMPARATIVA_01B.md").write_text("\n".join(lines),encoding="utf-8")
