import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "05_Datos/Importadores"))

from acquire import document_key
from common import DATA, DATABASE, connect, migrate, normalized, register
from import_data import load
from noctari import mechanics, search, snapshot
from normalize import Record
from reports import validate


class FixtureDatabase(unittest.TestCase):
    def setUp(self):
        self.temporary = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.temporary) / "test.sqlite"
        self.db = self.enterContext(closing(connect(self.path)))
        migrate(self.db)
        with self.db:
            register(self.db)
        self.index = SimpleNamespace(by_external={},by_url={})

    def example(self, name="Relámpago de prueba"):
        return Record("spell:fixture","spell","spell:fixture","synthetic.json","es",
                      {"level":1,"name":name,"concentration":"Sí","ritual":"falso"},name)

    def apply(self, records):
        return load(self.db,"phb",records,[],len(records),[],self.index)

    def test_migrations_reapply_without_changes(self):
        migrate(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM migration").fetchone()[0],1)
        self.assertTrue(validate(self.db)["ok"])

    def test_import_idempotence_and_accent_search(self):
        first = self.example()
        self.assertEqual(self.apply([first]),"complete")
        self.assertEqual(self.apply([first]),"unchanged")
        self.assertEqual(self.db.execute("SELECT count(*) FROM entity_version").fetchone()[0],1)
        self.assertEqual(search(self.path,"relampago","es",10,0)[0]["entity_id"],"spell:fixture")
        row = self.db.execute("SELECT concentration,ritual FROM spell").fetchone()
        self.assertEqual(tuple(row),(1,0))

    def test_rollback_retains_prior_version(self):
        self.apply([self.example()])
        with self.assertRaisesRegex(ValueError,"repetido"):
            self.apply([self.example("Versión nueva"),self.example("Duplicada")])
        self.assertEqual(search(self.path,"relampago","es",10,0)[0]["entity_id"],"spell:fixture")
        self.assertEqual(self.db.execute("SELECT count(*) FROM entity_version").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM import_run WHERE status='failed'").fetchone()[0],1)

    def test_reactivate_prior_version(self):
        for title in ("Nombre original","Nombre revisado","Nombre original"):
            self.assertEqual(self.apply([self.example(title)]),"complete")
        self.assertEqual(self.apply([self.example("Nombre original")]),"unchanged")
        self.assertEqual(self.db.execute("SELECT count(*) FROM entity_version").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM run_version").fetchone()[0],3)
        self.assertEqual(search(self.path,"original","es",10,0)[0]["name"],"Nombre original")
        self.assertFalse(search(self.path,"revisado","es",10,0))

    def test_preserves_foreign_keys(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO entity VALUES('foo:x','foo','x','official','es')")

    def test_backup_restorable(self):
        self.apply([self.example()])
        backup = Path(self.temporary)/"backup.sqlite"
        restored = Path(self.temporary)/"restored.sqlite"
        snapshot(self.path,backup)
        snapshot(backup,restored)
        self.assertEqual(search(restored,"relampago","es",10,0),search(self.path,"relampago","es",10,0))
        with self.assertRaises(FileExistsError):
            snapshot(backup,restored)

    def test_mechanics_schema_and_trigger_dispatch(self):
        mechanics(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM mechanic WHERE implementation<>'pending'").fetchone()[0],0)
        self.assertTrue(self.db.execute("SELECT 1 FROM mechanic_trigger WHERE event='reach_exit'").fetchone())

    def test_campaign_schema_is_separate(self):
        self.db.executescript((DATA/"Esquemas/campaign.sql").read_text(encoding="utf-8"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO actor_instance(id,campaign_id,name,mutable_state) VALUES('a','c','fixture','{}')")


class Integration(unittest.TestCase):
    def test_normalization_and_allowed_document_marker(self):
        self.assertEqual(normalized("Ímpetu, Ñandú"),"impetu nandu")
        self.assertEqual(document_key({"document":{"key":"srd-2014"}}),"srd-2014")
        self.assertNotEqual(document_key({"document":"srd-2024"}),"srd-2014")

    @unittest.skipUnless(DATABASE.exists(),"requiere la compilación real")
    def test_real_sources_and_core_profiles(self):
        with closing(connect(DATABASE,readonly=True)) as db:
            self.assertTrue(validate(db)["ok"])
            self.assertEqual(db.execute("SELECT count(*) FROM document d JOIN source s ON s.id=d.source_id WHERE s.kind='manual'").fetchone()[0],6)
            self.assertEqual(db.execute("""SELECT count(*) FROM (
                SELECT class_id FROM progression p JOIN entity_version v ON p.version_id=v.id
                WHERE v.active AND v.source_id='bits' AND p.subclass_id IS NULL
                GROUP BY class_id HAVING count(DISTINCT p.level)=20)""").fetchone()[0],12)
            self.assertTrue(db.execute("""SELECT 1 FROM creature c JOIN entity_version v ON v.id=c.version_id
                WHERE v.entity_id='creature:aboleth' AND c.hp=135 AND v.active""").fetchone())
            self.assertTrue(db.execute("""SELECT 1 FROM spell s JOIN entity_version v ON v.id=s.version_id
                WHERE v.entity_id='spell:thunderwave' AND s.level=1 AND v.active""").fetchone())
            self.assertTrue(db.execute("""SELECT 1 FROM relation r JOIN entity_version v ON v.id=r.version_id
                WHERE v.entity_id='spell:magic-missile' AND r.target_id='class:wizard' AND v.active""").fetchone())
            self.assertEqual(db.execute("""SELECT count(DISTINCT p.level) FROM progression p
                JOIN entity_version v ON v.id=p.version_id WHERE v.active AND p.class_id='class:artificer'""").fetchone()[0],20)
            self.assertEqual(db.execute("""SELECT count(*) FROM variant a JOIN entity_version v ON v.id=a.version_id
                WHERE v.active AND a.base_entity_id='race:mpmm-cambiante'""").fetchone()[0],4)

    @unittest.skipUnless(DATABASE.exists(),"requiere la compilación real")
    def test_bilingual_lookup(self):
        self.assertIn("spell:misty-step",{x["entity_id"] for x in search(DATABASE,"paso brumoso","es",20,0)})
        self.assertIn("spell:misty-step",{x["entity_id"] for x in search(DATABASE,"misty step","en",20,0)})
        self.assertEqual(search(DATABASE,"thunderwave","en",1,0)[0]["entity_id"],"spell:thunderwave")


if __name__=="__main__":
    unittest.main()
