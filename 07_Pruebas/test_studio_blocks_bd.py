import copy
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"06_Aplicacion"))

from CompendiumStudio import localization
from CompendiumStudio.catalog import Catalog
from CompendiumStudio.editor import Editor
from CompendiumStudio.model import DATABASE, REVISION, Conflict, Invalid
from CompendiumStudio.reconcile_fields import typed_formula
from CompendiumStudio.workspace import Workspace


DROW = "canonical:creature:mpmm-inquisidor-drow"
MISSILE = "canonical:spell:magic-missile"


class LocalizationTests(unittest.TestCase):
    def test_formula_and_audit_filters_keep_language_separate_from_rules(self):
        english,french,spanish = ("12 + your Constitution modifier","12 + Force",
                                  "12 + modificador de Constitución.")
        expected = [{"kind":"fixed","value":12},{"kind":"ability","ability":"constitution"}]
        self.assertEqual(typed_formula(english),expected)
        self.assertEqual(typed_formula(spanish),expected)
        self.assertEqual(typed_formula(french),french)
        row = {"languages":{"es":{"name":"Ejemplo","description":True},"en":{"name":"Example","description":False}},
               "components":{"traits":["es"]},"conflicts":[]}
        self.assertTrue(localization.matches(row,{"field":"description","lang":"en","state":"absent"}))
        self.assertFalse(localization.matches(row,{"field":"description","lang":"es","state":"absent"}))
        self.assertTrue(localization.matches(row,{"field":"components","lang":"en","state":"absent"}))


