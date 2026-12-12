import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import closing


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"06_Aplicacion"))

from CompendiumStudio.catalog import Catalog
from CompendiumStudio.editor import Editor
from CompendiumStudio.model import DATABASE, REVISION, Conflict, Invalid
from CompendiumStudio.profiles import equipment_normalizations
from CompendiumStudio.workspace import Workspace


@unittest.skipUnless(DATABASE.is_file(),"Falta el compendio local de la fase")
class StudioEditorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"studio.sqlite"
        self.workspace = Workspace(self.path,Catalog(DATABASE))
        self.editor = Editor(self.workspace)

    def create(self, category, name, profile=None, **fields):
        return self.editor.save({"category":category,"data":{"name_es":name,
            "fields":{"studio_profile":profile or {},**fields}}})["draft"]

    def test_damage_has_independent_terms_and_modes_and_reopens(self):
        damage = [
            {"id":"cut","kind":"damage","mode":"base","damage_type":"slashing",
             "terms":[{"kind":"dice","count":1,"sides":10},{"kind":"ability","ability":"strength"}]},
            {"id":"blunt","kind":"damage","mode":"extra","damage_type":"bludgeoning",
             "terms":[{"kind":"dice","count":2,"sides":5}]},
            {"id":"two-hands","kind":"damage","mode":"alternative","group":"grip","damage_type":"slashing",
             "terms":[{"kind":"dice","count":1,"sides":12}]},
        ]
        draft = self.create("weapon","Prueba versátil",{"weapon_category":"custom",
            "weapon_kind":"melee","properties":["versatile"],"effects":damage})
        duplicate = self.workspace.change(draft["id"],{"version":1,"action":"duplicate","name":"Copia"})
        archived = self.workspace.change(duplicate["id"],{"version":1,"action":"archive","reason":"Prueba"})
        self.workspace.change(duplicate["id"],{"version":archived["version"],"action":"restore",
                                              "restore_version":1,"reason":"Prueba"})
        restored = self.editor.sheet(REVISION,"draft:"+duplicate["id"])
        self.assertEqual(restored["data"]["fields"]["studio_profile"]["effects"],damage)
        self.assertEqual(restored["findings"],[])

    def test_invalid_relation_rolls_back_creation(self):
        with self.assertRaises(Invalid):
            self.editor.save({"category":"weapon","data":{"name_es":"Temporal"},
                              "links":[{"kind":"spell_access","other":"invalido"}]})
        self.assertEqual(self.workspace.drafts({})["total"],0)

    def test_spell_access_uses_same_link_from_both_ends(self):
        cls = self.create("class","Erudito")
        subclass = self.create("subclass","Linterna")
        spell = self.create("spell","Fanal",{"school":"evocation"},level=1)
        ref = "draft:"+spell["id"]
        for owner in (cls,subclass):
            other = "draft:"+owner["id"]
            link = self.editor.relate({"ref":ref,"other":other,"from_other":True,"kind":"spell_access",
                                       "data":{"mode":"learn","class_level":3,"reference":"Prueba"}})
            self.assertEqual(self.workspace.links(other)["drafts"][0]["id"],link["id"])
            updated = self.editor.relate({"ref":other,"id":link["id"],"version":1,
                                          "data":{"mode":"always_prepared","reference":"Prueba"}})
            self.assertEqual(updated["id"],link["id"])
        self.assertEqual({row["data"]["mode"] for row in self.workspace.links(ref)["drafts"]},{"always_prepared"})

    def test_ocr_projection_preserves_original_and_distinguishes_breastplate(self):
        halberd = self.editor.sheet(REVISION,"canonical:weapon:halberd")
        profile = halberd["data"]["fields"]["studio_profile"]
        self.assertEqual(profile["effects"][0]["terms"],[{"kind":"dice","count":1,"sides":10}])
        self.assertEqual(profile["weight"],{"amount":6,"unit":"lb"})
        self.assertEqual(halberd["data"]["fields"]["damage"],"ldlO cortante")
        armor = self.editor.sheet(REVISION,"canonical:armor:breastplate")
        proficiency = self.editor.sheet(REVISION,"canonical:proficiency:breastplate")
        self.assertEqual((armor["data"]["name_es"],armor["data"]["name_en"]),("Coraza","Breastplate"))
        self.assertEqual((armor["category"],proficiency["category"]),("armor","proficiency"))
        self.assertEqual(equipment_normalizations({"damage":"abc 1d10 cortante","weight":"1b anillo"}),({},[]))

    def test_normalization_batch_is_idempotent(self):
        rows = self.editor.normalizations(REVISION,{"limit":100})["rows"]
        halberd = next(row for row in rows if row["name"]=="Alabarda")
        payload = {"revision":REVISION,"items":[{"id":halberd["id"],"digest":halberd["digest"]}]}
        first = self.editor.normalize_batch(payload)["results"][0]
        second = self.editor.normalize_batch(payload)["results"][0]
        self.assertEqual((first["status"],second["status"]),("created","existing"))
        self.assertEqual(first["id"],second["id"])

    def test_confirm_reading_correction_and_undo_preserve_observation(self):
        cate = self.editor.matching_documents(REVISION,"creature:mpmm-mirmidon-elemental-de-agua")[0]
        original = self.editor.review(REVISION,cate["id"])
        issue = next(row for row in original["issues"] if row["code"]=="ability_modifier_inconsistent")
        evidence = {"revision":REVISION,"candidate":cate["id"],"issue":issue["id"],
                    "reason":"Cotejo de prueba","reference":"Ejemplar local, página física 194"}
        confirmed = self.editor.resolve(dict(evidence,action="correct",previous=None))["issues"][0]
        self.assertEqual(confirmed["state"],"open")
        self.assertEqual(confirmed["observed"],{"score":15,"modifier":3})
        corrected = self.editor.resolve(dict(evidence,action="correct_ability",score=15,
                                            previous=confirmed["history"][0]["id"]))["issues"][0]
        self.assertEqual(corrected["state"],"corrected")
        draft = self.workspace.draft(corrected["effective"]["data"]["draft_id"])
        self.assertEqual(draft["data"]["fields"]["studio_profile"]["abilities"]["constitution"]["modifier"],2)
        self.assertEqual(draft["data"]["fields"]["abilities.constitution"]["modifier"],3)
        reverted = self.editor.resolve(dict(evidence,action="undo",previous=corrected["history"][0]["id"]))["issues"][0]
        self.assertEqual(reverted["state"],"open")
        self.assertEqual(reverted["effective"]["id"],confirmed["effective"]["id"])

    def test_contextual_glossary_batch_preserves_reviewed_version(self):
        self.editor.save_glossary({"english":"Lantern Ward","spanish":"Guarda de la linterna",
                                   "context":"spell","source":"Glosario de prueba"})
        draft = self.create("spell","Guarda de la linterna",level=0)
        self.create("weapon","Guarda de la linterna")
        proposals = self.editor.translations({})["proposals"]
        self.assertEqual([row["id"] for row in proposals],[draft["id"]])
        self.editor.translate_batch({"items":proposals})
        translated = self.workspace.draft(draft["id"])
        self.assertEqual(translated["data"]["name_en"],"Lantern Ward")
        self.assertEqual(self.workspace.drafts({"q":"lantern ward"})["total"],1)
        with self.assertRaises(Conflict):
            self.editor.translate_batch({"items":proposals})
        self.assertEqual(self.workspace.draft(draft["id"])["version"],2)

    def test_migration_retains_v1_rows(self):
        original = self.create("spell","Prueba de conservación")
        self.editor.save_glossary({"english":"Ward","spanish":"Guarda","context":"spell","source":"Prueba"})
        old = self.path.with_name("old.sqlite")
        shutil.copyfile(self.path,old)
        with closing(sqlite3.connect(old)) as db:
            script = ROOT/"06_Aplicacion/CompendiumStudio/migrations/002_editor_down.sql"
            db.executescript("BEGIN;\n"+script.read_text(encoding="utf-8")+"\nCOMMIT;")
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
        migrated = Workspace(old,self.workspace.catalog)
        now = migrated.draft(original["id"])
        self.assertEqual(now["data"],original["data"])
        self.assertEqual(now["version"],original["version"])
        with migrated.connection() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
            self.assertEqual(list(db.execute("PRAGMA foreign_key_check")),[])
            self.assertEqual(db.execute("SELECT english FROM current_glossary").fetchone()[0],"Ward")


if __name__=="__main__":
    unittest.main()
