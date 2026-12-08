import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pymupdf

import test_compendium  # Añade los importadores al path al ejecutar el archivo directamente.
from common import connect, migrate, register
from pdf_extractors import creatures, magic_items, make, spells
from pdf_layout import Block, body_lines, layout, paragraphs, surface
from pdf_profiles import backgrounds, options
from pdf_stage import Resolver, review, run, stage_item, store_page
from pdf_tables import TableSpec, cell_words, join_table_segments, row_groups, row_text, value, vector_table


def block(text,x,y,*,physical=1,ordinal=1,region=0,size=10,font="Synthetic",flags=0,width=None):
    return Block(physical,ordinal,ordinal,ordinal,(x,y,x+(width or len(text)*4),y+size),text,text,font,size,flags,region)


class LayoutTests(unittest.TestCase):
    def test_native_text_frames_and_ligatures(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=400,height=500)
            page.insert_text((60,44),"Example native text")
            lines = list(surface(page))
        self.assertEqual(lines[0].raw,"Example native text")
        self.assertAlmostEqual(lines[0].x,60,places=1)
        self.assertEqual(lines[0].physical,1)

    def test_three_regions_and_wide_heading(self):
        blocks = [block("CAPÍTULO 1 · EJEMPLO",35,44,size=17,width=515)]
        for i in range(10):
            for x in (420,40,230):
                blocks.append(block("Texto de la columna de ejemplo",x,90+i*14,width=148))
        reconstructed,cuts = layout(blocks,600,780)
        self.assertEqual(len(cuts),2)
        self.assertEqual(reconstructed[0].region,-1)
        self.assertEqual([b.region for b in reconstructed[1:]], [0]*10+[1]*10+[2]*10)
        self.assertEqual([b.native for b in reconstructed[1:4]],[3,6,9])

    def test_paragraph_boundaries_and_continuation(self):
        body = [block("Esta línea sigue",40,40),block("en la misma columna.",40,52),
                block("Otro párrafo.",40,77)]
        self.assertEqual(paragraphs(body),["Esta línea sigue en la misma columna.","Otro párrafo."])

    def test_footer_is_not_description(self):
        entries,cuts = layout([block("CAPÍTULO 2",20,740),block("Una línea de contenido",20,50)],400,777)
        self.assertEqual(cuts,[])
        self.assertEqual([b.text for b in body_lines(entries)],["Una línea de contenido"])


class ExtractorTests(unittest.TestCase):
    def test_spell_multiline_title_metadata_and_cross_page(self):
        data = ["NOMBRE PARTIDO","EN DOS LÍNEAS","Evocación nivel 2 (ritual)","Tiempo de lanzamiento: 1 acción",
                "Alcance: 60 pies","Componentes: V, M (una piedra de 50 po)","Duración: Concentración, hasta 1 minuto",
                "Haz una tirada de salvación","de Destreza o recibe 3d8 de daño de fuego", "si entras en la zona"]
        rows = [block(t,40,65+i*12,ordinal=i+1) for i,t in enumerate(data)]
        rows.append(block("y permaneces allí.",40,30,physical=2))
        _,spell = next(spells(rows))
        self.assertEqual(spell.name,"NOMBRE PARTIDO EN DOS LÍNEAS")
        self.assertEqual(spell.fields["level"],2)
        self.assertEqual(spell.fields["material_cost"],{"amount":50,"currency":"po"})
        self.assertTrue(spell.fields["ritual"])
        self.assertTrue(spell.fields["concentration"])
        self.assertEqual(spell.fields["dice_candidates"],["3d8"])
        self.assertEqual(spell.fields["saving_ability_candidates"],["destreza"])
        self.assertEqual({b.physical for b in spell.evidence["paragraphs"][0]},{1,2})

    def test_creature_ability_axes_and_action(self):
        text = ["CRIATURA INVENTADA","Bestia Mediana, neutral","Clase de armadura: 14 (natural)",
                "Puntos de golpe: 9 (2d8)","Velocidad: 30 pies","12 (+1) 10 (+0) 10 (+0) 8 (-1) 10 (+0) 8 (-1)",
                "Sentidos: visión en la oscuridad 60 pies, Percepción pasiva 10","Desafío: 1/2 (100 PX)",
                "ACCIONES","Golpe. Ataque con arma: +3 a impactar. Impacto: 1d6+1 de daño."]
        rows = [block(t,40,50+i*12,ordinal=i+1,flags=16 if i==9 else 0) for i,t in enumerate(text)]
        _,profile = next(creatures(rows))
        self.assertEqual(profile.fields["armor_class"],14)
        self.assertEqual(profile.fields["challenge_rating"],0.5)
        self.assertEqual(profile.fields["passive_perception"],10)
        self.assertEqual(profile.fields["abilities.strength"],{"score":12,"modifier":1})
        self.assertEqual(profile.fields["actions"][0]["to_hit"],"+3")

    def test_chapter_heading_does_not_make_feat(self):
        rows = [block("DOTES",50,60,physical=167,size=15),block("ACTOR",50,470,physical=167,size=10),
                block("• Puedes elegir una aptitud.",50,485,physical=167,region=0)]
        records = [r for _,r in options(rows,"phb",{167:["Opciones de personaje"]})]
        self.assertEqual([(r.category,r.name) for r in records],[("heading","DOTES"),("feat","ACTOR")])

    def test_background_competencies_and_variant(self):
        rows = [block("ACÓLITO",50,40,physical=129),block("Competencias en habilidades: Perspicacia.",50,56,physical=129),
                block("Variante de ejemplo.",50,69,physical=129),block("ANIMADOR",50,83,physical=129)]
        _,item = next(backgrounds(rows,"phb"))
        self.assertEqual(item.fields["skills"],"Perspicacia.")
        self.assertEqual(len(item.fields["variant_headings"]),1)

    def test_magic_item_is_not_a_weapon_row(self):
        rows = [block("ANILLO DE EJEMPLO",50,50),block("Anillo, muy raro (requiere sintonización)",50,62),
                block("Tiene tres cargas.",50,76)]
        _,item = next(magic_items(rows))
        self.assertEqual(item.category,"magic_item")
        self.assertEqual(item.fields["rarity"],"muy raro")
        self.assertTrue(item.fields["attunement_mentioned"])
        self.assertEqual(item.fields["charge_mentions"],["Tiene tres cargas."])

    def test_numeric_and_table_geometry(self):
        self.assertEqual(value("1.500 po"),{"amount":1500,"currency":"po"})
        self.assertEqual(value("1/2"),{"numerator":1,"denominator":2})
        self.assertEqual(value("11–20"),{"minimum":11,"maximum":20})
        self.assertEqual(value("−3"),-3)
        self.assertEqual(value("2d8 + 5"),{"dice":"2d8+5"})
        self.assertEqual(value("2/00"),"2/00")
        with pymupdf.open() as doc:
            page = doc.new_page(width=500,height=600)
            for row,values in enumerate((("Resultado","Recompensa"),("1","30 po"),("2","10 po"))):
                for col,label in enumerate(values):
                    page.insert_text((45+150*col,60+20*row),label)
            for x in (40,185,335):
                page.draw_line((x,45),(x,105))
            for y in (45,65,85,105):
                page.draw_line((40,y),(335,y))
            spec = TableSpec("treasure","Tabla sintética",(40,45,335,105),(40,185,335),("roll","entry"))
            found = row_groups(cell_words(page,spec))
            blocks = list(surface(page))
            self.assertEqual(row_text(found[1]),["1","30 po"])
            vector = list(vector_table(page,blocks))[0]
            self.assertEqual(vector.fields["column_count"],2)
            self.assertEqual(len(vector.cells),6)

    def test_explicit_table_continuation_retains_page_coordinates(self):
        fragments = []
        for n in (1,2):
            anchor = block("Tabla sintética",40,50,physical=n)
            table = make("table",[anchor],"component")
            table.add("column_keys",["roll","entry"],[anchor])
            table.add("row_count",1,[anchor])
            table.add("first_row_role","header",[anchor])
            table.cells = [(0,0,1,1,n,(40,50,60,65),"d6","d6")]
            if n==2:
                table.context["continuation"] = True
            fragments.append(table)
        combined = list(join_table_segments(fragments))
        self.assertEqual(len(combined),1)
        self.assertEqual([cell[:5] for cell in combined[0].cells],[(0,0,1,1,1),(1,0,1,1,2)])
        self.assertTrue(combined[0].fields["segment_starts"][1]["repeated_header"])


class StagingTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name)/"test.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        migrate(self.db)
        with self.db:
            register(self.db)
            self.db.execute("""INSERT INTO pdf_document VALUES(1,'phb','test-sha',1,'{}')""")
            self.db.execute("""INSERT INTO pdf_run(id,scope,status,versions) VALUES(1,'inventory','running','{}')""")

    def test_cache_invalidates_and_staging_evidence_is_typed(self):
        db = self.db
        book = {"id":"fixture","page_offset":None}
        with pymupdf.open() as doc, db:
            page = doc.new_page(width=400,height=500)
            page.insert_text((44,40),"Regla para pruebas")
            page_id,cached,_ = store_page(db,1,1,book,page,doc,"v1",False)
            db.execute("INSERT INTO pdf_run(id,scope,status,versions) VALUES(2,'inventory','running','{}')")
            self.assertFalse(cached)
            self.assertEqual(store_page(db,2,1,book,page,doc,"v1",False)[:2],(page_id,True))
            db.execute("INSERT INTO pdf_run(id,scope,status,versions) VALUES(3,'pilot','running','{}')")
            newer,cached,_ = store_page(db,3,1,book,page,doc,"v2",False)
            self.assertFalse(cached)
            self.assertNotEqual(page_id,newer)
            data = review(db,"phb",1)
            self.assertEqual(data["blocks"][0]["raw"],"Regla para pruebas")
            b = block("Regla para pruebas",44,32)
            from dataclasses import replace
            item = make("rule_section",[replace(b,page_id=newer)],"component")
            item.add("difficulty",11,[item.anchor],"structured")
            stage_item(db,3,("phb","test-sha","v2"),"test",Resolver(db,"phb"),item)
            val = db.execute("SELECT value,field_value,physical,digest FROM pdf_evidence WHERE path='difficulty'").fetchone()
            self.assertEqual(tuple(val),("11",11,1,"test-sha"))
            self.assertEqual(db.execute("SELECT count(*) FROM entity_version").fetchone()[0],0)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_interrupted_run_is_recoverable(self):
        with patch("pdf_stage.manuals",return_value=iter(())),patch("pdf_stage.write_json"):
            result = run(self.db,self.path,"inventory")
        self.assertEqual(result["run"],2)
        states = self.db.execute("SELECT status FROM pdf_run ORDER BY id").fetchall()
        self.assertEqual([r[0] for r in states],["interrupted","complete"])
