import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"06_Aplicacion"))

from CompendiumStudio.coverage_c1 import INPUT, MAPPING, compare, exact_index, expected_key
from CompendiumStudio.reference_inventories import inspect, read_xlsx, snapshot


class ReferenceInventories(unittest.TestCase):
    def test_xlsx_preserves_coordinates_number_and_formula_without_execution(self):
        memory = io.BytesIO()
        with zipfile.ZipFile(memory,"w") as archive:
            archive.writestr("xl/workbook.xml",'<book xmlns:r="urn:r"><sheets><sheet name="Example" r:id="r1"/></sheets></book>')
            archive.writestr("xl/_rels/workbook.xml.rels",'<relationships><rel Id="r1" Target="worksheets/sheet1.xml" Type="x/worksheet"/></relationships>')
            archive.writestr("xl/sharedStrings.xml",'<sst><si><t>Título</t></si></sst>')
            archive.writestr("xl/worksheets/sheet1.xml",'<worksheet><sheetData>'
                '<row r="2"><c r="A2" t="s"><v>0</v></c><c r="C2" t="inlineStr"><is><t>Level</t></is></c></row>'
                '<row r="4"><c r="A4" t="str"><f>EXAMPLE()</f><v>Cached</v></c><c r="C4"><v>0</v></c></row>'
                '</sheetData></worksheet>')
            archive.writestr("xl/externalLinks/example.xml","no se lee")
        workbook,active = read_xlsx(memory.getvalue())
        self.assertEqual(workbook["Example"]["rows"],[(2,{0:"Título",2:"Level"},{}),(4,{0:"Cached",2:0},{0:"EXAMPLE()"})])
        self.assertEqual(active,["xl/externalLinks/example.xml"])

    def test_csv_rows_and_snapshot_are_stable_across_retries(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            path = folder/"example.csv"
            path.write_text('Title;Publication\n"Name, first";PHB\n\nSecond;XGE\n',encoding="utf-8-sig")
            spec = {"delimiter":";","sheets":{"CSV":{"category":"spell","columns":{"name_en":"Title","manual":"Publication"}}}}
            initial = snapshot(path,spec,folder/"history")
            self.assertEqual(initial,snapshot(path,spec,folder/"history"))
            self.assertEqual([row["row"] for row in initial["entries"]],[2,4])
            self.assertEqual(len(list((folder/"history").glob("*.json"))),1)
            path.write_text("Title;Publication\nOther;PHB\n",encoding="utf-8")
            revised = snapshot(path,spec,folder/"history")
            self.assertNotEqual(initial["version"],revised["version"])
            self.assertEqual(len(list((folder/"history").glob("*.json"))),2)

    def test_racial_publication_and_bilingual_conflict_are_kept_separate(self):
        row = {"file":"test.xlsx","sheet":"Races","row":4,"category":"race","role":"expected",
               "values":{"name_en":"Changeling","name_es":"Cambiante","manual_code":"MPMM"},
               "keys":{"name_en":"changeling","name_es":"cambiante"}}
        edition = {**row,"values":{**row["values"],"manual_code":"ERLW"}}
        self.assertNotEqual(expected_key(row),expected_key(edition))
        identities = {"a":{"name_en":"Changeling","name_es":"Replicante"},"b":{"name_en":"Shifter","name_es":"Cambiante"}}
        catalogue = {key:{"category":"race","labels":{lang:{data["name_"+lang]} for lang in ("es","en")},
                         "manuals":{"mpmm"},"parents":set(),"externals":set(),"records":{}}
                     for key,data in identities.items()}
        exact,spaced = exact_index(catalogue)
        from collections import defaultdict
        result = compare(row,identities,catalogue,exact,spaced,defaultdict(list),{"mpmm"})
        self.assertEqual(result["status"],"ambiguous")
        self.assertIsNone(result["identity"])
        self.assertTrue(result["cross_language_conflict"])

    @unittest.skipUnless(INPUT.is_dir(),"Se necesitan los inventarios privados aportados")
    def test_actual_inventory_sheet_counts_and_distinct_spells(self):
        specification = json.loads(MAPPING.read_text(encoding="utf-8"))
        results = [inspect(INPUT/name,config) for name,config in specification["files"].items()]
        rows = [row for result in results for row in result["entries"]]
        self.assertEqual(sum(row["role"]=="expected" for row in rows),808)
        self.assertEqual(sum(row["role"]=="context" for row in rows),28)
        self.assertEqual(len({expected_key(row) for row in rows if row["category"]=="spell"}),523)
        self.assertEqual(sum(len(result["sheets"]) for result in results),10)
