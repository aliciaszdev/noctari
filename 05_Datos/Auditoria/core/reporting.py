import html
import json
import re
from collections import Counter, defaultdict

from core.model import AUDITOR, read_json
from core.review_queue import make_queue


SAFE_SQL = set("""id issue_id candidate_id canonical_id origin_version_id source_id revision_id page_id physical printed
 category classification status severity code resolution path field method state confidence bbox digest
 ordinal row_no column_no row_span column_span role propiedad total name etapa created sha256 baseline_sha
 version integrity_check bloques table rowid parent fkid""".split())
SHORT_VALUE = re.compile(r"(?:[\d.,+\-−/% ]+|\d+d\d+(?:[+\-−]\d+)?|(?:not_)?required|pending|empty|observed|reconstructed)", re.I)


def json_text(value, indent=None):
    return json.dumps(value, ensure_ascii=False, indent=indent,
                      default=lambda data: {"hex": data.hex()} if isinstance(data, bytes) else str(data))


def cell(value):
    text = value if isinstance(value, str) else json_text(value)
    return (html.escape(text, quote=False).replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;")
            .replace("\n", " ↵ ").replace("\r", ""))


def table(columns, rows):
    return "\n".join(("| " + " | ".join(map(cell, columns)) + " |",
                      "|" + "|".join("---" for _ in columns) + "|",
                      *("| " + " | ".join(map(cell, row)) + " |" for row in rows)))


def short_value(value):
    if isinstance(value, list):
        return [short_value(item) for item in value] if len(value) <= 12 else f"[{len(value)} elementos en local]"
    if isinstance(value, dict):
        if set(value) <= {"score", "modifier", "amount", "unit", "damage_type", "role"}:
            return {key: short_value(item) for key, item in value.items()}
        return f"[{len(value)} campos en local]"
    if not isinstance(value, str):
        return value
    if len(value) <= 32 and SHORT_VALUE.fullmatch(value):
        return value
    return f"[texto local de {len(value)} caracteres]"


def review_field(field, value):
    if (field in {"duration", "range", "rarity", "casting_time", "school", "hit_dice"} and
            isinstance(value, str) and len(value) <= 35 and "\n" not in value):
        return value
    return short_value(value)


def get(report, check_id, default=None):
    return next((row["actual"] for row in report["checks"] if row["id"] == check_id and row["actual"] is not None), default)


def is_regression(row):
    return re.match(r"01C2[AB]?-REG-", row["id"]) and row["actual"]


def regression_summary(report):
    groups = defaultdict(Counter)
    for row in filter(is_regression, report["checks"]):
        actual = row["actual"]
        prefix = row["id"].partition("-")[0]
        group = groups[f"{prefix} / {actual['group']}"]
        group["cases"] += 1
        expected = actual["expected_present"]
        group["positive" if expected else "negative"] += 1
        after = actual["after"]
        group["found" if expected else "false_positive"] += bool(after["found"])
        group["fields"] += len(after["fields"])
        group["correct"] += sum(field["passed"] for field in after["fields"])
        group["positives_without_flags"] += expected and after["found"]>0 and after.get("flags")==[]
        group["true_positive"] += bool(after["found"]) and expected
        group["false_negative"] += not after["found"] and expected
        group["true_negative"] += not after["found"] and not expected
        if before := actual["before"]:
            group["before_found" if expected else "before_false_positive"] += bool(before["found"])
            group["before_correct"] += sum(field["passed"] for field in before["fields"])
    return {key: dict(value) for key, value in groups.items()}


