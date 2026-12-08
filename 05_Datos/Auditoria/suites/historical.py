from core.model import Check, Outcome, clear_or_review, expect, records
from checks.integrity import FAST


COUNTS = {
    "01": (3905, 523, 7317, 10227, 91071, 50, 18, 3337),
    "01B": (5673, 672, 12547, 11877, 122035, 51, 19, 3129),
    "01C1": (5618, 847, 12547, 11877, 122035, 51, 19, 3129),
}


def inventory(ctx):
    view = "current_entity" if ctx.phase in ("01", "01B") else "canonical_entity"
    identities, bilingual = ctx.main.execute(
        f"SELECT count(*),sum(name_es IS NOT NULL AND name_en IS NOT NULL) FROM {view}"
    ).fetchone()
    totals = [identities, bilingual]
    for relation in ("entity_version WHERE active", "relation", "field_evidence", "mechanic", "mechanic_case", "issue WHERE active"):
        totals.append(ctx.main.execute(f"SELECT count(*) FROM {relation}").fetchone()[0])
    return dict(zip(("identities", "bilingual", "active_versions", "relations", "evidence", "mechanics",
                     "mechanical_cases", "open_issues"), totals))


def catalog(ctx):
    target_phase = ctx.phase if ctx.phase in COUNTS else "01C1"
    expected = dict(zip(("identities", "bilingual", "active_versions", "relations", "evidence", "mechanics",
                         "mechanical_cases", "open_issues"), COUNTS[target_phase]))
    yield Check("CAT-001", "Inventario histórico, bilingüismo, procedencia y mecánicas", "Catálogo", "high",
                expected, "Auditorías históricas versionadas", lambda: expect(inventory(ctx), expected), FAST)
    yield Check("CAT-002", "Fuentes con edición fuera de D&D 2014", "Catálogo", "critical", [],
                "source.edition", lambda: expect(records(ctx.main, "SELECT id,edition FROM source WHERE edition<>'2014'"), []), FAST)
    yield Check("CAT-003", "Incidencias de catálogo aún activas", "Catálogo", "medium", [],
                "issue por tipo y fuente",
                lambda: clear_or_review(records(ctx.main, """SELECT source_id,kind,count(*) AS total FROM issue
                   WHERE active GROUP BY source_id,kind ORDER BY source_id,kind"""),
                   "La revisión documental del catálogo requiere cotejo en su fase de adjudicación."))

    if ctx.config["schema"] >= 3:
        yield Check("CAT-004", "Resoluciones de ingestión auditables", "Catálogo", "high", 208, "issue_resolution",
                    lambda: expect(ctx.main.execute("SELECT count(*) FROM issue_resolution").fetchone()[0], 208))
        yield Check("CAT-005", "Inventario independiente de manuales por método", "Catálogo", "informative",
                    "Apariciones y cobertura conocida por método", "manual_inventory",
                    lambda: Outcome("PASS", records(ctx.main, """SELECT source_id,method,category,count(*) AS total
                    FROM manual_inventory GROUP BY source_id,method,category ORDER BY source_id,method,category""")))
    if ctx.config["schema"] >= 4:
        expected_identity = {"identity_redirect": 61, "identity_context": 53, "identity_name": 130,
                             "identity_configuration": 240, "identity_issue": 64, "entity": 5683,
                             "entity_version": 12600}
        yield Check("CAT-006", "Identidades originales, redirecciones, contextos y traducciones", "Catálogo", "high",
                    expected_identity, "Tablas canónicas y tablas originales",
                    lambda: expect({table: ctx.main.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                                    for table in expected_identity}, expected_identity), FAST)


def pilot(ctx):
    def pages():
        expected = ctx.policy["pages"]
        if ctx.args.manual:
            expected = {ctx.args.manual: expected[ctx.args.manual]}
        actual = records(ctx.db, """SELECT d.source_id,count(DISTINCT p.physical) AS pages
                         FROM pdf_document d LEFT JOIN pdf_page p ON p.document_id=d.id
                         GROUP BY d.source_id ORDER BY d.source_id""")
        return expect({row["source_id"]: row["pages"] for row in actual}, expected)

    def source_candidates():
        rows = records(ctx.db, """SELECT source_id,count(*) AS total FROM pdf_candidate_page
                                GROUP BY source_id ORDER BY source_id""")
        actual = {row["source_id"]: row["total"] for row in rows}
        expected = {k: v for k, v in ctx.policy["pilot_01c2"].items() if not ctx.args.manual or k == ctx.args.manual}
        if ctx.args.category:
            return Outcome("PASS", actual, "Inventario de la categoría seleccionada.")
        return expect(actual, expected)

    yield Check("PIL-001", "Cobertura física del piloto 01C.2", "Documentos", "high", ctx.policy["pages"],
                "pdf_document y pdf_page", pages, FAST)
    yield Check("PIL-002", "Candidatos del piloto por manual", "Documentos", "high", ctx.policy["pilot_01c2"],
                "pdf_candidate_page", source_candidates, FAST)
    yield Check("PIL-003", "Evidencias históricas del piloto", "Documentos", "high", 15738, "pdf_field",
                lambda: expect(ctx.main.execute("SELECT count(*) FROM pdf_field").fetchone()[0], 15738))
