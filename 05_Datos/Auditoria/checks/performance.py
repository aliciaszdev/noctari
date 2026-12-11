import ctypes
import json
import os
import statistics
import subprocess
import sys
from contextlib import closing
from time import perf_counter

from core.model import AUDITOR, DATA, ROOT, Check, Outcome, digest, read_json, readonly, records


def memory_peak():
    if os.name == "nt":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (key, ctypes.c_size_t) for key in ("peak", "current", "peak_paged", "paged",
                                                    "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile")
            ]

        handle = ctypes.windll.kernel32.GetCurrentProcess
        handle.restype = wintypes.HANDLE
        measure = ctypes.windll.psapi.GetProcessMemoryInfo
        measure.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        counters = Counters()
        return counters.peak if measure(handle(), ctypes.byref(counters), ctypes.sizeof(counters)) else None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def queries(ctx):
    examples = {"catalog": "SELECT category,count(*) FROM current_entity GROUP BY category",
                "locators": "SELECT source_id,count(*) FROM field_evidence GROUP BY source_id"}
    if ctx.revision:
        examples["blocked"] = "SELECT id,category FROM pdf_review_candidate WHERE status='blocked' AND revision_id=? ORDER BY id"
    actual = {}
    for label, query in examples.items():
        args = (ctx.revision,) if label == "blocked" else ()
        elapsed = []
        counts = []
        for _ in range(5):
            started = perf_counter()
            counts.append(len(records(ctx.main, query, args)))
            elapsed.append(round((perf_counter() - started) * 1000, 3))
        actual[label] = {"rows": counts, "milliseconds": elapsed, "median_ms": statistics.median(elapsed),
                         "plan": records(ctx.main, "EXPLAIN QUERY PLAN " + query, args)}
    return Outcome("EXECUTED", actual, "Mediciones observadas bajo la carga local.")


def cache_evidence(ctx):
    if ctx.revision:
        baseline_sha = ctx.main.execute("SELECT baseline_sha FROM pdf_revision WHERE id=?", (ctx.revision,)).fetchone()[0]
        cache = DATA / "Informes/Privados/01c2a_cache" / f"{baseline_sha[:12]}.sqlite"
        with closing(readonly(cache)) as db:
            inventory = run_inventory(db)
        folder = cache.parent
        logs = []
        for path in sorted(folder.glob("phase01c2_run_*.json")):
            contents = read_json(path)
            logs.append({"name": path.name, "sha256": digest(path), "run": contents["run"],
                         "seconds": contents["seconds"], "peak_bytes": contents["process_peak_bytes"],
                         "books": {key: {"pages": value["pages"], "geometry_hits": value["cached_pages"],
                                         "recipe_hit": value["specialized"]["cached"],
                                         "candidate_count": value["specialized"]["candidates"]}
                                   for key, value in contents["documents"].items()}})
        retry = DATA / "Informes/phase01c2a_cached.json"
        report = read_json(retry) if retry.is_file() else {}
        idempotent = report.get("published_locally") is False and report.get("revision") == ctx.revision
        transition = any(all(book["pages"] == book["geometry_hits"] and not book["recipe_hit"]
                             for book in log["books"].values()) for log in logs)
        full_reuse = any(all(book["pages"] == book["geometry_hits"] and book["recipe_hit"]
                             for book in log["books"].values()) for log in logs)
        actual = {"run_page_rows": inventory, "recorded_runs": logs,
                  "geometry_reused_during_recipe_change": transition, "recorded_full_reuse": full_reuse,
                  "retry_same_revision_without_insert": idempotent,
                  "retry_report_sha256": digest(retry) if retry.is_file() else None}
        return Outcome("PASS" if transition and full_reuse and idempotent else "MANUAL_REVIEW", actual,
                       "Trazas históricas contrastadas con filas de caché. El auditor no reejecuta la extracción."
                       if transition and full_reuse and idempotent else "Falta evidencia para una transición o repetición.")
    inventory = run_inventory(ctx.main)
    complete_reuse = any(r["pages"] > 0 and r["cached_pages"] == r["pages"] for r in inventory)
    return Outcome("PASS" if complete_reuse else "MANUAL_REVIEW", inventory,
                   "Reutilización obtenida de las ejecuciones almacenadas.")


