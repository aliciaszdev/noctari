import json
from collections import Counter

from core.model import DATA, Check, Outcome, read_json, records


def metrics(db, revision):
    q = {
        "candidates": "SELECT count(*) FROM pdf_review_candidate WHERE revision_id=?",
        "blocked": "SELECT count(*) FROM pdf_review_candidate WHERE revision_id=? AND status='blocked'",
        "evidence": "SELECT count(*) FROM pdf_review_field WHERE revision_id=?",
        "tables": "SELECT count(*) FROM pdf_review_candidate WHERE revision_id=? AND category='table'",
        "cells": "SELECT count(*) FROM pdf_review_cell WHERE revision_id=?",
        "pages": "SELECT count(*) FROM pdf_review_page WHERE revision_id=?",
        "critical": "SELECT count(*) FROM pdf_review_issue WHERE revision_id=? AND severity='critical' AND status='open'",
    }
    return {key: db.execute(sql,(revision,)).fetchone()[0] for key,sql in q.items()} | {
        "cell_states": dict(db.execute("""SELECT status,count(*) FROM pdf_review_cell WHERE revision_id=?
                                         GROUP BY status ORDER BY status""",(revision,))),
        "candidate_categories": dict(db.execute("""SELECT category,count(*) FROM pdf_review_candidate WHERE revision_id=?
                                                  GROUP BY category ORDER BY category""",(revision,))),
    }


def compare(ctx):
    parent = ctx.config["previous_revision"] if ctx.closure else ctx.policy["01c2b"]["parent_revision"]
    before, after = metrics(ctx.main,parent), metrics(ctx.main,ctx.revision)
    return Outcome("EXECUTED", {"parent":parent,"current":ctx.revision,"before":before,"after":after,
                                "delta":{key:after[key]-val for key,val in before.items() if isinstance(val,int)}})


def page_accounting(ctx):
    return Outcome("EXECUTED", records(ctx.main, """SELECT revision_id,source_id,count(*) AS illustration_or_scan,
            sum(json_extract(geometry,'$.native_chars')=0) AS no_native_text,
            sum(json_extract(geometry,'$.native_chars')>0) AS sparse_native_text,count(*)-sum(previous_flags='[]') AS historically_signalled
            FROM pdf_review_page WHERE revision_id IN (?,?) AND classification='illustration_or_scan_pending'
            GROUP BY revision_id,source_id ORDER BY revision_id,source_id""",
            (ctx.policy["01c2b"]["parent_revision"],ctx.revision)),
            "La cifra de 49 exige cero caracteres nativos. La de 61 también incluye páginas con texto escaso.")


def critical_transitions(ctx):
    parent = ctx.policy["01c2b"]["parent_revision"]
    rows = records(ctx.main, """SELECT i.id AS issue_id,c.id AS candidate_id,c.source_id,p.physical,p.printed,c.category,c.name,
              i.code,i.field,i.value AS previous_value,c.bbox,a.status AS current_status,
              json_extract(a.fields,'$."'||i.field||'"') AS current_value,
              EXISTS(SELECT 1 FROM pdf_review_issue n WHERE n.revision_id=? AND n.candidate_id=c.id AND n.code=i.code
                     AND n.field=i.field AND n.severity='critical' AND n.status='open') AS persists
        FROM pdf_review_issue i JOIN pdf_review_candidate_page c ON (c.revision_id,c.id)=(i.revision_id,i.candidate_id)
        JOIN pdf_review_page p ON (p.revision_id,p.page_id)=(i.revision_id,i.page_id)
        LEFT JOIN pdf_review_candidate a ON (a.revision_id,a.id)=(?,c.id)
        WHERE i.revision_id=? AND i.severity='critical' AND i.status='open'
        ORDER BY c.source_id,p.physical,c.id,i.code""",(ctx.revision,ctx.revision,parent))
    for row in rows:
        if row["code"]=="ability_modifier_inconsistent":
            evidence = ctx.main.execute("""SELECT e.bbox FROM pdf_review_evidence e WHERE e.revision_id=? AND
                  e.candidate_id=? AND e.path=? ORDER BY e.sequence LIMIT 1""",(parent,row["candidate_id"],row["field"])).fetchone()
            if evidence:
                row["bbox"] = evidence[0]
        row["previous_value"] = json.loads(row["previous_value"])
        row["transition"] = "permanece abierta" if row["persists"] else (
            "sin candidato equivalente" if row["current_status"] is None else "control corregido")
    outstanding = sum(r["transition"]!="control corregido" for r in rows)
    return Outcome("FAIL" if outstanding else "PASS",
                   {"historical":len(rows),"remaining":outstanding,"rows":rows},
                   "La Fuerza 11 con +1 se observa en el ejemplar. La contradicción sigue bloqueada hasta cotejar una errata autorizada."
                   if outstanding else "")