@unittest.skipUnless(DATABASE.is_file(),"Se necesita el compendio local")
class GlobalEditingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"studio.sqlite"
        self.catalog = Catalog(DATABASE)
        self.editor = Editor(Workspace(self.path,self.catalog))

    def save(self, ref, version, data):
        return self.editor.save_effective({"ref":ref,"revision":REVISION,"version":version,"data":data})

    def test_all_populated_categories_have_a_working_effective_route(self):
        with self.catalog.connection() as db:
            samples = list(db.execute("SELECT category,min(id) AS id FROM canonical_entity GROUP BY category"))
        for sample in samples:
            with self.subTest(category=sample["category"]):
                ref = "canonical:"+sample["id"]
                profile = self.editor.sheet(REVISION,ref,compact_reading=True)
                data = copy.deepcopy(profile["data"])
                data["name_es"] = "Prueba de edición"
                saved = self.save(ref,0,data)
                self.assertEqual(saved["work"]["version"],1)
                self.assertEqual(saved["data"]["name_es"],data["name_es"])
                self.assertEqual(self.editor.sheet(REVISION,ref,work_version=0)["data"],profile["data"])

    def test_drow_retains_source_block_and_older_proposal(self):
        sheet = self.editor.sheet(REVISION,DROW)
        candidate = next(row for row in sheet["documents"] if row["status"]=="blocked")
        candidate_ref = f"candidate:{REVISION}/{candidate['id']}"
        origin = self.editor.sheet(REVISION,candidate_ref)
        self.assertEqual(origin["edit_ref"],DROW)
        legacy = self.editor.save({"scope":"proposal","source_ref":DROW,"category":"creature",
                                   "data":{**sheet["data"],"name_es":"Propuesta de prueba"}})
        identifier = legacy["draft"]["id"]
        preview = self.editor.recover_effective({"ref":DROW,"id":identifier,"source_version":1})
        self.assertFalse(preview["conflicts"])
        self.assertIn(["name_es"],preview["changes"])
        revised = self.save(DROW,0,{**sheet["data"],"name_es":"Nombre de trabajo"})
        with self.assertRaises(Conflict):
            self.editor.recover_effective({**preview,"ref":DROW,"id":identifier,"apply":True})
        conflict = self.editor.recover_effective({"ref":DROW,"id":identifier,"source_version":1})
        self.assertIn(["name_es"],conflict["conflicts"])
        self.assertEqual(revised["unified"]["fields"]["abilities"]["status"],"blocked")
        self.assertEqual(self.editor.workspace.draft(identifier)["data"],legacy["draft"]["data"])
        self.assertEqual(self.editor.sheet(REVISION,candidate_ref)["provenance"],origin["provenance"])

    def test_recognised_candidate_is_versioned_before_publication(self):
        record = next(row for row in self.editor.editorial.index(REVISION)["candidates"] if row["state"]=="proposal")
        ref = f"candidate:{REVISION}/{record['id']}"
        profile = self.editor.sheet(REVISION,ref)
        saved = self.save(ref,0,{**profile["data"],"name_es":"Nombre privado de prueba"})
        self.assertEqual(saved["work"]["version"],1)
        self.assertEqual(saved["editorial"],profile["editorial"])
        self.assertEqual(saved["provenance"],profile["provenance"])
        result = self.editor.working_catalogue(REVISION,{"q":"Nombre privado de prueba"})
        self.assertEqual([(row["type"],row["id"]) for row in result["rows"]],[("candidate",record["id"])])
        rejected = next(row for row in self.editor.editorial.index(REVISION)["candidates"] if row["state"]=="expediente")
        with self.assertRaises(Invalid):
            self.save(f"candidate:{REVISION}/{rejected['id']}",0,saved["data"])

    def test_recover_one_nonconflicting_field_keeps_both_histories(self):
        sheet = self.editor.sheet(REVISION,MISSILE)
        historical = {**sheet["data"],"name_es":"Nombre anterior","name_en":"Earlier name"}
        legacy = self.editor.save({"scope":"proposal","source_ref":MISSILE,"category":"spell","data":historical})
        identifier = legacy["draft"]["id"]
        self.save(MISSILE,0,{**sheet["data"],"name_es":"Nombre vigente"})
        payload = {"ref":MISSILE,"id":identifier,"source_version":1}
        preview = self.editor.recover_effective(payload)
        self.assertIn(["name_es"],preview["conflicts"])
        self.assertIn(["name_en"],preview["changes"])
        self.editor.recover_effective({**payload,**preview,"apply":True,"paths":[["name_en"]]})
        read = Editor(Workspace(self.path,self.catalog)).sheet(REVISION,MISSILE)
        self.assertEqual((read["data"]["name_es"],read["data"]["name_en"]),("Nombre vigente","Earlier name"))
        self.assertEqual(read["work"]["version"],2)
        self.assertEqual(self.editor.workspace.draft(identifier)["version"],1)

    def test_personal_translation_updates_just_its_own_language(self):
        sheet = self.editor.sheet(REVISION,MISSILE)
        text = copy.deepcopy(sheet["data"])
        text["fields"]["studio_profile"]["translations"]["en"] = {
            "description":"Working translation for test.","state":"reviewed","source":"Test",
        }
        saved = self.save(MISSILE,0,text)
        self.assertEqual(saved["unified"]["fields"]["description_en"]["value"],["Working translation for test."])
        self.assertEqual(saved["unified"]["fields"]["description_es"],sheet["unified"]["fields"]["description_es"])
        self.assertEqual(saved["unified"]["fields"]["description_en"]["alternatives"][0]["value"],
                         sheet["unified"]["fields"]["description_en"]["value"])

    def test_magic_configuration_search_uses_both_current_base_names(self):
        weapon = "canonical:weapon:halberd"
        sheet = self.editor.sheet(REVISION,weapon)
        self.save(weapon,0,{**sheet["data"],"name_es":"Arma de muestra","name_en":"Test weapon"})
        for query in ("Arma de muestra +2","Test weapon +2"):
            listing = self.editor.working_catalogue(REVISION,{"category":"weapon","q":query})
            row, = listing["rows"]
            self.assertEqual(row["id"],"config:weapon:halberd/bonus/2")
            self.assertEqual((row["name_es"],row["name_en"]),("Arma de muestra +2","Test weapon +2"))
