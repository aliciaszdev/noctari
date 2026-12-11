import hashlib
from contextlib import closing

from core.model import DATA, Check, Outcome, digest, expect, readonly, records


FAST = ("quick", "full", "regression")


def quote(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def schema(db, alias):
    entries = records(db, f"""SELECT type,name,tbl_name,sql FROM {alias}.sqlite_schema
                              WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name""")
    for row in entries:
        if row["type"] in ("table", "view"):
            row["columns"] = records(db, f'PRAGMA {alias}.table_xinfo({quote(row["name"])})')
        elif row["type"] == "index":
            row["columns"] = records(db, f'PRAGMA {alias}.index_xinfo({quote(row["name"])})')
    return {(r["type"], r["name"]): r for r in entries}


def migrations(db, policy, last):
    expected = {key: sha for key, sha in policy["migrations"].items() if int(key) <= last}
    installed = {str(r[0]): r[1] for r in db.execute("SELECT version,sha256 FROM migration")}
    files = {str(int(path.name.split("_")[0])): hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
             for path in (DATA / "Migraciones").glob("[0-9][0-9][0-9]_*.sql")
             if int(path.name.split("_")[0]) <= last}
    return Outcome("PASS" if installed == files == expected else "FAIL",
                   {"installed": installed, "disk": files},
                   "" if installed == files == expected else "La base, el código SQL y las huellas congeladas difieren.")


def schema_change(old, new):
    return {
        "added": [new[key] for key in sorted(new.keys() - old.keys())],
        "removed": [old[key] for key in sorted(old.keys() - new.keys())],
        "changed": [{"before": old[key], "after": new[key]} for key in sorted(old.keys() & new.keys())
                    if old[key] != new[key]],
    }


def row_differences(db, name, columns, *, unique=True, predicate="", current_filter=""):
    fields = ",".join(quote(field) for field in columns)
    if unique:
        selection = f"SELECT {fields} FROM {{database}}.{quote(name)} {predicate}"
    else:
        selection = f"SELECT {fields},count(*) FROM {{database}}.{quote(name)} {predicate} GROUP BY {fields}"
    old = selection.format(database="baseline")
    live = selection.format(database="main")
    if current_filter:
        live = live.replace(f"main.{quote(name)} ", f"main.{quote(name)} {current_filter} ",1)
    return {
        key: db.execute(f"SELECT count(*) FROM ({left} EXCEPT {right})").fetchone()[0]
        for key, left, right in (("only_in_baseline", old, live), ("only_in_database", live, old))
    }


def compare(ctx, kind):
    with closing(readonly(ctx.path)) as db:
        db.execute("ATTACH DATABASE ? AS baseline", (ctx.baseline.resolve().as_uri() + "?mode=ro",))
        old, new = schema(db, "baseline"), schema(db, "main")
        changes = schema_change(old, new)
        if kind == "schema":
            additions = [row["name"] for row in changes["added"]]
            prefixes = {"01B": ("source_review", "manual_inventory", "open5e_", "issue_resolution"),
                        "01C1": ("identity_", "canonical_"), "01C2": ("pdf_",),
                        "01C2A": ("pdf_review_", "pdf_revision"), "01C2B": (), "01C3A": ()}
            unexpected = [name for name in additions if not name.startswith(prefixes[ctx.phase])]
            # 01B changed some definitions as part of the expansion. Enumerate rather than waive them.
            bad = bool(unexpected or changes["removed"] or changes["changed"])
            status = "WARNING" if bad and ctx.phase == "01B" else "FAIL" if bad else "PASS"
            changes["unexpected_additions"] = unexpected
            return Outcome(status, changes, "Se detectaron cambios de esquema fuera del prefijo de fase." if bad else "")
        differences = {}
        for (structure, name), table in old.items():
            if structure != "table" or name == "migration":
                continue
            # 01B amplía el catálogo. Las versiones activas previas deben seguir presentes.
            if ctx.phase == "01B" and name != "entity_version":
                continue
            if (structure, name) not in new:
                differences[name] = {"missing_table": True}
                continue
            columns = [c["name"] for c in table["columns"] if c["hidden"] != 1]
            if any(field not in {c["name"] for c in new[structure, name]["columns"]} for field in columns):
                differences[name] = {"missing_columns": columns}
                continue
            predicate = "WHERE active" if ctx.phase == "01B" else ""
            current_filter = ""
            if ctx.phase in ("01C2B","01C3A") and (name=="pdf_revision" or name.startswith("pdf_review_")):
                field = "id" if name=="pdf_revision" else "revision_id"
                current_filter = f"WHERE {field} IN (SELECT id FROM baseline.pdf_revision)"
            differences[name] = row_differences(db, name, columns,
                                                unique=any(c["pk"] for c in table["columns"]), predicate=predicate,
                                                current_filter=current_filter)
        bad = any(row.get("missing_table") or row.get("missing_columns") or row["only_in_baseline"] or
                  (ctx.phase != "01B" and row["only_in_database"]) for row in differences.values())
        return Outcome("FAIL" if bad else "PASS", differences,
                       "Hay filas históricas ausentes o diferentes." if bad else "")


def baseline_check(ctx):
    with closing(readonly(ctx.baseline)) as db:
        actual = {"integrity": db.execute("PRAGMA integrity_check").fetchone()[0],
                  "foreign_key_violations": len(records(db, "PRAGMA foreign_key_check")),
                  "sha256": digest(ctx.baseline), "bytes": ctx.baseline.stat().st_size,
                  "revision_sha": None}
    if ctx.revision:
        actual["revision_sha"] = ctx.main.execute("SELECT baseline_sha FROM pdf_revision WHERE id=?",
                                                  (ctx.revision,)).fetchone()[0]
    wanted = ctx.config.get("baseline_sha") or actual["revision_sha"]
    hashes = [value for value in (wanted, actual["revision_sha"]) if value]
    ok = actual["integrity"] == "ok" and not actual["foreign_key_violations"] and all(
        actual["sha256"] == value for value in hashes)
    if not ok:
        return Outcome("FAIL", actual, "El respaldo tiene anomalías o no coincide con la huella declarada.")
    if not hashes:
        return Outcome("WARNING", actual, "La fase no dispone de huella previa congelada para este respaldo.")
    return Outcome("PASS", actual)


def checks(ctx):
    def add(key, description, expected, evaluate, modes=("full",)):
        return Check(f"INT-{key}", description, "Integridad", "critical", expected, "SQLite y migraciones", evaluate, modes)

    def sqlite_integrity():
        pragma = "quick_check" if ctx.mode == "quick" else "integrity_check"
        return expect([row[0] for row in ctx.main.execute(f"PRAGMA {pragma}")], ["ok"])

    yield add("001", "Integridad SQLite", ["ok"], sqlite_integrity, FAST)
    yield add("002", "Referencias de claves foráneas", [],
              lambda: expect(records(ctx.main, "PRAGMA foreign_key_check"), []), FAST)
    yield add("003", "SHA-256 de las migraciones instaladas y SQL en disco",
              {k: v for k, v in ctx.policy["migrations"].items() if int(k) <= ctx.config["schema"]},
              lambda: migrations(ctx.main, ctx.policy, ctx.config["schema"]), FAST)
    if ctx.baseline:
        yield add("004", "Integridad y huella de la copia", ctx.config.get("baseline_sha", "Copia íntegra"),
                  lambda: baseline_check(ctx))
        yield add("005", "Conservación de registros en ambos sentidos",
                  "01B: ninguna versión activa previa perdida" if ctx.phase == "01B" else "Cero diferencias por tabla",
                  lambda: compare(ctx, "rows"))
        yield add("006", "Estructuras, columnas, vistas e índices",
                  "Conservar el esquema anterior y limitar las adiciones a la fase", lambda: compare(ctx, "schema"))
