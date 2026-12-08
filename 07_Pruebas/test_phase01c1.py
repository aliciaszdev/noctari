import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import test_compendium  # Añade el directorio de los importadores al ejecutar unittest directamente.
from common import DATA, connect, migrate
from identity import Plan, reconcile, spell_signature
from noctari import search, snapshot
from phase01c1 import references, verify_preservation


class IdentityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)/"test.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        migrate(self.db)

    def test_preview_and_revert_without_source_data(self):
        trial = reconcile(self.db,"preview")
        self.assertEqual(trial["counts"],{name:0 for name in vars(Plan())})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM identity_run").fetchone()[0],0)
        self.assertEqual(reconcile(self.db)["fingerprint"],trial["fingerprint"])
        self.assertFalse(reconcile(self.db)["changed"])
        self.assertTrue(reconcile(self.db,"revert")["changed"])
        self.assertFalse(reconcile(self.db,"revert")["changed"])

    def test_mechanical_differences_block_spell_equivalence(self):
        base = dict(level=1,school="divination",concentration=0,ritual=0,
                    casting_time="1 action",duration="Instantaneous",range_text="Touch")
        compatible = {**base,"casting_time":"1 acción","duration":"Instantáneo","range_text":"Toque"}
        self.assertEqual(spell_signature(base),spell_signature(compatible))
        self.assertNotEqual(spell_signature(base),spell_signature({**compatible,"level":2}))
        self.assertNotEqual(spell_signature(base),spell_signature({**compatible,"concentration":1}))

    def test_fts_tracks_label_updates(self):
        db = self.db
        with db:
            db.execute("INSERT INTO category VALUES ('rule','Rule')")
            db.execute("INSERT INTO source(id,title,kind,content_license,access,authority) "
                       "VALUES ('fixture','Fixture','dataset','CC0','open','publisher')")
            db.execute("INSERT INTO entity VALUES ('rule:fixture','rule','fixture','official','en')")
            db.execute("""INSERT INTO import_run(id,source_id,fingerprint,started,elapsed_ms,status,
                        read_count,new_count,duplicate_count) VALUES (1,'fixture','hash','local',0,'complete',1,1,0)""")
            db.execute("""INSERT INTO entity_version(id,entity_id,source_id,run_id,external_id,file,digest,payload,active)
                        VALUES (1,'rule:fixture','fixture',1,'fixture','synthetic','test','{}',1)""")
            db.execute("INSERT INTO label VALUES(1,'rule:fixture',1,'en','Sample',NULL,'name')")
            db.execute("INSERT INTO identity_run (id,operation,policy,fingerprint,plan) VALUES(1,'apply','test','hash','{}')")
            db.execute("INSERT INTO identity_decision VALUES('test','label','documented','fixture','{}',1)")
            db.execute("""INSERT INTO identity_name VALUES(1,1,'es','Ejemplo','official','fixture',NULL,'test')""")
        self.assertEqual(search(self.path,"Ejemplo","es",10,0)[0]["entity_id"],"rule:fixture")
        with db:
            db.execute("UPDATE identity_name SET name='Muestra' WHERE id=1")
            db.execute("UPDATE label SET name='Template' WHERE id=1")
        self.assertEqual(search(self.path,"Ejemplo","es",10,0),[])
        self.assertEqual(search(self.path,"Sample","en",10,0),[])
        self.assertEqual(len(search(self.path,"Muestra","es",10,0)),1)
        self.assertEqual(len(search(self.path,"Template","en",10,0)),1)
        with db:
            db.execute("INSERT INTO identity_record VALUES(1,NULL,'heading','test')")
        self.assertEqual(search(self.path,"Muestra","es",10,0),[])
        reconcile(db,"revert")
        self.assertEqual(len(search(self.path,"Template","en",10,0)),1)


LOCAL_BASELINE = DATA/"Backups/antes-fase-01c1.sqlite"