def history(report, directory):
    prior = None
    phases = {}
    full = {"mode": "full", "manual": None, "category": None, "severity": []}
    for path in sorted(directory.glob("*/audit.json"), reverse=True):
        try:
            snapshot = read_json(path)
        except (ValueError, OSError):
            continue
        if snapshot.get("schema") != report["schema"]:
            continue
        same_scope = snapshot["scope"] == report["scope"] and snapshot["database"] == report["database"]
        if snapshot["phase"] == report["phase"] and same_scope and prior is None:
            prior = snapshot
        if snapshot["scope"] == full:
            phases.setdefault(snapshot["phase"], {"dictamen": snapshot["dictamen"], "date": snapshot["created_utc"],
                                                 "run_id": snapshot["run_id"]})
    if report["scope"] == full:
        phases[report["phase"]] = {"dictamen": report["dictamen"], "date": report["created_utc"], "run_id": report["run_id"]}
    report["phases"] = {phase: phases.get(phase) for phase in ("01", "01B", "01C1", "01C2", "01C2A","01C2B")}
    if prior is None:
        report["previous"] = None
        return
    previous_checks = {row["id"]: row for row in prior["checks"]}
    changes = []
    for row in report["checks"]:
        previous = previous_checks.get(row["id"])
        if previous is None or previous["status"] != row["status"]:
            changes.append({"id": row["id"], "before": previous["status"] if previous else None, "after": row["status"]})
    new_ids = {row["id"] for row in report["checks"]}
    changes += [{"id": key, "before": row["status"], "after": None}
                for key, row in previous_checks.items() if key not in new_ids]
    report["previous"] = {key: prior[key] for key in ("run_id", "revision", "summary", "performance", "dictamen")}
    report["previous"]["changes"] = changes
    report["previous"]["same_scope_and_version"] = prior["suite_version"] == report["suite_version"]


def executive(report):
    scope = report["scope"]
    lines = [
        f"# Noctari Auditor · {report['suite']}", "",
        f"**Dictamen técnico · {report['dictamen']}**", "",
        f"Suite {report['suite_version']} · modo {scope['mode']} · {report['created_utc']} (UTC).",
        f"Revisión `{report['revision'] or 'sin revisión documental'}`.",
        f"Rama `{report['git']['branch']}` · commit `{report['git']['commit']}`.", "",
        table(("Estado", "Controles"), report["summary"].items()), "",
    ]
    if critical := get(report, "SEM-002"):
        lines += [f"{critical['critical_count']} incidencias críticas abiertas en {critical['candidates_with_critical']} candidatos. "
                  f"{len(critical['critical_candidates_without_block'])} candidatos con crítica abierta sin bloqueo.", ""]
    lines += ["El propietario decide la aprobación y el avance de fase.", ""]
    return lines


def comparison(report):
    prior = report["previous"]
    if not prior:
        return ["## Comparación entre auditorías", "", "Primera ejecución disponible con esta base y filtros.", ""]
    return ["## Comparación entre auditorías", "",
            f"Ejecución anterior `{prior['run_id']}` · revisión `{prior['revision']}` · {prior['dictamen']}.",
            "" if prior["same_scope_and_version"] else "La versión de criterios cambió entre ejecuciones.", "",
            table(("Estado", "Anterior", "Actual"),
                  ((key, prior["summary"].get(key,0), value) for key, value in report["summary"].items())),
            "", f"Duración anterior {prior['performance']['seconds']} s. Duración actual {report['performance']['seconds']} s.", "",
            table(("Control", "Anterior", "Actual"), ((r["id"], r["before"], r["after"]) for r in prior["changes"]))
            if prior["changes"] else "Los estados por control coinciden.", ""]