def cache_trace(ctx):
    prefix = "phase01c2b_final" if ctx.closure else "phase01c2b"
    report = read_json(DATA/"Informes"/f"{prefix}_publication.json")
    folder = DATA/"Informes/Privados"/("01c2b_final_cache" if ctx.closure else "01c2b_cache")
    iterations = []
    for file in sorted(folder.glob("iteration-*.json")):
        value = read_json(file)
        before,after = value["recipes_before"],value["recipes_after"]
        changed = sorted(key for key in after if before.get(key)!=after[key])
        selected = value["selected"]
        iterations.append({"run":value["performance"]["run"],"selected":selected,"changed":changed,
                           "untouched":sorted(key for key in before if key not in selected and before[key]==after[key]),
                           "before":before,"after":after,"seconds":value["performance"]["seconds"],
                           "peak_bytes":value["performance"]["process_peak_bytes"],
                           "geometry_hits":{key:b["cached_pages"] for key,b in value["performance"]["documents"].items()}})
    selective = [row for row in iterations if row["changed"] and row["untouched"]]
    compatible = all(set(row["changed"]).issubset(row["selected"]) for row in iterations)
    executed_for_revision = report["revision"]==ctx.revision
    status = "PASS" if selective and compatible and executed_for_revision else "MANUAL_REVIEW"
    return Outcome(status, {"iterations":iterations,"reported_revision":report["revision"]},
                   "" if status=="PASS" else "La traza local no demuestra la invalidación selectiva de esta revisión.")


def silent(results):
    rows = []
    for result in results:
        row = result["actual"]
        if result["id"].startswith("01C2B-REG-I") and result["status"]=="FAIL" and row:
            incorrect = [field["field"] for field in row["after"]["fields"]
                         if not field["passed"] and field["field"] in ("armor_class","level","hit_points","damage")]
            if (not row["expected_present"] and row["after"]["found"] or
                incorrect and row["after"]["status"] in ("extracted","eligible","contrasted")):
                rows.append({"check":result["id"],"candidate":row["name"],"fields":incorrect,
                             "candidate_id":row["after"]["candidate_id"],"status":row["after"]["status"]})
    return Outcome("FAIL" if rows else "PASS",rows,
                   "La muestra contiene un dato crítico incorrecto en un candidato sin señal o un falso positivo." if rows else "")


def cells_accounting(ctx):
    base = ctx.policy["01c2b"]["parent_revision"]
    query = """SELECT c.name,c.source_id,p.physical,t.row_no,t.column_no,t.status,t.raw,t.value,t.bbox
        FROM pdf_review_cell t JOIN pdf_review_candidate_page c ON (c.revision_id,c.id)=(t.revision_id,t.candidate_id)
        JOIN pdf_review_page p ON (p.revision_id,p.page_id)=(t.revision_id,t.page_id)
        WHERE t.revision_id=? ORDER BY c.source_id,p.physical,c.name,t.row_no,t.column_no"""
    after = records(ctx.main,query,(ctx.revision,))
    pending = [row for row in records(ctx.main,query,(base,)) if row["status"]=="pending_review"]
    by_place = {}
    for row in after:
        key = (row["source_id"],row["physical"],row["name"],row["column_no"])
        by_place.setdefault(key,[]).append(row)
    comparisons = []
    for row in pending:
        key = (row["source_id"],row["physical"],row["name"],row["column_no"])
        bound = json.loads(row["bbox"])
        y = (bound[1]+bound[3])/2
        near = []
        for candidate in by_place.get(key,[]):
            rect = json.loads(candidate["bbox"])
            if rect[1]-2<=y<=rect[3]+2 and max(bound[0],rect[0])<min(bound[2],rect[2]):
                near.append(candidate)
        current = min(near,key=lambda value:abs(json.loads(value["bbox"])[1]-bound[1]),default=None)
        state = current["status"] if current else "continuation_or_header_requires_crosscheck"
        comparisons.append({"before":row,"after":current,"classification":state})
    statuses = dict(Counter(row["classification"] for row in comparisons))
    needs_review = sum(statuses.get(key,0) for key in ("pending_review","unreadable","continuation_or_header_requires_crosscheck"))
    return Outcome("MANUAL_REVIEW" if needs_review else "PASS",
                   {"historical_pending":len(pending),"classifications":statuses,"rows":comparisons},
                   f"{needs_review} coordenadas antiguas requieren reconciliar la retícula anterior con la nueva." if needs_review else "")


def checks(ctx, results):
    yield Check("B-CMP-001","Cambios medidos desde 01C.2A","Documentos","informative","Comparación antes y después",
                "Métricas de ambas revisiones",lambda: compare(ctx))
    yield Check("B-CMP-002","Páginas sin texto y páginas con texto escaso","Documentos","informative",
                "Recuentos según la capa nativa","Geometría por revisión y manual",lambda: page_accounting(ctx))
    yield Check("B-CMP-003","Trazabilidad de las 25 críticas iniciales","Semántica","critical",
                "Cada crítica resuelta con el candidato y sus valores conservados","Cruce de revisiones por identificador estable",
                lambda: critical_transitions(ctx))
    yield Check("B-CMP-004","Invalidación selectiva real de recetas","Rendimiento","high",
                "Reprocesar únicamente manuales seleccionados","Huellas completas y mediciones de la caché 01C.2B",
                lambda: cache_trace(ctx))
    yield Check("B-CMP-005","Errores críticos silenciosos en la muestra","Regresión","critical",[],
                "Muestra independiente congelada y estado de los candidatos",lambda: silent(results))
    yield Check("B-CMP-006","Destino de las celdas históricas pendientes","Tablas","high",
                "Cada celda antigua enlazada o identificada para cotejo",
                "Intersección de coordenadas, columna y tabla en ambas revisiones",lambda: cells_accounting(ctx))