def run_inventory(db):
    return records(db, """SELECT r.id,r.status,d.source_id,count(*) AS pages,sum(rp.cached) AS cached_pages,
                   round(sum(rp.elapsed_ms),3) AS milliseconds
        FROM pdf_run r JOIN pdf_run_page rp ON rp.run_id=r.id JOIN pdf_page p ON p.id=rp.page_id
        JOIN pdf_document d ON d.id=p.document_id GROUP BY r.id,d.source_id ORDER BY r.id,d.source_id""")


def check_tests(ctx):
    if ctx.args.run_tests:
        command = [sys.executable, "-X", "utf8", str(AUDITOR / "core/run_unittest.py")]
        try:
            process = subprocess.run(command, cwd=ROOT, capture_output=True, encoding="utf-8", timeout=120, check=False)
        except subprocess.TimeoutExpired:
            return Outcome("FAIL", {"timeout_seconds": 120}, "Las pruebas excedieron el tiempo asignado.")
        if not process.stdout.strip():
            return Outcome("FAIL", {"returncode": process.returncode}, "El proceso de pruebas no produjo un resultado.")
        data = json.loads(process.stdout) | {"returncode": process.returncode, "commit": ctx.git["commit"]}
        actual = data
    else:
        data = read_json(ctx.tests)
        actual = {**data, "file": ctx.tests.name, "sha256": digest(ctx.tests)}
    passed, failed, skipped, total = (data[key] for key in ("passed", "failed", "skipped", "total"))
    if failed or data.get("returncode", 0) or passed + skipped + failed != total or not total:
        return Outcome("FAIL", actual, "La prueba registró fallos o el recuento es incoherente.")
    if skipped or data.get("commit") != ctx.git["commit"] or ctx.git["worktree"]:
        return Outcome("WARNING", actual, "Evidencia local. La ejecución tiene omisiones o carece de vínculo con el commit auditado.")
    return Outcome("PASS", actual)


def selective_evidence(results):
    run = next((row["actual"] for row in results if row["id"] == "TEST-001"), None) or {}
    synthetic = "test_auditor.AuditorTests.test_selective_cache_invalidation"
    passed = synthetic in run.get("passed_tests", [])
    return Outcome("MANUAL_REVIEW", {"reported_seconds": 2.98, "manual": "phb",
                   "synthetic_test": synthetic, "synthetic_verified_this_run": passed},
                   ("La prueba sintética conserva la receta del otro manual y reutiliza geometría. " if passed else "") +
                   "La medición histórica carece de huellas anteriores y posteriores por manual.")


def checks(ctx, results):
    yield Check("TEST-001", "Resultados de las pruebas automatizadas", "Pruebas", "high", "Cero fallos",
                "Informe local de unittest", lambda: check_tests(ctx))
    yield Check("PER-001", "Latencia, planes y estabilidad de consultas", "Rendimiento", "informative",
                "Cinco mediciones por consulta", "perf_counter y EXPLAIN QUERY PLAN", lambda: queries(ctx))
    if ctx.config["schema"] >= 5 and ctx.phase not in ("01C2B","01C3A"):
        yield Check("PER-002", "Caché, cambio de receta e idempotencia registrada", "Rendimiento", "medium",
                    "Caché reutilizada, receta invalidada y repetición con la misma revisión",
                    "pdf_run_page y registros locales de ejecuciones", lambda: cache_evidence(ctx))
        if ctx.revision:
            yield Check("PER-003", "Invalidación selectiva por manual", "Rendimiento", "medium",
                        "Ejecución que cambia solo la selección indicada y conserva las demás recetas",
                        "Historial de rendimiento y revisión 01C.2A",
                        lambda: selective_evidence(results))