def evaluations(report, external):
    summaries = regression_summary(report)
    if not summaries:
        return []
    lines = ["## Regresión y evaluación independiente", "",
             table(("Muestra", "VP / positivos", "FN / positivos", "FP / negativos", "VN / negativos",
                    "Campos correctos antes", "Campos correctos ahora"),
                   ((key, f"{s.get('true_positive', 0)}/{s.get('positive', 0)}",
                     f"{s.get('false_negative', 0)}/{s.get('positive', 0)}",
                     f"{s.get('false_positive', 0)}/{s.get('negative', 0)}",
                     f"{s.get('true_negative', 0)}/{s.get('negative', 0)}",
                     f"{s['before_correct']}/{s['fields']}" if "before_correct" in s else "sin comparador",
                     f"{s.get('correct', 0)}/{s['fields']}") for key, s in summaries.items())), ""]
    failures = []
    for row in filter(is_regression, report["checks"]):
        actual = row["actual"]
        outcome = actual["after"]
        if external:
            lines += [f"### {row['id']} · {cell(actual['name'])}", "",
                      f"{row['status']} · {row['evidence']} · candidato `{outcome['candidate_id'] or 'ausente'}` · "
                      f"esperados {int(actual['expected_present'])}, encontrados {outcome['found']} · estado {outcome['status']}.", ""]
            if outcome["fields"]:
                lines += [table(("Campo", "Criterio", "Esperado", "Obtenido", "Estado"),
                                ((f["field"], f["operator"], review_field(f["field"], f["expected"]),
                                  review_field(f["field"], f["actual"]),
                                  "PASS" if f["passed"] else "FAIL") for f in outcome["fields"])), ""]
        elif row["status"] == "FAIL":
            failures.append((row["id"], actual["name"], row["evidence"], outcome["status"],
                             ", ".join(f["field"] for f in outcome["fields"] if not f["passed"]) or "Presencia/unicidad"))
    if failures:
        lines += [table(("Control", "Candidato", "Página", "Estado", "Campo discrepante"), failures), ""]
        for row in filter(is_regression,report["checks"]):
            if row["status"]=="FAIL":
                actual = row["actual"]
                differences = [(f["field"],review_field(f["field"],f["expected"]),review_field(f["field"],f["actual"]))
                                   for f in actual["after"]["fields"] if not f["passed"]]
                if differences:
                    lines += [f"### {row['id']} · {cell(actual['name'])}", "",
                              table(("Campo","Esperado","Obtenido"),differences),""]
    return lines


def critical_table(report):
    critical = get(report, "SEM-002", {}).get("rows", [])
    findings = {row["issue_id"]: row for row in get(report, "SEM-003", {}).get("diagnoses", [])}
    if not critical:
        return []
    return ["## Incidencias críticas abiertas", "",
            table(("ID", "Manual y página", "Candidato", "Código", "Campo", "Valor mínimo", "Análisis", "Coordenadas"),
                  ((r["issue_id"], f"{r['source_id'].upper()} {r['physical']} (impresa {r['printed']})", r["name"], r["code"],
                    r["field"], short_value(r["value"]), findings.get(r["issue_id"], {}).get("diagnosis", "sin contraste"),
                    r["bbox"]) for r in critical)), ""]


def limitations(report):
    rows = [r for r in report["checks"] if r["status"] in ("WARNING", "SKIPPED", "MANUAL_REVIEW")]
    return ["## Observaciones, omisiones y revisión manual", "",
            table(("Control", "Estado", "Motivo", "Evidencia"),
                  ((r["id"], r["status"], r["explanation"], r["evidence"]) for r in rows)) if rows else
            "La ejecución no registró advertencias, omisiones ni controles manuales.", ""]


def review_sql(report):
    lines = ["## Resultados de las consultas SQL", "",
             "Conserva una fila por resultado. Las columnas documentales muestran medidas, valores breves o un indicador de texto local. "
             "El JSON local conserva el valor y la sentencia completos.", ""]
    for row in report["checks"]:
        if "-SQL-" not in row["id"]:
            continue
        data = row["actual"]
        lines += [f"### {row['id']} · {row['description']}", "",
                  f"{row['status']} · esperado {cell(row['expected'])} · {data['row_count'] if data else 0} filas obtenidas"
                  f" · {row['seconds']} s.", ""]
        if data and data["rows"]:
            columns = data["columns"]
            values = ([val if column in SAFE_SQL else short_value(val) for column, val in zip(columns, entry)]
                      for entry in data["rows"])
            lines += [table(columns, values), ""]
    return lines