@unittest.skipUnless(LOCAL_BASELINE.exists(),"Copia local de 01B no disponible")
class LocalIdentityPilot(unittest.TestCase):
    def test_local_pilot_preserves_records_and_reverses(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/"compendium.sqlite"
            snapshot(LOCAL_BASELINE,path)
            with closing(connect(path)) as db, closing(connect(LOCAL_BASELINE,readonly=True)) as baseline:
                migrate(db)
                preview = reconcile(db,"preview")
                applied = reconcile(db)
                self.assertEqual(preview["fingerprint"],applied["fingerprint"])
                self.assertFalse(reconcile(db)["changed"])
                for phrase,lang,expected in (
                    ("Ola atronadora","es","spell:thunderwave"),
                    ("Misty Step","en","spell:misty-step"),
                    ("Curar heridas","es","spell:cure-wounds"),
                    ("Silencio","es","spell:silence"),
                    ("Conjurar animales","es","spell:conjure-animals"),
                    ("Embelesar","es","spell:enthrall"),
                    ("Espada larga","es","weapon:longsword"),
                    ("Cota de malla","es","armor:chain-mail"),
                    ("Furia","es","class_feature:rage"),
                    ("Drow Shadowblade","en","creature:mpmm-drow"),
                ):
                    with self.subTest(phrase=phrase):
                        self.assertIn(expected,{r["entity_id"] for r in search(path,phrase,lang,30,0)})
                for entity in ("feat:phb-dotes","feat:tce-dotes","subclass:tce-cambiar-tu-subclase",
                               "subclass:xge-arquetipos-marciales","subclass:xge-dominios-divinos",
                               "subclass:xge-juramentos-sagrados"):
                    self.assertIsNone(db.execute("SELECT id FROM canonical_entity WHERE id=?", (entity,)).fetchone())
                    self.assertIsNotNone(db.execute("SELECT id FROM entity WHERE id=?", (entity,)).fetchone())
                for source in ("rule_section:hit-points","rule:spellcasting","rule_section:spell-slots","racial_trait:darkvision"):
                    self.assertGreater(db.execute("SELECT count(*) FROM identity_context WHERE historical_id=?",(source,)).fetchone()[0],1)
                self.assertEqual(db.execute("""SELECT count(DISTINCT parameter_key) FROM identity_configuration
                                            WHERE family_id='magic_item:vicious-weapon'""").fetchone()[0],37)
                self.assertEqual(db.execute("""SELECT count(*) FROM canonical_record WHERE historical_id='creature:aboleth'
                                            AND kind='component' AND external_id LIKE '01b:lair:%'""").fetchone()[0],2)
                self.assertEqual(db.execute("""SELECT count(*) FROM canonical_entity
                                            WHERE id IN ('creature:mm-drow','creature:mpmm-drow')""").fetchone()[0],2)
                self.assertEqual(db.execute("""SELECT count(*) FROM canonical_record
                                            WHERE historical_id='creature:mpmm-drow' AND kind='revision'""").fetchone()[0],1)
                self.assertTrue(db.execute("SELECT 1 FROM identity_decision WHERE confidence='ambiguous'").fetchone())
                self.assertEqual(references(db),references(baseline))
                self.assertFalse(any(verify_preservation(db,LOCAL_BASELINE).values()))
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
                db.execute("INSERT INTO label_fts(label_fts,rank) VALUES('integrity-check',1)")
                db.execute("INSERT INTO identity_name_fts(identity_name_fts,rank) VALUES('integrity-check',1)")
                db.commit()
                reconcile(db,"revert")
                self.assertEqual(db.execute("SELECT count(*) FROM identity_redirect").fetchone()[0],0)
                self.assertEqual(db.execute("SELECT count(*) FROM canonical_entity").fetchone()[0],
                                 baseline.execute("SELECT count(*) FROM current_entity").fetchone()[0])
                self.assertEqual(reconcile(db)["fingerprint"],preview["fingerprint"])
