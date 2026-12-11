import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "05_Datos/Auditoria"))

from audit import Audit
from checks.eligibility import REQUIRED, assess, audit_profiles
from checks.integrity import row_differences, schema, schema_change
from checks.queries import execute, scoped_connection, statements
from checks.regression import match, read_reference, verify_failed_are_reviewed
from checks.repository import private_path
from core.model import Check, Outcome, decision, readonly, run_check
from core.reporting import regression_summary, review_sql, short_value


class AuditorTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_mass_sample_requires_failed_profiles_to_be_isolated(self):
        result = {"id":"01C3A-REG-01","status":"FAIL",
                  "actual":{"name":"Muestra","after":{"status":"extracted"}}}
        self.assertEqual(verify_failed_are_reviewed([result],("01C3A-REG-",)).status,"FAIL")
        result["actual"]["after"]["status"] = "review_pending"
        self.assertEqual(verify_failed_are_reviewed([result],("01C3A-REG-",)).status,"PASS")

    def create_db(self, filename, script):
        path = self.root / filename
        with closing(sqlite3.connect(path)) as db:
            db.executescript(script)
        return path

    def test_sql_fails_closed_even_for_writable_cte(self):
        path = self.create_db("readonly.sqlite", "CREATE TABLE t(id); INSERT INTO t VALUES(1);")
        before = path.read_bytes()
        with closing(readonly(path)) as db:
            expected = {"columns": ["id"], "rows": [[1]]}
            self.assertEqual(execute(db, "SELECT id FROM t;"), expected)
            for sql in ("DELETE FROM t;", "PRAGMA query_only=0;", "ATTACH DATABASE 'other.db' AS other;"):
                with self.assertRaises(ValueError):
                    execute(db, sql)
            with self.assertRaises(sqlite3.OperationalError):
                execute(db, "WITH ids AS (SELECT id FROM t) DELETE FROM t WHERE id IN (SELECT id FROM ids);")
        self.assertEqual(path.read_bytes(), before)

    def test_historical_query_inventory_has_24_statements(self):
        path = ROOT / "05_Datos/Validaciones/AUDITORIA_01C2A.sql"
        queries = list(statements(path.read_text(encoding="utf-8")))
        self.assertEqual(len(queries), 24)
        self.assertEqual(queries[-2:], ["PRAGMA integrity_check;", "PRAGMA foreign_key_check;"])

    def test_preservation_detects_both_directions_and_duplicate_multiplicity(self):
        old = self.create_db("old.sqlite", "CREATE TABLE t(x); INSERT INTO t VALUES(1),(1),(2);")
        live = self.create_db("live.sqlite", "CREATE TABLE t(x); INSERT INTO t VALUES(1),(3);")
        with closing(readonly(live)) as db:
            db.execute("ATTACH DATABASE ? AS baseline", (old.as_uri() + "?mode=ro",))
            self.assertEqual(row_differences(db, "t", ["x"], unique=False),
                             {"only_in_baseline": 2, "only_in_database": 2})

    def test_schema_detects_column_view_and_index_changes(self):
        old = self.create_db("old.sqlite", "CREATE TABLE t(x); CREATE VIEW results AS SELECT x FROM t; CREATE INDEX i ON t(x);")
        live = self.create_db("live.sqlite", "CREATE TABLE t(x,y); CREATE VIEW results AS SELECT y FROM t; CREATE INDEX i ON t(y);")
        with closing(readonly(live)) as db:
            db.execute("ATTACH DATABASE ? AS baseline", (old.as_uri() + "?mode=ro",))
            diff = schema_change(schema(db, "baseline"), schema(db, "main"))
            self.assertEqual({r["before"]["type"] for r in diff["changed"]}, {"table", "view", "index"})

    def test_document_views_isolate_revision_manual_and_category(self):
        path = self.create_db("scope.sqlite", """
            CREATE TABLE pdf_review_candidate_page(revision_id,source_id,category,id);
            INSERT INTO pdf_review_candidate_page VALUES('r1','phb','spell','a'),('r1','phb','feat','b'),
              ('r2','phb','spell','a'),('r1','dmg','spell','c');
            CREATE TABLE pdf_review_page(revision_id,source_id,page_id);
            INSERT INTO pdf_review_page VALUES('r1','phb',100),('r2','phb',100),('r1','dmg',200);
            CREATE TABLE pdf_review_issue(revision_id,candidate_id);
            INSERT INTO pdf_review_issue VALUES('r1','a'),('r1','b'),('r2','a');
        """)
        audit = SimpleNamespace(path=path, args=SimpleNamespace(manual="phb", category="spell"),
                                revision="r1", document_filter=True)
        audit.scoped_views = lambda: Audit.scoped_views(audit)
        with closing(scoped_connection(audit)) as db:
            self.assertEqual([tuple(r) for r in db.execute("SELECT id FROM pdf_review_candidate_page")], [("a",)])
            self.assertEqual([tuple(r) for r in db.execute("SELECT * FROM pdf_review_issue")], [("r1", "a")])
            self.assertEqual([tuple(r) for r in db.execute("SELECT page_id FROM pdf_review_page")], [(100,)])

    def test_checks_report_omissions_and_failures_separately(self):
        check = Check("A", "A", "Integridad", "high", True, "fixture", lambda: Outcome("FAIL", False))
        omitted = run_check(check, "quick", [])
        failed = run_check(check, "full", [])
        self.assertEqual(omitted["status"], "SKIPPED")
        self.assertEqual(decision([omitted], False), ("Pendiente de comprobaciones manuales", 3))
        self.assertEqual(decision([omitted, failed], False), ("Bloqueada", 2))
        self.assertEqual(decision([dict(failed, severity="low")], False), ("Apta con observaciones", 0))

    def test_reference_is_not_accepted_when_missing_or_changed(self):
        ctx = SimpleNamespace(references=self.root, policy={
            "references": {"01C2A": {"file": "local.json", "sha256": "0" * 64, "cases": 1}}
        })
        self.assertEqual(read_reference(ctx, "01C2A")[1].status, "SKIPPED")
        (self.root / "local.json").write_text('{"cases":[]}', encoding="utf-8")
        reference, result = read_reference(ctx, "01C2A")
        self.assertIsNone(reference)
        self.assertEqual(result.status, "FAIL")

    def test_regression_normalization_is_field_specific(self):
        self.assertTrue(match("0.5", "equals", "1/2", "challenge_rating"))
        self.assertFalse(match("3.0", "equals", "3", "duration"))
        self.assertFalse(match("[nstantáneo", "equals", "Instantáneo"))
        self.assertTrue(match([{"action": "Mordisco"}], "has", "mordisco"))
        self.assertFalse(match(True, "equals", 1))

    def test_positive_and_negative_denominators_are_distinct(self):
        rows = [{"id":f"01C2B-REG-I{i:02}","actual":{"group":"muestra",
                 "expected_present":expected,"after":{"found":int(found),"fields":[]},"before":None}}
                for i,(expected,found) in enumerate(((True,True),(True,False),(False,True),(False,False)),1)]
        counts = regression_summary({"checks":rows})["01C2B / muestra"]
        self.assertEqual([counts[key] for key in ("positive","negative","true_positive","false_negative",
                                                 "true_negative","false_positive")],[2,2,1,1,1,1])

    def test_partial_or_high_field_cannot_be_eligible(self):
        candidate = {"category":"tool","status":"partial","flags":[],"resolution":"proposed","fields":{"price":1}}
        evidence = {"price":[{"state":"contrasted","confidence":"documented"}]}
        for status in ("extracted","partial","review_pending"):
            result = assess(candidate | {"status":status},evidence,[],identity_confirmed=True)
            self.assertEqual(result["incorporation"],"excluded")
        ready = candidate | {"status":"eligible"}
        self.assertEqual(assess(ready,evidence,[],identity_confirmed=True)["incorporation"],"eligible")
        self.assertEqual(assess(ready,evidence,[])["incorporation"],"excluded")
        finding = {"severity":"high","field":"price","code":"ambiguous"}
        blocked = assess(ready,evidence,[finding],identity_confirmed=True)
        self.assertFalse(blocked["field_quality"]["price"]["eligible"])
        self.assertEqual(blocked["incorporation"],"excluded")
        self.assertEqual(assess(ready,evidence,[],[{"state":"ambiguous"}],
                                identity_confirmed=True)["incorporation"],"excluded")

    def test_quality_accepts_revision_bound_reviews_without_writing_staging(self):
        path = self.create_db("quality.sqlite", """
            CREATE TABLE pdf_review_candidate_page(revision_id,source_id,physical,ordinal,id,name,
                category,kind,bbox,fields,flags,provenance,status,resolution,canonical_id,origin_version_id);
            CREATE TABLE pdf_review_field(candidate_id,path,sequence,state,confidence);
            CREATE TABLE pdf_review_issue(id,candidate_id,severity,code,field,status);
            CREATE TABLE canonical_entity(id,category,scope);
            CREATE TABLE canonical_record(version_id,active,canonical_id);
            INSERT INTO canonical_entity VALUES ('spell:parent','spell','official'), ('summon:child','summon','official');
            INSERT INTO canonical_record VALUES (42,1,'spell:parent');
        """)
        manifest = self.root / "adjudications.json"
        parent_fields = dict.fromkeys(REQUIRED["spell"], "fixture")
        child_fields = dict.fromkeys(REQUIRED["summon"], "fixture") | {"spell_heading":"Parent"}
        references = {}
        with closing(sqlite3.connect(path)) as setup:
            for identifier, category, fields, origin in (
                ("child", "summon", child_fields, None), ("parent", "spell", parent_fields, 42),
            ):
                canonical = f"{category}:{identifier}"
                setup.execute("""INSERT INTO pdf_review_candidate_page VALUES
                    ('r1','phb',1,1,?,? ,?,'entry','[]',?,'[]','{}','extracted','proposed',?,?)""",
                              (identifier,identifier,category,json.dumps(fields),canonical,origin))
                setup.executemany("INSERT INTO pdf_review_field VALUES (?, ?, 1, 'observed', 'native')",
                                  [(identifier,field) for field in fields])
                references[identifier] = {
                    "reviewer":"Fixture", "reference":"Edición de prueba, p. 1",
                    "identity":{"canonical_id":canonical,"reference":"Identidad de prueba"},
                    "fields":{field:{"value":fields[field],"sequences":[1],"reference":"p. 1"}
                              for field in REQUIRED[category]},
                    "dependencies":{},
                }
            setup.commit()
        references["child"]["dependencies"]["documentary_owner"] = {"target":"parent","reference":"p. 1"}
        references["parent"]["dependencies"]["origin_version"] = {"target":42,"reference":"p. 1"}
        before = path.read_bytes()
        with closing(readonly(path)) as db:
            ctx = SimpleNamespace(main=db, db=db, revision="r1", in_scope=lambda *_: True,
                                  args=SimpleNamespace(adjudications=None))
            self.assertEqual(audit_profiles(ctx).actual["summary"]["incorporation"], {"excluded":2})
            ctx.args.adjudications = manifest
            manifest.write_text(json.dumps({"revision":"r1","candidates":references}),encoding="utf-8")
            audited = audit_profiles(ctx).actual
            self.assertEqual(audited["summary"]["incorporation"], {"eligible":2})
            self.assertEqual(audited["summary"]["documentary_extraction"], {"extracted":2})
            self.assertEqual(audited["distribution"]["total"]["diagnoses"], {"eligible":2})
            del references["parent"]["dependencies"]["origin_version"]
            manifest.write_text(json.dumps({"revision":"r1","candidates":references}),encoding="utf-8")
            self.assertEqual(audit_profiles(ctx).actual["summary"]["incorporation"], {"excluded":2})
            references["parent"]["fields"]["level"]["value"] = "stale"
            manifest.write_text(json.dumps({"revision":"r1","candidates":references}),encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no coinciden"):
                audit_profiles(ctx)
            manifest.write_text(json.dumps({"revision":"another","candidates":references}),encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exactamente la revisión"):
                audit_profiles(ctx)
        self.assertEqual(path.read_bytes(), before)

    def test_review_sql_retains_rows_but_redacts_prose(self):
        sensitive = "Capítulo privado <script>Texto extenso</script>"
        report = {"checks": [{"id": "01C2A-SQL-06", "description": "fixture", "status": "PASS", "seconds": 0.1,
                             "expected": [], "actual": {"columns": ["physical", "raw"], "row_count": 1,
                                                        "rows": [[19, sensitive]]}}]}
        external = "\n".join(review_sql(report))
        self.assertIn("| 19 |", external)
        self.assertIn("1 filas obtenidas", external)
        self.assertNotIn(sensitive, external)
        self.assertEqual(short_value("2d8+4"), "2d8+4")

    def test_private_paths_include_generated_formats_and_protect_bibliography_exception(self):
        self.assertTrue(private_path("05_Datos/Auditoria/reports/run/audit.json"))
        self.assertTrue(private_path("X/AUDIT_REVIEW_01C2A.md"))
        self.assertTrue(private_path("05_Datos/backups/copy.sqlite"))
        self.assertFalse(private_path("05_Datos/Informes/pending_manuals.csv"))
        self.assertFalse(private_path("05_Datos/Auditoria/templates/panel.html"))

    def test_selective_cache_invalidation(self):
        sys.path.insert(0, str(ROOT / "05_Datos/Importadores"))
        import pymupdf
        import pdf_stage
        from common import connect, migrate, register

        books = {}
        for manual in ("phb", "dmg"):
            path = self.root / f"{manual}.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page(width=400, height=500)
                page.insert_text((44, 58), f"Referencia sintética {manual}")
                pdf.save(path)
            books[manual] = {"id": manual, "page_offset": None}, path, None

        def selected_manuals(_, selected):
            return (data for key, data in books.items() if not selected or key in selected)

        def recipes(db):
            return {r[0]: tuple(r[1:]) for r in db.execute("""SELECT d.source_id,r.fingerprint,r.run_id,r.candidate_count
                FROM pdf_recipe r JOIN pdf_document d ON d.id=r.document_id""")}

        path = self.root / "isolated.sqlite"
        with closing(connect(path)) as db, patch.multiple(
                pdf_stage, ROOT=self.root, manuals=selected_manuals, PILOT={key: [(1, 1)] for key in books}):
            migrate(db)
            with db:
                register(db)
            first = pdf_stage.run(db, path, "pilot", report_folder=self.root)
            before = recipes(db)
            with patch.object(pdf_stage, "PILOT_QUALITY", "synthetic_change"):
                selective = pdf_stage.run(db, path, "pilot", ("phb",), report_folder=self.root)
                changed = recipes(db)
                repeat = pdf_stage.run(db, path, "pilot", ("phb",), report_folder=self.root)
            self.assertEqual(set(first["documents"]), {"phb", "dmg"})
            self.assertEqual(set(selective["documents"]), {"phb"})
            self.assertEqual(selective["documents"]["phb"]["cached_pages"], 1)
            self.assertFalse(selective["documents"]["phb"]["specialized"]["cached"])
            self.assertNotEqual(before["phb"], changed["phb"])
            self.assertEqual(before["dmg"], changed["dmg"])
            self.assertTrue(repeat["documents"]["phb"]["specialized"]["cached"])
            self.assertEqual(changed, recipes(db))
