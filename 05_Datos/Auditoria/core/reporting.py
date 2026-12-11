import html
import json
import re
from collections import Counter, defaultdict

from core.model import AUDITOR, ROOT, read_json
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
    return re.match(r"01C(?:2[AB]?|3A)-REG-", row["id"]) and row["actual"]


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
    report["phases"] = {phase: phases.get(phase) for phase in ("01", "01B", "01C1", "01C2", "01C2A","01C2B","01C3A")}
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
        count, candidates = critical["critical_count"],critical["candidates_with_critical"]
        findings = "incidencia crítica abierta" if count==1 else "incidencias críticas abiertas"
        unit = "candidato" if candidates==1 else "candidatos"
        lines += [f"{count} {findings} en {candidates} {unit}. "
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
            before = "01C.2B anterior" if report.get("closure") else "01C.2A"
            lines += [f"## Comparativa medida con {before}", "",
                      table(("Indicador",before,"01C.2B actual","Variación"),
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
            if report.get("closure"):
                lines += [table(("Caso","Manual y página física","Campo","Lectura","Decisión"),
                               ((r["name"],f"{r['source_id']} {r['physical']}",r.get("field"),
                                 short_value(r["observed"]),r.get("decision")) for r in queue)),""]
    if report.get("closure"):
        lines += closure_summary(report,external)
    if report["phase"]=="01C3A":
        decisions = report["decisions"]
        lines += ["## Dictámenes por uso", "",
                  table(("Uso","Resultado"),decisions.items()), ""]
        if measured := get(report,"MASS-004"):
            lines += ["## Comparativa con 01C.2B", "",
                      table(("Indicador","01C.2B","01C.3A","Variación"),
                            ((key,measured["before"][key],measured["after"][key],value)
                             for key,value in measured["delta"].items())), ""]
        if batch_data := get(report,"MASS-003"):
            lines += ["## Lotes de extracción", "",
                      table(("Manual","Páginas","Candidatos","Localizadores","Segundos"),
                            ((lot["manual"],lot["pages"],lot["candidates"],lot["evidence"],round(lot["seconds"],3))
                             for lot in batch_data.get("lots",{}).values())), ""]
        if finds := get(report,"MASS-005"):
            lines += ["## Incidencias abiertas", "",
                      table(("Gravedad","Incidencias"),finds["by_severity"].items()), "",
                      "La cola local conserva el valor impreso, el valor extraído, las coordenadas y las acciones de revisión. "
                      "Las incidencias críticas tienen recorte local cuando el ejemplar coincide con su huella.", ""]
        if measured_coverage := get(report,"MASS-002"):
            lines += ["## Cobertura especializada", "",
                      "Las coincidencias se refieren a los índices documentales disponibles. El total verificado de entidades "
                      "sigue desconocido cuando esos índices no permiten enumerarlas.", "",
                      table(("Manual","Capítulo","Categoría","Estructurados","Documentales","Coincidencias","Población del índice"),
                            ((r["source_id"],r["chapter"],r["category"],r.get("structured",0),r.get("documentary",0),
                              r.get("population_matches",0),r.get("index_population") or "desconocida")
                             for r in measured_coverage["groups"])), ""]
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


def closure_summary(report, external):
    lines = ["## Validación de perfiles y campos", "",
             "La muestra de regresión evalúa campos concretos. La puerta de calidad examina además el estado de preparación, "
             "la completitud, el contraste, la identidad y las dependencias de cada perfil.", ""]
    if quality := get(report,"CLOSE-004"):
        summary = quality["summary"]
        lines += [f"**Aptos para incorporación:** {summary['incorporation'].get('eligible',0)}. "
                  f"**Candidatos con hallazgos altos:** {summary['high_candidates']}.",""]
        lines += [table(("Dimensión","Estado o motivo","Total"),
                        ((key,label,count) for key,group in summary.items() if isinstance(group,dict)
                         for label,count in sorted(group.items()))),""]
        if breakdown := quality.get("distribution"):
            lines += ["### Distribución por manual y categoría", "",
                      "Cada candidato tiene un diagnóstico principal. Los motivos de exclusión pueden coincidir "
                      "en un mismo candidato. Un hallazgo automático requiere cotejo para establecer su causa.", "",
                      table(("Manual","Categoría","Candidatos","Diagnósticos","Motivos de exclusión"),
                            ((row["source_id"],row["category"],row["candidates"],row["diagnoses"],
                              row["exclusion_reasons"]) for row in breakdown["by_manual_and_category"])),""]
    if priority := get(report,"CLOSE-005"):
        lines += ["### Perfiles prioritarios","",
                  table(("Candidato","Manual y página física","Categoría","Campos pendientes","Hallazgos"),
                        ((r["name"],f"{r['source_id']} {r['physical']}",r["category"],r["critical_fields_missing"],
                          [[i["code"],i["field"]] for i in r["severe_issues"]]) for r in priority["priority"])),""]
    if records := get(report,"DOC-002"):
        distribution = Counter(row.get("visual_status","sin cotejo") for row in records)
        lines += ["## Capa de clasificación visual","",
                  "DOC-002 verifica las anotaciones locales mediante ejemplar, página y huella. "
                  "La clasificación automática de la revisión permanece disponible para reproducir el diagnóstico.", "",
                  table(("Clasificación visual","Páginas"),sorted(distribution.items())),""]
        if external:
            lines += [table(("Manual","Física","Automática","Visual","Revisión de la anotación"),
                            ((r["source_id"],r["physical"],r["classification"],r.get("visual_status"),
                              r.get("visual_review_revision")) for r in records)),""]
    if matrix := get(report,"C2-MATRIX"):
        pending = [row for row in matrix if row["state"]!="Verificado"]
        lines += ["## Matriz original", "", f"{len(pending)} de {len(matrix)} controles conservan un cotejo o capacidad pendiente.",
                  "", table(("ID","Estado","Control"),((r["id"],r["state"],r.get("regression")) for r in pending)),""]
    if outcome := get(report,"CLOSE-002"):
        lines += ["## Cotejos de cierre","",
                  "El ejemplar impreso conserva la contradicción de Fuerza. El Desafío 14 se verificó en el PDF y "
                  "en el [catálogo oficial de D&D Beyond](https://www.dndbeyond.com/monsters?ampfilter-resistance=14&filter-type=0&page=47).",
                  "",table(("Campo","Obtenido","Esperado"),((key,value,outcome["expected"][key])
                          for key,value in outcome["observed"].items())),""]
        if editorial := outcome.get("editorial_assessment"):
            lines += ["### Fuerza del Inquisidor drow", "",
                      "El recorte de MPMM 104 (impresa 103), la lectura nativa y el OCR local coinciden en 11 (+1). "
                      "Las reglas de 2014 asignan +0 a una puntuación de 11. "
                      f"[Reglas básicas de 2014]({editorial['rules_2014']['source']})", "",
                      "El responsable de la adaptación inglesa de Fantasy Grounds publicó en 2022 un cambio a "
                      "Fuerza 12 y lo atribuyó a Wizards of the Coast. Sigue por verificar su aplicación al "
                      "ejemplar español. Se conservan 11 (+1) y el bloqueo hasta una resolución documentada "
                      f"del propietario. [Comunicado de Fantasy Grounds]({editorial['english_digital_correction']['source']})", ""]
    if spells := get(report,"CLOSE-001"):
        lines += [table(("Página física TCE","Conjuros inventariados"),spells["inventory"].items()),""]
    if segments := get(report,"CLOSE-003"):
        lines += [table(("Tabla","Página física PHB","Propietario","Filas por segmento","Tiradas"),
                        ((g["name"],g["physical"],s["owner"],s["rows"],s["rolls"])
                         for g in segments for s in g["segments"])),""]
    return lines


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
        comparison_file = "COMPARATIVA_01C2B_FINAL.json" if report.get("closure") else "COMPARATIVA_01C2A_01C2B.json"
        artifacts[comparison_file] = json_text(get(report,"B-CMP-001"),2)+"\n"
        if report.get("closure"):
            severe = []
            if quality := get(report,"CLOSE-004"):
                artifacts["DISTRIBUCION_01C2B_FINAL.json"] = json_text(quality["distribution"],2)+"\n"
                severe = [{key:row[key] for key in ("id","name","source_id","physical","category",
                                                   "bbox","diagnosis","severe_issues")}
                          for row in quality["profiles"] if row["severe_issues"]]
            original = get(report,"C2-MATRIX",[])
            artifacts["MATRIZ_INCIDENCIAS_01C2B_FINAL.json"] = json_text({
                "revision":report["revision"],"matriz_original":original,
                "transiciones_criticas":get(report,"B-CMP-003"),
                "resumen_incidencias_abiertas":get(report,"SEM-002"),"perfiles_con_criticas_o_altas":severe,
            },2)+"\n"
    if report["phase"]=="01C3A":
        target.mkdir(parents=True)
        quality = get(report,"CLOSE-004",{})
        mass = get(report,"MASS-005",{})
        report["manual_queue"] = make_queue(report,target)
        artifacts.update({
            "INVENTARIO_01C3A.json":json_text(get(report,"MASS-001"),2)+"\n",
            "COBERTURA_01C3A.json":json_text(get(report,"MASS-002"),2)+"\n",
            "COMPARATIVA_01C2B_01C3A.json":json_text(get(report,"MASS-004"),2)+"\n",
            "MATRIZ_INCIDENCIAS_01C3A.json":json_text(mass,2)+"\n",
            "COLA_REVISION_01C3A.json":json_text(report["manual_queue"],2)+"\n",
            "RENDIMIENTO_01C3A.json":json_text({"lotes":get(report,"MASS-003"),"espacio":get(report,"MASS-007"),
                "auditoria":report["performance"],"consultas":get(report,"PER-001")},2)+"\n",
            "DEMOSTRACION_APTITUD_01C3A.json":json_text({
                "revision":report["revision"],"sha256":quality.get("adjudications_sha256"),
                "aptos":[row for row in quality.get("profiles",[]) if row["incorporation"]=="eligible"],
                "resumen":quality.get("summary"),"muestra":report["regression"],
            },2)+"\n",
        })
        for name in ("ALMACENAMIENTO_01C3A.md","PROPUESTA_01C3B.md"):
            artifacts[name] = (ROOT/"01_Documentacion/Auditorias"/name).read_text(encoding="utf-8")
    if "json" in selected:
        artifacts["audit.json"] = json_text(report, 2) + "\n"
    if "md" in selected:
        artifacts["audit.md"] = markdown(report)
        if report["phase"] in ("01C2A","01C2B","01C3A"):
            suffix = "_FINAL" if report.get("closure") else ""
            artifacts[f"AUDIT_REVIEW_{report['phase']}{suffix}.md"] = markdown(report, external=True)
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