def markdown(report, *, external=False):
    lines = executive(report) + comparison(report) + ["## Alcance e indicadores", ""]
    for key in ("DOC-001", "DOC-009", "DOC-010", "PER-001", "PER-002", "PER-003", "TEST-001"):
        result = get(report, key)
        if result is not None:
            lines += [f"- **{key}** · `{cell(result)}`"]
    lines += ["", f"Auditoría en {report['performance']['seconds']} s · pico de memoria "
               f"{report['performance']['peak_bytes']} bytes · base de {report['performance']['database_bytes']} bytes.", ""]
    lines += critical_table(report) + evaluations(report, external) + limitations(report)
    if report["phase"]=="01C2B":
        if measured := get(report,"B-CMP-001"):
            lines += ["## Comparativa medida con 01C.2A", "",
                      table(("Indicador","01C.2A","01C.2B","Variación"),
                            ((key,measured["before"][key],measured["after"][key],difference)
                             for key,difference in measured["delta"].items())), ""]
            lines += ["Las 49 páginas históricas tenían cero caracteres nativos. Las 61 de la revisión incluyen otras "
                      "12 con caracteres nativos escasos. El control B-CMP-002 registra ambos denominadores por manual.",""]
        if transitions := get(report,"B-CMP-003"):
            lines += ["## Resultado de las críticas originales", "",
                      table(("Manual y página","Candidato","Código","Campo","Antes","Resultado","Recorte"),
                            ((f"{row['source_id']} {row['physical']}",row["name"],row["code"],row["field"],
                              short_value(row["previous_value"]),row["transition"],row["bbox"])
                             for row in transitions["rows"])), ""]
        if queue := report.get("manual_queue"):
            lines += ["## Cola de revisión", "",
                      f"{len(queue)} localizadores concretos. Los recortes renderizados se guardan en la carpeta local del informe.", ""]
    lines += ["## Git y conservación", "",
              table(("Control", "Estado", "Resultado"),
                    ((r["id"], r["status"], r["actual"]) for r in report["checks"]
                     if r["category"] in ("Git", "Integridad"))), "",
              "## Inventario de controles", "",
              table(("ID", "Control", "Gravedad", "Estado", "Esperado", "Evidencia", "s"),
                    ((r["id"], r["description"], r["severity"], r["status"], r["expected"], r["evidence"], r["seconds"])
                     for r in report["checks"])), ""]
    if external:
        lines += review_sql(report)
    return "\n".join(lines)


def render(report, output_format):
    directory = AUDITOR / "reports"
    history(report, directory)
    report["regression"] = regression_summary(report)
    target = directory / report["run_id"]
    selected = ("json", "md", "html") if output_format == "all" else (output_format,)
    artifacts = {}
    if report["phase"]=="01C2B":
        target.mkdir(parents=True)
        report["manual_queue"] = make_queue(report,target)
        if report["manual_queue"]:
            artifacts["COLA_REVISION_01C2B.json"] = json_text(report["manual_queue"],2)+"\n"
        artifacts["PRUEBAS_01C2B.json"] = json_text({"runner":get(report,"TEST-001"),"muestras":report["regression"]},2)+"\n"
        artifacts["RENDIMIENTO_01C2B.json"] = json_text({"auditoria_actual":report["performance"],
            "consultas_actuales":get(report,"PER-001"),"trazas_extraccion_local":get(report,"B-CMP-004")},2)+"\n"
        artifacts["COMPARATIVA_01C2A_01C2B.json"] = json_text(get(report,"B-CMP-001"),2)+"\n"
    if "json" in selected:
        artifacts["audit.json"] = json_text(report, 2) + "\n"
    if "md" in selected:
        artifacts["audit.md"] = markdown(report)
        if report["phase"] in ("01C2A","01C2B"):
            artifacts[f"AUDIT_REVIEW_{report['phase']}.md"] = markdown(report, external=True)
    if "html" in selected:
        template = (AUDITOR / "templates/panel.html").read_text(encoding="utf-8")
        # Los datos locales pueden contener HTML. El documento los trata como texto.
        data = json_text(report).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
        artifacts["audit.html"] = template.replace("<!--AUDIT_DATA-->", data)
    target.mkdir(parents=True,exist_ok=True)
    for name, content in artifacts.items():
        path = target / name
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
    return target
