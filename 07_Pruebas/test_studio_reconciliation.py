import copy
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"06_Aplicacion"))

from CompendiumStudio.catalog import Catalog
from CompendiumStudio.editor import Editor
from CompendiumStudio.inheritance import apply, diff
from CompendiumStudio.model import DATABASE, REVISION, Invalid
from CompendiumStudio.reconcile_fields import name_key, project
from CompendiumStudio.reconcile_links import consolidate
from CompendiumStudio.reconcile_tables import progression_field, progression_value
from CompendiumStudio.reconciliation import Reconciliation, publishable
from CompendiumStudio.workspace import Workspace


class ReconciliationRules(unittest.TestCase):
    def test_comparison_key_preserves_magic_bonus(self):
        self.assertEqual(name_key("  ÁLABARDA  "),name_key("Alabarda"))
        self.assertEqual(name_key("A-título"),name_key("A título"))
        self.assertNotEqual(name_key("Alabarda +1"),name_key("Alabarda +2"))
        self.assertNotEqual(name_key("Alabarda +1"),name_key("Alabarda"))

    def test_exclude_revised_rules_even_with_similar_source_keys(self):
        self.assertFalse(publishable({"document":{"key":"srd-2014","gamesystem":{"key":"5e-2024"}}}))
        self.assertFalse(publishable({"url":"/api/2024/classes/barbarian"}))
        self.assertTrue(publishable({"url":"/api/2014/classes/barbarian"}))

    def test_inheritance_retains_unedited_data_and_keeps_component_exceptions(self):
        base = {"cost":1,"effects":[{"id":"a","value":2},{"id":"b","value":5}]}
        override = {"cost":1,"effects":[{"id":"a","value":8},{"id":"c","value":2}]}
        instructions = diff(base,override)
        changed = {"cost":3,"effects":[{"id":"a","value":4,"condition":"Fixture"},{"id":"b","value":7},
                                      {"id":"d","value":6}]}
        resolved = apply(changed,instructions)
        self.assertEqual(resolved["cost"],3)
        self.assertEqual({row["id"]:row["value"] for row in resolved["effects"]},{"a":8,"c":2,"d":6})
        self.assertEqual(resolved["effects"][0]["condition"],"Fixture")
        self.assertEqual(apply(base,instructions),override)

    def test_semantic_grouping_retains_levels_and_multiclass_context(self):
        row = dict(origin="class_feature:test",target="class:test",kind="class",field_path=".class",version_id=1,
                   source_id="bits",digest="fixture",page=None,page_printed=None,target_needs_context=0,
                   level=1,subclass=None)
        groups = consolidate([row,dict(row,source_id="open5e-data",version_id=2),dict(row,level=5,version_id=3),
                              dict(row,field_path=".multi_classing.proficiencies[0]",version_id=4)])
        self.assertEqual(len(groups),3)
        self.assertEqual(sorted(len(g["sources"]) for g in groups),[1,1,2])

    def test_damage_only_explicit_structured_dice(self):
        protected_narrative = "Un ejemplo menciona daño, pero no define una tirada."
        result = project("spell",{"paragraphs":[protected_narrative],"level":2},"document","es","entity")
        self.assertNotIn("effects",result)

    def test_subclass_progression_preserves_unknown_bonus_and_printed_label(self):
        source = {"version_id":1,"source_id":"bits","digest":"fixture","page":None,"page_printed":None,
                  "level":3,"proficiency_bonus":None,"features":[],"spellcasting":{},"resources":{},"original":{}}
        evidence = {"candidate_id":"example","source_id":"phb","page":1}
        result = progression_value([source],"2014-core",[({3:{"feature":"Rasgo de prueba"}},evidence)])[0]
        self.assertIsNone(result["proficiency"])
        self.assertEqual(result["proficiency_state"],"absent")
        self.assertEqual(result["printed_features"],"Rasgo de prueba")
        self.assertEqual(result["sources"][-1],evidence)
        subclass = dict(source,class_id="class:test",subclass_id="subclass:test")
        inherited = progression_value([subclass],"2014-core")[0]
        self.assertEqual(inherited["proficiency_state"],"inherited")
        self.assertEqual(inherited["proficiency_dependency"],{
            "class_id":"class:test","scope":"character_level"
        })
        self.assertIsNone(inherited["proficiency"])

    def test_progression_availability_distinguishes_unreported_and_unusable_values(self):
        self.assertEqual(progression_field(None),"absent")
        self.assertEqual(progression_field(None,reported=True),"unknown")
        self.assertEqual(progression_field(None,reported=True,evidence={"mode":"not_applicable"}),"not_applicable")
        self.assertEqual(progression_field(0,reported=True),"observed")
        self.assertEqual(progression_field(3,conflict=True),"conflict")


