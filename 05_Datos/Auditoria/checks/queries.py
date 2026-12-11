import re
import sqlite3
from contextlib import closing

from core.model import DATA, Check, Outcome, expect, readonly


def statements(text):
    query = ""
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("--") or (not query and not line.strip()):
            continue
        query += line
        if sqlite3.complete_statement(query):
            yield query.strip()
            query = ""
    if query.strip():
        raise ValueError("Hay una sentencia SQL incompleta.")


def scoped_connection(ctx):
    db = readonly(ctx.path, seal=False)
    try:
        for view in ctx.scoped_views():
            db.execute(view)
        db.execute("PRAGMA query_only=ON")
    except sqlite3.Error:
        db.close()
        raise
    return db


def execute(db, statement):
    # La lista de PRAGMA de inspección es cerrada. query_only y mode=ro protegen SQLite.
    if not (re.match(r"^(SELECT|WITH)\b", statement, re.I) or re.fullmatch(
            r"PRAGMA (integrity_check|foreign_key_check)\s*;", statement, re.I)):
        raise ValueError("Sentencia fuera del repertorio de solo lectura.")
    cursor = db.execute(statement)
    return {"columns": [column[0] for column in cursor.description], "rows": [list(row) for row in cursor]}


LABELS_01C2A = (
    "Inventario de revisiones", "Conservación del catálogo y piloto previo", "Clasificación de páginas",
    "Páginas señaladas anteriormente", "Candidatos por categoría y etapa", "Candidatos con localizador",
    "Incidencias abiertas por código y gravedad", "Incidencias con candidato y página",
    "Críticas sin bloqueo", "Velocidad y acciones de criaturas de regresión", "Dotes, trasfondos y sintonización",
    "Papeles de daño y reconstrucciones de conjuros", "Estados de celdas por tabla",
    "Celdas de progresión y Escuela de los Susurros", "Propietarios propuestos de tablas",
    "Vínculos propuestos o ambiguos", "Referencias a identidades canónicas inexistentes",
    "Propiedad de bloques de la muestra", "Localizadores de la muestra documental",
    "Evidencias con ruta de campo inexistente", "Evidencias situadas en otro manual o ejemplar",
    "Migraciones registradas", "Integridad SQLite mediante SQL", "Claves foráneas mediante SQL",
)


def checks(ctx):
    phase = "01C2A" if ctx.phase in ("01C2B","01C3A") else ctx.phase
    path = DATA / "Validaciones" / f"AUDITORIA_{phase}.sql"
    sql = list(statements(path.read_text(encoding="utf-8-sig")))
    if phase == "01C2A" and len(sql) != len(LABELS_01C2A):
        raise ValueError("El inventario SQL de AUD-01C2A debe contener 24 sentencias.")
    for number, statement in enumerate(sql, 1):
        expected = None
        if statement == "PRAGMA integrity_check;" or (phase == "01C2A" and number == 23):
            expected = [["ok"]]
        elif (statement == "PRAGMA foreign_key_check;" or
              phase == "01C2A" and number in (9, 17, 20, 21) or
              ctx.phase == "01C2" and "NOT EXISTS(SELECT 1 FROM canonical_entity" in statement or
              ctx.phase == "01C1" and "ON b.historical_id=a.canonical_id" in statement):
            expected = []
        name = LABELS_01C2A[number - 1] if phase == "01C2A" else f"Consulta histórica {number:02}"

        def evaluate(query=statement, target=expected):
            if ctx.sql is None:
                ctx.sql = ctx.stack.enter_context(closing(scoped_connection(ctx)))
            data = execute(ctx.sql, query)
            data["row_count"] = len(data["rows"])
            data["sql"] = query
            if target is None:
                return Outcome("EXECUTED", data, "Consulta descriptiva ejecutada.")
            outcome = expect(data["rows"], target)
            return Outcome(outcome.status, data, outcome.explanation)

        yield Check(f"{ctx.phase}-SQL-{number:02}", name, "Consultas SQL",
                    "critical" if expected is not None else "informative",
                    expected if expected is not None else "Resultado descriptivo",
                    path.name, evaluate)
