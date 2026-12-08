import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"05_Datos/Importadores"))

from common import DATA, DATABASE, ORIGINALS, connect, decode, migrate, register
from enrich import save
from external_review import Batch, canonical, spanish_text
from licensed_rules import headings, table_rows
from phase01b import field_state, profile_status, COMPLETE, NOT_APPLICABLE, UNKNOWN


class EnrichmentTests(unittest.TestCase):
    def test_external_comparison_preserves_content(self):
        self.assertEqual(canonical({"name":"A\r\nB","url":"/legacy"}),{"name":"A\nB"})
        self.assertTrue(spanish_text("Una criatura puede lanzar el conjuro durante su turno."))
        self.assertFalse(spanish_text("The creature can use this spell during its turn."))

    def test_markdown_sections_and_tables(self):
        text = "# Example\n\n| Item | Cost |\n|---|---|\n| A | 1 gp |\n\n## Other\nOther text."
        sections = list(headings(text))
        self.assertEqual([x[1] for x in sections],["Example","Other"])
        self.assertEqual(list(table_rows(sections[0][2])),[{"Item":"A","Cost":"1 gp"}])

    def test_completeness_does_not_infer_absence(self):
        self.assertEqual(field_state({},"skills"),UNKNOWN)
        self.assertEqual(field_state({"skills":None},"skills"),UNKNOWN)
        self.assertEqual(field_state({"skills":[]},"skills"),NOT_APPLICABLE)
        self.assertEqual(field_state({"skills":{"history":1}},"skills"),COMPLETE)

    def test_enrichment_batch_is_idempotent(self):
        with tempfile.TemporaryDirectory() as scratch, closing(connect(Path(scratch)/"test.sqlite")) as db:
            migrate(db)
            with db:
                register(db)
            batch = Batch("dndb")
            batch.add("class:fixture","fixture","local",{"name":"Fixture"},"Fixture")
            batch.note("local","fixture","class",{"name":"Fixture"},"entity","Test",entity="class:fixture")
            index = SimpleNamespace(by_external={},by_url={})
            self.assertEqual(save(db,batch,index)["status"],"complete")
            self.assertEqual(save(db,batch,index)["status"],"unchanged")
            self.assertEqual(db.execute("SELECT count(*) FROM source_review").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT count(*) FROM entity_version").fetchone()[0],1)


@unittest.skipUnless(DATABASE.exists(),"requiere la compilación real")
class EnrichmentIntegration(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(connect(DATABASE,readonly=True)))
        if not self.db.execute("SELECT 1 FROM sqlite_schema WHERE name='source_review'").fetchone():
            self.skipTest("requiere completar la ampliación 01B")

    def test_all_rows_of_baseline_snapshots_have_a_verdict(self):
        for source in ("bits-archive","magical20","open5e-data"):
            totals = [decode(path) for path in (ORIGINALS/source).glob("*.json")]
            expected = sum(len(values) for values in totals if isinstance(values,list))
            found = self.db.execute("SELECT count(*) FROM source_review WHERE source_id=?",(source,)).fetchone()[0]
            self.assertEqual(found,expected,source)

    def test_open5e_components_have_typed_owners(self):
        expected = len(decode(ORIGINALS/"open5e-data/ClassFeatureItem.json"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM open5e_feature_levels").fetchone()[0],expected)
        self.assertGreater(self.db.execute("SELECT count(*) FROM open5e_creature_resources").fetchone()[0],0)
        self.assertFalse(self.db.execute("PRAGMA foreign_key_check").fetchall())

    def test_manual_inventory_and_local_profile(self):
        self.assertEqual(self.db.execute("SELECT count(DISTINCT source_id) FROM manual_inventory").fetchone()[0],6)
        row = self.db.execute("""SELECT count(*) FROM entity_version v JOIN action a ON a.version_id=v.id
            WHERE v.source_id='mm' AND v.entity_id='creature:aboleth' AND v.active AND a.phase='legendary_action'""").fetchone()[0]
        self.assertGreater(row,0)
        self.assertIn("creature:aboleth",{r["id"] for r in profile_status(self.db) if r["basic"]})

    def test_official_bilingual_nomenclature_has_references(self):
        names = self.db.execute("SELECT name_es,name_en FROM current_entity WHERE id='race:mpmm-cambiante'").fetchone()
        self.assertEqual(tuple(names),("Cambiante","Shifter"))
        source = self.db.execute("""SELECT json_extract(payload,'$.edition_source') FROM entity_version
            WHERE source_id='dndb' AND active AND entity_id='race:mpmm-cambiante'""").fetchone()
        self.assertEqual(source[0],"mpmm")

    def test_version_01_is_retained(self):
        path = DATA/"Backups/antes-fase-01b.sqlite"
        if not path.exists():
            self.skipTest("requiere copia de fase 01")
        with closing(connect(path,readonly=True)) as baseline:
            expected = {tuple(r) for r in baseline.execute("SELECT source_id,external_id,digest FROM entity_version WHERE active")}
        current = {tuple(r) for r in self.db.execute("SELECT source_id,external_id,digest FROM entity_version WHERE active")}
        self.assertFalse(expected-current)
