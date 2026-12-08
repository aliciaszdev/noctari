import json
import re
import unicodedata
from fractions import Fraction

from core.model import Check, Outcome, digest, read_json, records


MODES = ("full", "regression")


def words(value):
    plain = unicodedata.normalize("NFKD", value.casefold())
    return re.findall(r"[^\W_]+", "".join(char for char in plain if not unicodedata.combining(char)))


def title(value):
    return "".join(words(value))


def leaves(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for item in (value.values() if isinstance(value, dict) else value):
            yield from leaves(item)


def match(actual, operator, expected, path=None):
    if operator == "count":
        return isinstance(actual, list) and len(actual) == expected
    if operator == "equals":
        if path == "challenge_rating":
            try:
                return Fraction(str(actual)) == Fraction(str(expected))
            except (ValueError, ZeroDivisionError):
                return False
        if isinstance(expected, str):
            return isinstance(actual, str) and words(actual) == words(expected)
        return type(actual) is type(expected) and actual == expected
    if operator not in ("has", "excludes"):
        raise ValueError(f"Operador de regresión desconocido: {operator}")
    phrase = " ".join(words(expected))
    present = any(phrase in fragment for fragment in (" ".join(words(text)) for text in leaves(actual)))
    return present if operator == "has" else not present


def read_reference(ctx, phase):
    frozen = ctx.policy["references"][phase]
    path = ctx.references / frozen["file"]
    if not path.is_file():
        return None, Outcome("SKIPPED", {"name": path.name}, "No se encontró la referencia local protegida.")
    sha = digest(path)
    if sha != frozen["sha256"]:
        return None, Outcome("FAIL", {"name": path.name, "sha256": sha}, "La referencia privada difiere de la huella congelada.")
    data = read_json(path)
    actual = {"name": path.name, "sha256": sha, "cases": len(data["cases"])}
    if len(data["cases"]) != frozen["cases"]:
        return None, Outcome("FAIL", actual, "Número de casos distinto del inventario congelado.")
    return data, Outcome("PASS", actual)


def grid(db, candidate, fields, review):
    table = "pdf_review_cell" if review else "pdf_table_cell"
    keys = fields.get("column_keys", [])
    groups = {}
    for row in db.execute(f"""SELECT row_no,column_no,value FROM {table} WHERE candidate_id=?
                              ORDER BY row_no,column_no""", (candidate["id"],)):
        groups.setdefault(row["row_no"], {})[row["column_no"]] = json.loads(row["value"]) if row["value"] else None
    for cols in groups.values():
        level = cols.get(0)
        if type(level) is int:
            for col, value in cols.items():
                if 0 < col < len(keys):
                    fields[f"grid.{level}.{keys[col]}"] = value


def evaluate(db, case, review):
    if db is None:
        return None
    view = "pdf_review_candidate_page" if review else "pdf_candidate_page"
    evidence = "pdf_review_evidence" if review else "pdf_evidence"
    rows = records(db, f"""SELECT * FROM {view} WHERE source_id=? AND physical=? AND category=? ORDER BY ordinal,id""",
                   (case["source"], case["page"], case["category"]))
    expected_names = {title(case["name"]), *(title(alias) for alias in case.get("aliases", []))}
    found = [row for row in rows if title(row["name"]) in expected_names]
    found.sort(key=lambda row: title(row["name"]) != title(case["name"]))
    candidate = found[0] if found else None
    fields = json.loads(candidate["fields"]) if candidate else {}
    if candidate and case["category"] == "table":
        grid(db, candidate, fields, review)
    comparisons = []
    for path, operator, expected in case["checks"]:
        if path == "continuation_pages":
            actual = [r[0] for r in db.execute(
                f"SELECT DISTINCT physical FROM {evidence} WHERE candidate_id=? AND path='paragraphs' ORDER BY physical",
                (candidate["id"],))] if candidate else []
        else:
            actual = fields.get(path)
            if path == "name" and candidate and actual is None:
                actual = candidate["name"]
        allowed_absence = (path in ("damage_type_candidates", "special_abilities") and operator == "excludes"
                           and any(item[1] != "excludes" for item in case["checks"]))
        passed = bool(candidate) and (actual is not None or allowed_absence) and match(actual, operator, expected, path)
        comparisons.append({"field": path, "operator": operator, "expected": expected,
                            "actual": len(actual) if operator == "count" and isinstance(actual, list) else actual,
                            "passed": passed})
    return {"found": len(found), "names": [r["name"] for r in found], "status": candidate.get("status") if candidate else None,
            "candidate_id": candidate["id"] if candidate else None, "bbox": candidate.get("bbox") if candidate else None,
            "fields": comparisons}


def normalize(case):
    if "manual" not in case:
        return {**case, "exists": case.get("exists", True), "checks": case.get("checks", [])}
    checks = []
    for spec in case.get("checks", []):
        for key in ("equals", "contains"):
            if key in spec:
                checks.append((spec["path"], "has" if key == "contains" else "equals", spec[key]))
    if "continuation_pages" in case:
        checks.append(("continuation_pages", "equals", case["continuation_pages"]))
    return {**case, "source": case["manual"], "exists": case.get("exists", True), "checks": checks}


def order_check(ctx, control):
    book, physical = control["manual"], control["page"]
    if ctx.args.manual and ctx.args.manual != book:
        return Outcome("SKIPPED", None, "Caso excluido por el manual.")
    if ctx.revision:
        query = """SELECT b.* FROM pdf_review_block b JOIN pdf_review_page p USING(revision_id,page_id)
                   WHERE p.source_id=? AND p.physical=? ORDER BY b.ordinal"""
    else:
        query = """SELECT b.* FROM pdf_block b JOIN pdf_page p ON p.id=b.page_id JOIN pdf_document d ON d.id=p.document_id
                   WHERE d.source_id=? AND p.physical=? AND p.id=(SELECT max(p2.id) FROM pdf_page p2
                   WHERE p2.document_id=d.id AND p2.physical=p.physical) ORDER BY b.ordinal"""
    blocks = records(ctx.db, query, (book, physical))
    expected = [words(marker) for marker in control["order"]]
    found = []
    for marker in expected:
        block = next((b for b in blocks if words(b["reconstructed"])[:len(marker)] == marker), None)
        found.append({k: block[k] for k in ("native_order", "ordinal", "bbox")} if block else None)
    actual = {"source_id": book, "physical": physical, "markers": found, "expected_markers": len(expected)}
    if not all(found):
        return Outcome("MANUAL_REVIEW", actual, "Faltan marcadores. Cotejar rótulos partidos y párrafos concatenados.")
    ordered = [b["ordinal"] for b in found]
    return Outcome("PASS" if ordered == sorted(set(ordered)) else "FAIL", actual,
                   "" if ordered == sorted(set(ordered)) else "Los marcadores aparecen en un orden distinto.")


def checks(ctx):
    versions = ("01C2", "01C2A") if ctx.revision else ("01C2",)
    for phase in versions:
        data, state = read_reference(ctx, phase)
        frozen = ctx.policy["references"][phase]
        yield Check(f"{phase}-REF", "Huella de los criterios privados de evaluación", "Regresión", "critical",
                    frozen, frozen["file"], lambda state=state: state, MODES)
        if data is None:
            continue
        compare_previous = bool(ctx.revision)
        for index, value in enumerate(data["cases"], 1):
            case = normalize(value)
            source = f"{case['source'].upper()} p. física {case['page']}"

            def evaluate_case(case=case):
                if not ctx.in_scope(case["source"], case["category"]):
                    return Outcome("SKIPPED", None, "Caso excluido por manual o categoría.")
                after = evaluate(ctx.db, case, bool(ctx.revision))
                before = evaluate(ctx.main, case, False) if compare_previous else None
                passed = (after["found"] == int(case["exists"])) and all(x["passed"] for x in after["fields"])
                return Outcome("PASS" if passed else "FAIL",
                               {"group": case["group"], "source_id": case["source"], "physical": case["page"],
                                "category": case["category"], "name": case["name"], "expected_present": case["exists"],
                                "before": before, "after": after},
                               "" if passed else "Presencia, unicidad o valores de campo difieren del caso congelado.")

            severity = "high" if phase == "01C2A" else "medium"
            yield Check(f"{phase}-REG-{index:03}", case["name"], "Regresión", severity,
                        {"present": case["exists"], "fields": [check[0] for check in case["checks"]]}, source,
                        evaluate_case, MODES)
        for index, control in enumerate(data.get("reading_order", []), 1):
            yield Check(f"{phase}-ORD-{index:03}", "Orden documental de marcadores", "Regresión", "medium",
                        "Marcadores en orden estricto", f"{control['manual'].upper()} p. física {control['page']}",
                        lambda control=control: order_check(ctx, control), MODES)


def verify_failed_are_reviewed(results):
    rows = []
    for result in results:
        actual = result.get("actual")
        if result["id"].startswith("01C2A-REG-") and result["status"] == "FAIL" and actual:
            if actual["after"]["status"] in ("extracted", "contrasted", "eligible"):
                rows.append({"check": result["id"], "name": actual["name"], "status": actual["after"]["status"]})
    return Outcome("FAIL" if rows else "PASS", rows,
                   "Un campo incorrecto aparece en un candidato sin estado de revisión." if rows else "")
