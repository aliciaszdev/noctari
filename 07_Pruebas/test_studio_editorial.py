import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"06_Aplicacion"))

from CompendiumStudio.catalog import Catalog
from CompendiumStudio.editor import Editor
from CompendiumStudio.editorial import disposition, editorial_counts
from CompendiumStudio.model import DATABASE, REVISION
from CompendiumStudio.reconcile_fields import project
from CompendiumStudio.workspace import Workspace


class EditorialEvidence(unittest.TestCase):
    def test_alignment_does_not_infer_equivalence_from_a_name(self):
        record = {"kind":"entity","resolution":"pending","category":"feat","fields":{"paragraphs":["Texto local"]},
                  "canonical_id":None,"origin_version_id":None}
        self.assertEqual(disposition(record,1,["independent-key"],set())[0],"proposal")
        self.assertEqual(disposition(record,1,["independent-key"],{"feat:another"})[0],"ambiguous")
        self.assertEqual(disposition(record,2,["independent-key"],set())[0],"ambiguous")
        self.assertEqual(disposition({**record,"kind":"fragment"},1,["independent-key"],set())[0],"expediente")
        self.assertEqual(disposition(record,1,[],set())[0],"unlinked")

    def test_quantities_keep_source_specific_notation_and_units(self):
        raw = {"table_fields":{"Cost":"200 gp","Speed":"40 ft.","Carrying Capacity":"1,320 lb.","Weight":"3 lb."}}
        measured = project("vehicle",raw,"5thsrd","en","entity")
        self.assertEqual(measured["capacity"],{"amount":1320,"unit":"lb"})
        self.assertEqual(measured["speed"],{"amount":40,"unit":"ft"})
        self.assertEqual(measured["cost"],{"amount":200,"unit":"po"})
        self.assertNotIn("cost",project("vehicle",raw,"document","es","entity"))
        raw["table_fields"]["Cost"] = "1,20 gp"
        self.assertNotIn("cost",project("vehicle",raw,"5thsrd","en","entity"))

    def test_progression_keeps_subclass_owner_and_observed_number_only(self):
        parent = {"index":"origin","name":"Subclase"}
        raw = {"class":{"index":"context"},"subclass":parent,"level":3,
               "prof_bonus":None,"class_specific":{"documented_counter":2}}
        fields = project("progression",raw,"bits","en","entity")
        self.assertEqual(fields["parent"],parent)
        self.assertNotIn("proficiency_bonus",fields)
        self.assertEqual(fields["resources"],raw["class_specific"])


@unittest.skipUnless(DATABASE.is_file(),"Se necesita el compendio local")
class LocalEditorial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.editor = Editor(Workspace(Path(cls.temporary.name)/"studio.sqlite",Catalog(DATABASE)))

    def test_every_candidate_has_one_destination_and_a_stable_reference(self):
        index = self.editor.editorial.index(REVISION)
        counts = editorial_counts(index,{row["category"] for row in index["candidates"]})
        records = index["candidates"]
        self.assertEqual(len(records),len({row["id"] for row in records}))
        self.assertEqual(sum(row["extracted_candidates"] for row in counts["categories"].values()),len(records))
        self.assertTrue(all(row["digest"] and row["physical"] for row in records))
        self.assertTrue(all(row["origin_version_id"] and row["canonical_id"] for row in records if row["state"]=="linked"))
        measured = {(row["manual"],row["category"]):row["expected_total"] for row in counts["manuals"]
                    if row["expected_total"] is not None}
        self.assertEqual(measured,{("phb","class"):12,("phb","race"):9})

    def test_catalogue_exposes_proposal_without_creating_private_or_canonical_record(self):
        selection = self.editor.catalogue(REVISION,{"view":"working","category":"feat","status":"pending","limit":100})
        proposals = [row for row in selection["rows"] if row["type"]=="candidate" and row["state"]=="proposal"]
        self.assertEqual(len(proposals),73)
        row = proposals[0]
        result = self.editor.sheet(REVISION,f"candidate:{REVISION}/{row['id']}")
        self.assertEqual(result["editorial"]["state"],"proposal")
        self.assertEqual(result["provenance"]["digest"],row["digest"])
        self.assertEqual(self.editor.workspace.drafts({})["total"],0)

    def test_lazy_spell_access_preserves_class_core_and_reports_levels(self):
        ref = "canonical:class:ranger"
        compact = self.editor.sheet(REVISION,ref,compact_reading=True)["unified"]
        complete = self.editor.sheet(REVISION,ref)["unified"]
        self.assertEqual(compact["completion"],complete["completion"])
        self.assertFalse(compact["relations"])
        links = self.editor.sheet_links(REVISION,ref,None,"spell_access")["rows"]
        self.assertEqual(len(links),sum(row["kind"]=="spell_access" for row in complete["relations"]))
        self.assertTrue(all(row["sources"] and row["spell_level"] in range(10) for row in links))

    def test_pagination_merges_proposals_and_canonical_metadata_in_sorted_order(self):
        filters = {"view":"working","category":"feat","limit":10}
        first = self.editor.catalogue(REVISION,filters)
        second = self.editor.catalogue(REVISION,dict(filters,page=2))
        combined = self.editor.catalogue(REVISION,dict(filters,limit=20))
        self.assertEqual(combined["total"],first["total"])
        self.assertEqual(first["rows"]+second["rows"],combined["rows"])
        self.assertEqual(len({(row["type"],row["id"]) for row in combined["rows"]}),20)
