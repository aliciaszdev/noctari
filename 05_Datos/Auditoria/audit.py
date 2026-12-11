#!/usr/bin/env python3
"""Punto de entrada de Noctari Auditor."""
import argparse
import json
import sqlite3
import sys
from collections import Counter
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from checks import documentary, integrity, performance, queries, regression, repository, semantics
from core.model import AUDITOR, DATA, ROOT, SEVERITIES, STATES, Check, Outcome, decision, readonly, read_json, run_check
from core.reporting import render
from suites import closure01c2b, historical, mass01c3a, phase01c2b


PHASES = ("01", "01B", "01C1", "01C2", "01C2A", "01C2B", "01C3A")


def phase_code(value):
    return value.upper().removeprefix("AUD-").replace(".", "")


def parser():
    cli = argparse.ArgumentParser(description="Noctari Auditor · auditoría SQLite de solo lectura.")
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--phase", type=phase_code, choices=PHASES)
    choice.add_argument("--suite", type=phase_code, choices=PHASES, metavar="AUD-FASE")
    cli.add_argument("--db", type=Path, help="Base de datos auditada.")
    cli.add_argument("--baseline", type=Path, help="Copia anterior para la comparación.")
    cli.add_argument("--revision", default="latest", help="ID completo o prefijo unívoco de revisión documental.")
    cli.add_argument("--manual", type=str.lower, help="Identificador PHB, DMG, MM, MPMM, TCE o XGE.")
    cli.add_argument("--category", type=str.lower, help="Categoría documental, por ejemplo spell o table.")
    cli.add_argument("--severity", choices=SEVERITIES, action="append", default=[], help="Se puede repetir.")
    cli.add_argument("--mode", choices=("quick", "full", "regression"), default="full")
    cli.add_argument("--format", choices=("all", "json", "md", "html"), default="all")
    cli.add_argument("--references", type=Path, default=DATA / "Informes", help="Carpeta de referencias privadas congeladas.")
    cli.add_argument("--adjudications", type=Path, help="Archivo local de cotejos humanos para el cierre 01C2B completo.")
    test = cli.add_mutually_exclusive_group()
    test.add_argument("--tests", type=Path, default=DATA / "Informes/test_report.json", help="Evidencia JSON de pruebas.")
    test.add_argument("--run-tests", action="store_true", help="Ejecuta unittest en un proceso separado y registra el resultado.")
    cli.add_argument("--offline", action="store_true", help="Omite la consulta al remoto. Se registra como SKIPPED.")
    cli.add_argument("--progress", action="store_true", help="Emite un evento de progreso por control concluido.")
    return cli


def literal(value):
    return "'" + value.replace("'", "''") + "'"


