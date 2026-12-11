import hashlib
import json
from collections import Counter

from checks.eligibility import audit_profiles
from checks.regression import title
from core.model import Check, Outcome, records


SPELLS = {
    114: ("Invocar feérico",),115: ("Invocar infernal",),
    116: ("Invocar muerto viviente","Látigo mental de Tasha"),
    117: ("Mortaja espiritual",),118: ("Sueño del velo azul",),
}
PRIORITY = ("Dragón rojo joven","Ghast","Ariete","Inquisidor drow",
            "Gigante de piedra caminante de sueños","Aboleth","Charlatán")
DROW_EDITORIAL = {
    "document": "MPMM en español, página física 104 / impresa 103",
    "printed_and_ocr": {"score":11,"modifier":1},
    "diagnosis": "printed_editorial_conflict",
    "rules_2014": {"modifier_for_score_11":0,
                   "source":"https://www.dndbeyond.com/sources/dnd/basic-rules-2014/using-ability-scores"},
    "english_digital_correction": {
        "score":12,"modifier":1,"english_page":102,"reported":"2022-05-18",
        "status":"La adaptación inglesa anuncia la corrección y la atribuye a Wizards of the Coast.",
        "source":"https://www.fantasygrounds.com/forums/printthread.php?page=5&pp=40&t=72042",
    },
    "spanish_edition_applicability": "unverified",
    "approved_resolution": None,
}


def spells(ctx):
    rows = records(ctx.main, """SELECT name,physical,printed,bbox,digest,fields,id,ordinal
        FROM pdf_review_candidate_page WHERE revision_id=? AND source_id='tce' AND category='spell'
        AND physical BETWEEN 114 AND 118 ORDER BY physical,ordinal""",(ctx.revision,))
    actual = {}
    for physical in SPELLS:
        actual[physical] = [row["name"] for row in rows if row["physical"]==physical]
    matches = [row for row in rows if title(row["name"])==title("Látigo mental de Tasha")]
    expected = {"level":2,"school":"enchantment","casting_time":"1 acción","range":"90 pies",
                "components":"V","duration":"1 asalto"}
    row = matches[0] if len(matches)==1 else {}
    fields = json.loads(row.get("fields","{}"))
    observed = {key:fields.get(key) for key in expected}
    evidence = records(ctx.main,"""SELECT DISTINCT path,physical,printed,bbox,digest
               FROM pdf_review_evidence WHERE revision_id=? AND candidate_id=? AND path IN
               ('level','school','casting_time','range','components','duration','paragraphs','higher_levels')
               ORDER BY physical,path,ordinal""",(ctx.revision,row.get("id")))
    pages = sorted({entry["physical"] for entry in evidence})
    inventory = {page:tuple(title(n) for n in names) for page,names in actual.items()}
    wanted = {page:tuple(title(n) for n in names) for page,names in SPELLS.items()}
    ok = inventory==wanted and observed==expected and pages==[116] and "higher_levels" in fields
    return Outcome("PASS" if ok else "FAIL",
                   {"inventory":actual,"inventory_expected":SPELLS,"expected":expected,"observed":observed,
                    "evidence_pages":pages,"candidate_id":row.get("id"),"locators":evidence},
                   "" if ok else "Hay discrepancias de inventario, cabecera o límites documentales.")


def drow(ctx):
    row = ctx.main.execute("""SELECT id,physical,printed,digest,status,fields FROM pdf_review_candidate_page
                 WHERE revision_id=? AND source_id='mpmm' AND physical=104 AND category='creature'""",
                           (ctx.revision,)).fetchone()
    if row is None:
        return Outcome("FAIL",None,"El perfil del Inquisidor drow no consta en el ejemplar.")
    fields = json.loads(row["fields"])
    issues = records(ctx.main,"""SELECT severity,code,field,status FROM pdf_review_issue WHERE revision_id=?
                                  AND candidate_id=? AND status='open' AND severity='critical'""",
                     (ctx.revision,row["id"]))
    locators = records(ctx.main,"""SELECT path,physical,printed,digest,bbox FROM pdf_review_evidence
                  WHERE revision_id=? AND candidate_id=? AND path IN ('abilities.strength','challenge_rating','xp')
                  ORDER BY path,sequence""",(ctx.revision,row["id"]))
    observed = {"strength":fields.get("abilities.strength"),"challenge":fields.get("challenge_rating"),
                "xp":fields.get("xp"),"status":row["status"],"critical_fields":[issue["field"] for issue in issues]}
    expected = {"strength":{"score":11,"modifier":1},"challenge":14,"xp":11500,
                "status":"blocked","critical_fields":["abilities.strength"]}
    return Outcome("PASS" if observed==expected else "FAIL",{"observed":observed,"expected":expected,"locators":locators,
                   "editorial_assessment":DROW_EDITORIAL},
                   "El cotejo confirma la contradicción impresa. La aplicabilidad de la corrección inglesa a esta edición "
                   "y la resolución del propietario siguen pendientes."
                   if observed==expected else "Cambió la evidencia documental o el estado del bloqueo.")


