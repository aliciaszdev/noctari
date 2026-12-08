import hashlib
import json
import sqlite3
import errno
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter


AUDITOR = Path(__file__).resolve().parents[1]
DATA = AUDITOR.parent
ROOT = DATA.parent
STATES = ("PASS", "FAIL", "WARNING", "SKIPPED", "MANUAL_REVIEW", "EXECUTED", "SUPERSEDED")
SEVERITIES = ("critical", "high", "medium", "low", "informative")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def records(connection, sql, parameters=()):
    return [dict(row) for row in connection.execute(sql, parameters)]


def readonly(path, *, seal=True):
    if not path.is_file():
        raise FileNotFoundError(errno.ENOENT, "No se encontró la base SQLite", path)
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA temp_store=MEMORY")
    connection.execute("BEGIN")
    if seal:
        connection.execute("PRAGMA query_only=ON")
    return connection


@dataclass(frozen=True)
class Check:
    id: str
    description: str
    category: str
    severity: str
    expected: object
    evidence: str
    evaluate: object
    modes: tuple = ("full",)


@dataclass
class Outcome:
    status: str
    actual: object
    explanation: str = ""


def expect(actual, expected, explanation="El resultado difiere de la referencia."):
    return Outcome("PASS" if actual == expected else "FAIL", actual,
                   "" if actual == expected else explanation)


def clear_or_review(actual, explanation):
    return Outcome("MANUAL_REVIEW" if actual else "PASS", actual, explanation if actual else "")


def run_check(check, mode, severities):
    start = perf_counter()
    if mode not in check.modes or (severities and check.severity not in severities):
        result = Outcome("SKIPPED", None, "Excluido por el modo o el filtro de gravedad.")
    else:
        try:
            result = check.evaluate()
        except FileNotFoundError as error:
            result = Outcome("SKIPPED", None, f"Falta un insumo: {error.filename or error}.")
        except (sqlite3.Error, ValueError, KeyError, OSError) as error:
            result = Outcome("FAIL", None, f"{type(error).__name__}: {error}")
    return {
        "id": check.id, "description": check.description, "category": check.category,
        "severity": check.severity, "expected": check.expected, "evidence": check.evidence,
        "seconds": round(perf_counter() - start, 6), **asdict(result),
    }


def decision(results, restricted):
    if any(row["status"] == "FAIL" and row["severity"] in ("critical", "high") for row in results):
        return "Bloqueada", 2
    if restricted or any(row["status"] in ("MANUAL_REVIEW", "SKIPPED") for row in results):
        return "Pendiente de comprobaciones manuales", 3
    if any(row["status"] in ("WARNING", "FAIL") for row in results):
        return "Apta con observaciones", 0
    return "Apta para revisión", 0