class Audit:
    def __init__(self, args, stack):
        self.args = args
        self.stack = stack
        self.phase = args.phase or args.suite or "01C2A"
        self.mode = args.mode
        self.policy = read_json(AUDITOR / "baselines/v1.json")
        self.config = self.policy["phases"][self.phase]
        self.path = args.db or (DATA / "Backups" / self.config["snapshot"]
                                if "snapshot" in self.config else DATA / "Compendio/noctari_compendium.sqlite")
        self.baseline = args.baseline or (DATA / "Backups" / self.config["baseline"] if "baseline" in self.config else None)
        if self.baseline and self.path.resolve() == self.baseline.resolve():
            raise ValueError("La base auditada y la copia de referencia deben ser archivos distintos.")
        self.references = args.references
        self.tests = args.tests
        self.git = repository.repository()
        self.main = stack.enter_context(closing(readonly(self.path)))
        self.revision = self.select_revision()
        self.closure = bool(self.revision and self.main.execute(
            "SELECT json_extract(versions,'$.stage') FROM pdf_revision WHERE id=?",(self.revision,)
        ).fetchone()[0]=="closure")
        if self.closure:
            self.config = self.config | self.policy["01c2b"]["closure"]
            self.baseline = args.baseline or DATA/"Backups"/self.config["baseline"]
            if self.path.resolve()==self.baseline.resolve():
                raise ValueError("La revisión de cierre requiere un respaldo independiente.")
        self.document_filter = bool(args.manual or args.category)
        if args.adjudications and (not (self.closure or self.phase=="01C3A") or self.document_filter
                                  or self.mode != "full" or args.severity):
            raise ValueError("Los cotejos requieren AUD-01C2B de cierre o AUD-01C3A en modo completo y sin filtros.")
        self.sql = None
        if self.config["schema"] < 5 and self.document_filter:
            raise ValueError("Los filtros documentales están disponibles en 01C2 y 01C2A.")
        if args.manual and args.manual not in self.policy["pages"]:
            raise ValueError(f"Manual desconocido: {args.manual}")
        if args.category:
            table = "pdf_review_candidate" if self.revision else "pdf_candidate"
            row = self.main.execute(f"SELECT 1 FROM {table} WHERE category=? LIMIT 1", (args.category,)).fetchone()
            if not row:
                raise ValueError(f"Categoría documental desconocida: {args.category}")
        self.db = stack.enter_context(closing(queries.scoped_connection(self))) if self.config["schema"] >= 5 else self.main
        self.sql = self.db

    def select_revision(self):
        if self.phase not in ("01C2A","01C2B","01C3A"):
            if self.args.revision != "latest":
                raise ValueError("La selección de revisión requiere AUD-01C2A.")
            return None
        stage = {"01C2A":None,"01C2B":"01C2B","01C3A":"01C3A"}[self.phase]
        ids = [row[0] for row in self.main.execute("""SELECT id FROM pdf_revision WHERE json_extract(versions,'$.phase') IS ?
                                                    ORDER BY created DESC,id DESC""",(stage,))]
        if not ids:
            raise ValueError("AUD-01C2A requiere una revisión documental publicada localmente.")
        if self.args.revision == "latest":
            return ids[0]
        candidates = [i for i in ids if i.startswith(self.args.revision)]
        if len(candidates) != 1:
            raise ValueError("El selector de revisión debe identificar una única revisión.")
        return candidates[0]

    def in_scope(self, manual, category):
        return self.args.manual in (None, manual) and self.args.category in (None, category)

    def scoped_views(self):
        def view(name, where):
            return f"CREATE TEMP VIEW {name} AS SELECT * FROM main.{name} WHERE {where}"

        def selection(filters):
            return " AND ".join(filters) or "1"

        manual, category = self.args.manual, self.args.category
        book = [f"source_id={literal(manual)}"] if manual else []
        kind = [f"category={literal(category)}"] if category else []
        if self.revision:
            revision = f"revision_id={literal(self.revision)}"
            for name in ("pdf_review_page", "pdf_review_candidate_page", "pdf_review_evidence"):
                filters = [revision, *book]
                if name == "pdf_review_candidate_page":
                    filters += kind
                if name == "pdf_review_evidence" and category:
                    filters.append("candidate_id IN (SELECT id FROM temp.pdf_review_candidate_page)")
                yield view(name, selection(filters))
            yield view("pdf_review_block", selection([revision, "page_id IN (SELECT page_id FROM temp.pdf_review_page)"]))
            yield view("pdf_review_candidate", selection([revision, "id IN (SELECT id FROM temp.pdf_review_candidate_page)"]))
            for name in ("pdf_review_field", "pdf_review_issue", "pdf_review_cell", "pdf_review_ownership"):
                yield view(name, selection([revision, "candidate_id IN (SELECT id FROM temp.pdf_review_candidate_page)"]))
        if self.document_filter:
            yield view("pdf_candidate_page", selection(book + kind))
            yield view("pdf_candidate", "id IN (SELECT id FROM temp.pdf_candidate_page)")
            for name in ("pdf_evidence", "pdf_field", "pdf_table_cell"):
                yield view(name, "candidate_id IN (SELECT id FROM temp.pdf_candidate_page)")
            if manual:
                yield view("pdf_document", selection(book))
                yield view("pdf_page", "document_id IN (SELECT id FROM temp.pdf_document)")
                for name in ("pdf_correction", "pdf_block_role", "pdf_block"):
                    yield view(name, "page_id IN (SELECT id FROM temp.pdf_page)")
                yield view("pdf_inventory", "document_id IN (SELECT id FROM temp.pdf_document)")

    def checks(self, results):
        yield from integrity.checks(self)
        yield from historical.catalog(self)
        if self.config["schema"] >= 4:
            yield from queries.checks(self)
        if self.config["schema"] >= 5:
            yield from historical.pilot(self)
            yield from regression.checks(self)
        if self.revision:
            audit = documentary.DocumentAudit(self)
            yield from documentary.checks(audit)
            yield from semantics.checks(audit)
            yield Check("REG-LOCK", "Estado de los candidatos que fallan la evaluación", "Regresión", "critical", [],
                        "Casos 01C2A y estado del candidato", lambda: regression.verify_failed_are_reviewed(results))
            yield Check("C2-MATRIX", "Trazabilidad C2-011 a C2-072", "Regresión", "high",
                        "Cada ID con un enunciado y evidencia", "MATRIZ_C2_011_072.md", self.matrix)
        if self.phase=="01C2B":
            yield from phase01c2b.checks(self,results)
        if self.closure:
            yield from closure01c2b.checks(self,results)
        if self.phase=="01C3A":
            yield from mass01c3a.checks(self,results)
        yield from performance.checks(self, results)
        yield from repository.checks(self)

    def matrix(self):
        path = ROOT / "01_Documentacion/Auditorias/MATRIZ_C2_011_072.md"
        entries = [line.split("|")[1:-1] for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("| C2-")]
        keys = ("id","statement","state","evidence","regression","criterion")
        rows = [dict(zip(keys if len(row)>3 else ("id","state","evidence"),map(str.strip,row))) for row in entries]
        if [row["id"] for row in rows] != [f"C2-{i:03}" for i in range(11, 73)]:
            return Outcome("FAIL", rows, "La matriz perdió IDs o contiene IDs repetidos.")
        provisional = [row for row in rows if row["state"]!="Verificado"]
        return Outcome("MANUAL_REVIEW" if provisional else "PASS", rows,
                       f"{len(provisional)} IDs requieren cotejo, evidencia adicional o capacidad pendiente." if provisional else "")

    def run(self):
        start = perf_counter()
        at = datetime.now(timezone.utc)
        results = []
        for check in self.checks(results):
            result = run_check(check, self.mode, self.args.severity)
            results.append(result)
            if getattr(self.args,"progress",False):
                print("@@STUDIO "+json.dumps({key:result[key] for key in ("id","description","status")}),flush=True)
        statuses = Counter(row["status"] for row in results)
        verdict, code = decision(results, bool(self.mode != "full" or self.document_filter or self.args.severity))
        scope = {"mode": self.mode, "manual": self.args.manual, "category": self.args.category,
                 "severity": sorted(set(self.args.severity))}
        if self.args.adjudications:
            scope["adjudications"] = next((row["actual"]["adjudications_sha256"] for row in results
                                           if row["id"] == "CLOSE-004" and row["actual"]), "invalid")
        version = self.config["version"] if self.closure else self.policy.get(self.phase.lower(),self.policy)["version"]
        report = {"schema": 1, "suite_version": version, "phase": self.phase, "suite": f"AUD-{self.phase}",
                "closure":self.closure,
                "created_utc": at.isoformat(), "run_id": at.strftime("%Y%m%dT%H%M%S.%fZ"), "scope": scope,
                "revision": self.revision, "database": str(self.path.resolve()),
                "baseline": str(self.baseline.resolve()) if self.baseline else None,
                "git": self.git, "dictamen": verdict, "exit_code": code,
                "summary": {status: statuses[status] for status in STATES},
                "performance": {"seconds": round(perf_counter() - start, 3), "peak_bytes": performance.memory_peak(),
                                "database_bytes": self.path.stat().st_size},
                "checks": results}
        if self.phase=="01C3A":
            controls = {row["id"]:row for row in results}
            required = ("INT-001","INT-002","INT-003","INT-004","INT-005","INT-006","DOC-001","DOC-005",
                        "DOC-011","SEM-007","MASS-001","MASS-003","MASS-005","MASS-008","CLOSE-004","GIT-004","TEST-001")
            stage_pending = [key for key in required if controls[key]["status"]!="PASS"]
            quality = (controls["CLOSE-004"]["actual"] or {}).get("summary",{})
            complete = quality.get("completeness",{}).get("requirements_present",0)
            report["decisions"] = {
                "staging":{"state":"verified" if not stage_pending else "pending","pending_controls":stage_pending},
                "documentary_adjudication":{"state":"selective","complete_profiles":complete},
                "incorporation":{"eligible":quality.get("incorporation",{}).get("eligible",0),"authorized":False},
                "automation":{"state":"not_assessed","authorized":False},
            }
        return report


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        with ExitStack() as stack:
            report = Audit(args, stack).run()
        destination = render(report, args.format)
    except (OSError, sqlite3.Error, ValueError, KeyError) as error:
        print(f"Noctari Auditor · error de ejecución · {error}", file=sys.stderr)
        return 4
    print(f"{report['suite']} · {report['dictamen']} · {report['git']['commit'][:12]}")
    print(" · ".join(f"{status} {count}" for status, count in report["summary"].items()))
    print(destination)
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
