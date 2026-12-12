import copy
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"06_Aplicacion"))

from CompendiumStudio.catalog import Catalog
from CompendiumStudio.editor import Editor
from CompendiumStudio.model import DATABASE, REVISION, Conflict, Invalid
from CompendiumStudio.reconcile_fields import movement, project
from CompendiumStudio.workspace import Workspace


class CreatureFields(unittest.TestCase):
    def test_motion_records_keep_units_modes_and_unparsed_qualifiers(self):
        self.assertEqual(movement("1 O pies, volar 80 pies"),
                         {"walk":{"amount":10,"unit":"ft"},"fly":{"amount":80,"unit":"ft"}})
        self.assertEqual(movement({"fly":"12 m (planeo)"}),
                         {"fly":{"amount":12,"unit":"m","condition":"planeo"}})
        self.assertIsNone(movement("10 pies, volar cuando se cumpla la condición"))
        self.assertIsNone(movement("10 pies, 30 pies"))

    def test_only_a_documented_attack_receives_a_typed_component(self):
        text = "Ataque con arma cuerpo a cuerpo: +5 a impactar, alcance 5 pies, un objetivo. Impacto: 6 (ld6 + 3) de daño perforante."
        fields = project("creature",{"type":"Bestia Grande (agua)","size":"Grande",
                                     "actions":[{"name":"Pico","text":text},{"name":"Eco","text":"Menciona 1d6 de daño."}]},
                         "document","es","entity")
        self.assertEqual(fields["creature_type"],"Bestia")
        self.assertEqual(fields["subtype"],"agua")
        first,second = fields["actions"]
        self.assertEqual(first["attack_bonus"],5)
        self.assertEqual(first["range_limit"],{"amount":5,"unit":"ft"})
        self.assertEqual(first["effects"][0]["terms"],[{"kind":"dice","count":1,"sides":6},{"kind":"fixed","value":3}])
        self.assertNotIn("effects",second)


@unittest.skipUnless(DATABASE.is_file(),"Se necesita el compendio local")
class EffectiveStudio(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)/"studio.sqlite"
        self.catalog = Catalog(DATABASE)
        self.editor = Editor(Workspace(self.path,self.catalog))

    def test_direct_save_survives_new_service_and_updates_search_without_duplicate(self):
        ref = "canonical:creature:giant-eagle"
        original = self.editor.sheet(REVISION,ref)
        edited = copy.deepcopy(original["data"])
        edited["name_es"] = "Ave de prueba reversible"
        edited["fields"]["studio_profile"]["armor_class"] = 15
        self.editor.save_effective({"ref":ref,"revision":REVISION,"version":0,"data":edited})
        with self.assertRaises(Conflict):
            self.editor.save_effective({"ref":ref,"revision":REVISION,"version":0,"data":edited})
        restarted = Editor(Workspace(self.path,self.catalog))
        reading = restarted.sheet(REVISION,ref)
        self.assertEqual(reading["unified"]["fields"]["armor_class"]["value"],15)
        self.assertEqual(reading["unified"]["fields"]["armor_class"]["alternatives"][0]["value"],13)
        listing = restarted.catalogue(REVISION,{"view":"working","category":"creature","q":edited["name_es"]})
        self.assertEqual([row["id"] for row in listing["rows"]],[ref.partition(":")[2]])
        self.assertEqual(restarted.workspace.drafts({})["total"],0)
        first = restarted.sheet(REVISION,ref,work_version=0)
        self.assertEqual(first["data"],original["data"])
        restored = restarted.save_effective({"ref":ref,"revision":REVISION,"version":1,"restore":0})
        self.assertEqual(restored["data"],original["data"])
        self.assertEqual([entry["version"] for entry in restored["work"]["history"]],[2,1])

    def test_failed_movement_validation_does_not_create_a_revision(self):
        ref = "canonical:creature:giant-eagle"
        data = self.editor.sheet(REVISION,ref)["data"]
        data["fields"]["studio_profile"]["speed"]["fly"]["unit"] = "lb"
        with self.assertRaises(Invalid):
            self.editor.save_effective({"ref":ref,"revision":REVISION,"version":0,"data":data})
        self.assertEqual(self.editor.sheet(REVISION,ref)["work"]["version"],0)

    def test_live_variant_follows_base_and_historical_version_is_pinned(self):
        ref = "canonical:weapon:halberd"
        base = self.editor.sheet(REVISION,ref)
        def save_weight(version,quantity):
            data = copy.deepcopy(base["data"])
            data["fields"]["studio_profile"]["weight"] = {"amount":quantity,"unit":"lb"}
            self.editor.save_effective({"ref":ref,"revision":REVISION,"version":version,"data":data})
        save_weight(0,7)
        original = self.editor.sheet(REVISION,ref)
        data = {**original["data"],"name_es":"Alabarda personal"}
        variant = self.editor.save({"revision":REVISION,"scope":"variant","category":"weapon","source_ref":ref,"data":data})
        variant_ref = "draft:"+variant["draft"]["id"]
        save_weight(1,8)
        updated = self.editor.sheet(REVISION,variant_ref)
        historical = self.editor.sheet(REVISION,variant_ref,version=1)
        self.assertEqual(updated["data"]["fields"]["studio_profile"]["weight"]["amount"],8)
        self.assertEqual(historical["data"]["fields"]["studio_profile"]["weight"]["amount"],7)

    def test_located_publication_controls_eagle_rune_knight_and_another_subclass(self):
        eagle = self.editor.sheet(REVISION,"canonical:creature:phb-a-guila-gigante")
        self.assertEqual(eagle["data"]["name_es"],"Águila Gigante")
        self.assertEqual(eagle["unified"]["fields"]["abilities"]["value"]["constitution"],{"score":13,"modifier":1})
        self.assertEqual(eagle["unified"]["fields"]["abilities"]["sources"][0]["page"],306)
        for key in ("caballero-runico","guerrero-psionico"):
            result = self.editor.sheet(REVISION,f"canonical:subclass:tce-{key}")["unified"]
            self.assertEqual(result["parent_link"]["ref"],"canonical:class:fighter")
            levels = result["fields"]["subclass_levels"]["value"]
            self.assertEqual([item["level"] for item in levels],[3,7,10,15,18])
            self.assertTrue(all(feature["sources"][0]["source_id"]=="tce" for row in levels for feature in row["features"]))
        fighter = self.editor.sheet(REVISION,"canonical:class:fighter")["unified"]
        opening = fighter["fields"]["progression"]["value"][0]
        self.assertIn("Estilo de Combate",opening["printed_features"])