def segments(ctx):
    groups = []
    for physical,name,owner,end in ((130,"Tipo de actuación","Animador",10),(133,"Especialidad","Criminal",8)):
        rows = records(ctx.main, """SELECT id,printed,digest,bbox,fields,provenance FROM pdf_review_candidate_page
            WHERE revision_id=? AND source_id='phb' AND physical=? AND category='table' AND name=? ORDER BY ordinal""",
            (ctx.revision,physical,name))
        segments = []
        for row in rows:
            data,provenance = json.loads(row["fields"]),json.loads(row["provenance"])
            cells = records(ctx.main, """SELECT row_no,column_no,status,raw,value,bbox FROM pdf_review_cell
                                         WHERE revision_id=? AND candidate_id=? ORDER BY row_no,column_no""",
                            (ctx.revision,row["id"]))
            rolls = [json.loads(cell["value"]) for cell in cells if cell["column_no"]==0 and cell["value"]]
            body_rows = {cell["row_no"] for cell in cells if cell["column_no"]==1 and cell["row_no"]>=data["header_rows"]
                         and cell["value"]}
            segments.append({"id":row["id"],"printed":row["printed"],"digest":row["digest"],
                             "header_bbox":row["bbox"],"bounds":data["table_bounds"],"rows":data["row_count"],
                             "columns":data["column_count"],"owner":data.get("documentary_owner"),
                             "owner_ordinal":provenance.get("owner_ordinal"),"entries":len(body_rows),
                             "rolls":[n for n in rolls if type(n) is int],
                             "content_sha256":hashlib.sha256(json.dumps(cells,sort_keys=True).encode()).hexdigest()})
        segments.sort(key=lambda s:s["bounds"][0])
        plotted = [n for s in segments for n in s["rolls"]]
        ok = (len(segments)==2 and len({s["digest"] for s in segments})==1 and segments[0]["bounds"][2]<=segments[1]["bounds"][0]
              and len({s["content_sha256"] for s in segments})==2 and plotted==list(range(1,end+1))
              and all(title(s["owner"] or "")==title(owner) and s["columns"]==2
                      and s["owner_ordinal"] is not None and s["entries"]==len(s["rolls"]) for s in segments))
        groups.append({"name":name,"source_id":"phb","physical":physical,"segments":segments,
                       "expected_rolls":list(range(1,end+1)),"legitimate":ok})
    return Outcome("PASS" if all(row["legitimate"] for row in groups) else "FAIL",groups,
                   "Los segmentos legítimos conservan coordenadas, filas y procedencia independientes."
                   if all(row["legitimate"] for row in groups) else "Existe un solapamiento o una discrepancia de contenido.")


def high_diagnostics(ctx, results):
    quality = next(row["actual"] for row in results if row["id"]=="CLOSE-004")
    if quality is None:
        return Outcome("SKIPPED",None,"La puerta de calidad quedó fuera del alcance.")
    issues = [i for row in quality["profiles"] for i in row["severe_issues"] if i["severity"]=="high"]
    priority = []
    for row in quality["profiles"]:
        if title(row["name"]) not in {title(name) for name in PRIORITY}:
            continue
        priority.append({key:row[key] for key in ("name","source_id","physical","category","bbox","incorporation",
                                                 "critical_fields_missing","severe_issues","dependencies")})
    return Outcome("EXECUTED",{"by_code":dict(Counter(i["code"] for i in issues)),"priority":priority},
                   "Los hallazgos altos afectan la completitud o fiabilidad. Los perfiles permanecen en staging.")


def checks(ctx, results):
    for check_id,label,goal,func in (
        ("CLOSE-001","Inventario continuo de conjuros en TCE 114–118","Rótulos, cabecera y evidencia del Látigo",spells),
        ("CLOSE-002","Fuerza impresa y Desafío del Inquisidor drow","Desafío 14 y Fuerza 11/+1 con bloqueo",drow),
        ("CLOSE-003","Identidad de los segmentos horizontales en PHB","Dos segmentos contiguos y sin duplicados",segments),
        ("CLOSE-004","Puerta de calidad por perfil, campo y dependencia","Cero incorporaciones que incumplan los requisitos",audit_profiles),
    ):
        yield Check(check_id,label,"Cierre", "high" if check_id=="CLOSE-003" else "critical",goal,
                    "Revisión publicada, localizadores y criterios conservados",
                    lambda func=func:func(ctx) if not ctx.document_filter else Outcome("SKIPPED",None,"El cierre exige alcance completo."))
    yield Check("CLOSE-005","Impacto de las incidencias altas y perfiles prioritarios","Cierre","informative",
                "Inventario de impactos y dependencias","Incidencias abiertas y puerta de calidad",
                lambda:high_diagnostics(ctx,results))