@unittest.skipUnless(DATABASE.is_file(),"Falta el compendio local")
class LocalReconciliation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.catalog = Catalog(DATABASE)
        self.editor = Editor(Workspace(Path(temp.name)/"test.sqlite",self.catalog))

    def test_all_thirteen_classes_recover_hit_dice_and_progression(self):
        result = self.editor.catalogue(REVISION,{"category":"class","limit":25})
        self.assertEqual(result["total"],13)
        self.assertTrue(all(row["profile"].get("hit_die",0)>0 for row in result["rows"]))
        for row in result["rows"]:
            profile = self.editor.sheet(REVISION,"canonical:"+row["id"])["unified"]
            steps = profile["fields"]["progression"]["value"]
            self.assertEqual([x["level"] for x in steps],list(range(1,21)),row["id"])
            self.assertTrue(all(x["sources"] for x in steps))
        barbarian = self.editor.sheet(REVISION,"canonical:class:barbarian")["unified"]
        row = barbarian["fields"]["progression"]["value"][-1]
        self.assertEqual(row["resources_detail"]["rage_count"],{"unlimited":True})

    def test_races_and_armour_competence_retain_distinct_identities(self):
        race = self.editor.sheet(REVISION,"canonical:race:mpmm-replicante")["unified"]
        shifter = self.editor.sheet(REVISION,"canonical:race:mpmm-cambiante")["unified"]
        self.assertEqual((race["fields"]["name_en"]["value"],shifter["fields"]["name_en"]["value"]),("Changeling","Shifter"))
        self.assertNotEqual(race["fields"]["creature_type"]["value"],shifter["fields"]["creature_type"]["value"])
        self.assertTrue(any("Cambiaformas" in text for text in race["fields"]["trait_text"]["value"]))
        armor = self.editor.sheet(REVISION,"canonical:armor:breastplate")["unified"]
        self.assertEqual(armor["fields"]["base_ac"]["value"],14)
        self.assertTrue(any(row["other"]=="proficiency:breastplate" for row in armor["relations"]))

    def test_bonus_search_compatibility_and_single_modifier(self):
        values = [self.editor.catalogue(REVISION,{"category":"weapon","q":word})["rows"][0]["id"]
                  for word in ("Alabarda","ALABARDA","Halberd")]
        self.assertEqual(values,["weapon:halberd"]*3)
        item = self.editor.sheet(REVISION,"config:weapon:halberd/bonus/2")
        stats = item["data"]["fields"]["studio_profile"]
        self.assertEqual((stats["attack_bonus"],stats["damage_bonus"]),(2,2))
        self.assertNotIn("cost",stats)
        with self.assertRaises(Invalid):
            self.editor.configurations.apply(item["data"],item["configuration"])
        armor = self.editor.sheet(REVISION,"config:armor:breastplate/bonus/2")
        self.assertEqual(armor["data"]["fields"]["studio_profile"]["magic_ac_bonus"],2)
        self.assertEqual(armor["data"]["fields"]["studio_profile"]["base_ac"],14)
        self.assertEqual(self.editor.catalogue(REVISION,{"category":"proficiency","q":"Coraza +2"})["total"],0)

    def test_variant_working_revision_and_pinned_history(self):
        editor = self.editor
        base = editor.save({"scope":"homebrew","category":"weapon","data":{"name_es":"Arma de prueba",
            "fields":{"studio_profile":{"weapon_category":"simple","weapon_kind":"melee",
                                        "weight":{"amount":2,"unit":"lb"}}}}})["draft"]
        reference = "draft:"+base["id"]
        initial = copy.deepcopy(base["data"])
        initial["name_es"] = "Variante de prueba"
        initial["fields"]["studio_profile"]["weapon_category"] = "martial"
        saved = editor.save({"scope":"variant","source_ref":reference,"data":initial})
        variant = "draft:"+saved["draft"]["id"]
        self.assertEqual(saved["draft"]["data"]["fields"].keys(),{"_inheritance"})
        edited = copy.deepcopy(base["data"])
        edited["fields"]["studio_profile"]["weight"]["amount"] = 4
        preview = editor.impact({"ref":reference,"data":edited})
        self.assertEqual([row["id"] for row in preview["variants"]],[saved["draft"]["id"]])
        editor.save({"id":base["id"],"version":1,"data":edited})
        now = editor.sheet(REVISION,variant)
        self.assertEqual(now["data"]["fields"]["studio_profile"]["weight"]["amount"],4)
        self.assertEqual(now["data"]["fields"]["studio_profile"]["weapon_category"],"martial")
        pinned = editor.sheet(REVISION,variant,version=1)
        self.assertEqual(pinned["data"]["fields"]["studio_profile"]["weight"]["amount"],2)
        restored = editor.save({"id":saved["draft"]["id"],"version":1,"data":now["data"],"inherit_field":"weapon_category"})
        self.assertEqual(restored["data"]["fields"]["studio_profile"]["weapon_category"],"simple")

    def test_non_example_armaments_and_blocked_original(self):
        resolver = Reconciliation(self.catalog)
        for key in ("weapon:spear","weapon:shortbow","weapon:flail","weapon:handaxe"):
            result = resolver.sheet(REVISION,key)
            self.assertTrue(result["fields"]["effects"]["value"],key)
            self.assertTrue(result["fields"]["weight"]["sources"],key)
        results = self.editor.catalogue(REVISION,{"category":"creature","q":"Inquisidor drow"})
        inquisitor = self.editor.sheet(REVISION,"canonical:"+results["rows"][0]["id"])["unified"]
        self.assertEqual(inquisitor["fields"]["abilities"]["value"]["strength"],{"score":11,"modifier":1})
        self.assertEqual(inquisitor["fields"]["abilities"]["status"],"blocked")

    def test_reject_circular_variant_dependencies(self):
        editor = self.editor
        base = editor.save({"scope":"homebrew","category":"weapon","data":{"name_es":"Base de prueba"}})["draft"]
        first = editor.save({"scope":"variant","source_ref":"draft:"+base["id"],
                             "data":{"name_es":"Variante inicial","fields":{}}})["draft"]
        second = editor.save({"scope":"variant","source_ref":"draft:"+first["id"],
                              "data":{"name_es":"Variante descendiente","fields":{}}})["draft"]
        with editor.workspace.connection(write=True) as db:
            db.execute("UPDATE draft SET source_ref=? WHERE id=?",("draft:"+second["id"],first["id"]))
        with self.assertRaisesRegex(Invalid,"ciclo"):
            editor.sheet(REVISION,"draft:"+second["id"])

    def test_non_weapon_variants_keep_compatibility_and_source_status(self):
        armor = self.editor.sheet(REVISION,"config:armor:breastplate/bonus/3")
        shield = self.editor.sheet(REVISION,"config:shield:shield/bonus/1")
        self.assertEqual(armor["data"]["fields"]["studio_profile"]["magic_ac_bonus"],3)
        self.assertEqual(shield["data"]["fields"]["studio_profile"]["ac_bonus"],2)
        self.assertEqual(shield["data"]["fields"]["studio_profile"]["magic_ac_bonus"],1)
        self.assertEqual(shield["configuration"]["kind"],"documentary_configuration")
        self.assertTrue(shield["configuration"]["description"])
        self.assertEqual(shield["configuration"]["sources"][0]["source_id"],"dmg")


if __name__=="__main__":
    unittest.main()
