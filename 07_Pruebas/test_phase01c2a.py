import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from test_phase01c2 import block
from common import compact, connect, migrate, register
from pdf_extractors import creatures, find_spells, magic_items, make, span_body, spells
from pdf_profiles import backgrounds, feat_prerequisite, options
from pdf_semantic_review import cell_status, classify, semantic, structural
from pdf_stage import stage_range, store_page
from pdf_tables import TableSpec, roll_groups, row_text
from pdf_text_review import distance_mentions, normalize_operands, semantic_mentions


class ContextualReviewTests(unittest.TestCase):
    def test_batch_rollback_preserves_previous_recipe_and_retries_only_the_failed_batch(self):
        book = {"id":"phb","page_offset":None}
        metadata = {"outline":[],"edition_verified":False}
        with TemporaryDirectory() as directory, closing(connect(Path(directory)/"work.sqlite")) as db:
            migrate(db)
            with pymupdf.open() as document:
                for number in (1,2):
                    page = document.new_page()
                    page.insert_text((55,75),f"Prueba {number}")
                with db:
                    register(db)
                    db.execute("INSERT INTO pdf_document VALUES(1,'phb','fixture',2,'{}')")
                    db.executemany("INSERT INTO pdf_run(id,scope,status,versions) VALUES(?,'pilot','running','{}')",
                                   [(1,),(2,)])
                    selected = [(n+1,store_page(db,1,1,book,document[n],document,"fixture",False)[0])
                                for n in range(2)]

                def complete(connection, run, recipe, elapsed, timing):
                    connection.execute("UPDATE pdf_run SET status='complete',metrics=? WHERE id=?",
                                       (compact({"batch":f"phb:{run}"}),run))

                one,two = ({"id":f"phb:{n}","pages":[n,n]} for n in (1,2))
                stage_range(db,1,1,book,document,metadata,selected,"fixture",batch=one,validate_batch=complete)
                def interrupted(*args):
                    raise KeyboardInterrupt
                with self.assertRaises(KeyboardInterrupt):
                    stage_range(db,2,1,book,document,metadata,selected,"fixture",batch=two,validate_batch=interrupted)
                self.assertEqual([row[0] for row in db.execute("SELECT run_id FROM pdf_recipe")],[1])
                stage_range(db,2,1,book,document,metadata,selected,"fixture",batch=two,validate_batch=complete)
                self.assertTrue(stage_range(db,1,1,book,document,metadata,selected,"fixture",batch=one)["cached"])
                self.assertEqual([row[0] for row in db.execute("SELECT run_id FROM pdf_recipe ORDER BY run_id")],[1,2])
    def test_chapter_marker_never_enters_profile_body(self):
        body = block("El efecto termina al concluir el asalto.",40,61)
        chapter = replace(block("Capítulo de prueba",40,73),kind="chapter")
        tail = block("Este texto pertenece al capítulo siguiente.",40,85)
        self.assertEqual(span_body([body,chapter,tail],0,3),([body],False))

    def test_numeric_glyph_grammar_keeps_nonoperands(self):
        fixed,changes = normalize_operands("A ld20, CD l3 y 1fdía; DROW, dlO y Club.")
        self.assertEqual(fixed,"A 1d20, CD 13 y 1/día; DROW, dlO y Club.")
        self.assertEqual({row["rule"] for row in changes},{"dice_glyph","dc_glyph","frequency_glyph"})
        self.assertTrue(all(row["review"]=="pending" and row["original"] for row in changes))

    def test_immunity_and_damage_do_not_share_effect_role(self):
        result = semantic_mentions("El área concede inmunidad al daño de trueno. Un relámpago inflige daño de fuego.")
        self.assertIn(("immunity","trueno"),[(r["role"],r.get("damage_type")) for r in result])
        self.assertIn(("dealt","fuego"),[(r["role"],r.get("damage_type")) for r in result])
        findings = list(semantic("spell",{"paragraphs":["La nube concede inmunidad al daño de trueno."],
                                              "damage_type_candidates":["trueno"]}))
        self.assertEqual(findings[0].code,"damage_role_conflict")
        self.assertEqual(classify(findings,"entity","matched"),"blocked")

    def test_distance_equivalence_keeps_original_unit(self):
        result = distance_mentions("Voló 30 pies, quedó a 9 m y viajó 1 milla.")
        self.assertEqual([r["unit"] for r in result],["feet","meters","miles"])
        self.assertEqual([r.get("grid_squares") for r in result],[6,6,None])
        self.assertEqual(result[1]["original"],"9 m")

    def test_ability_mismatch_retains_both_values_and_blocks(self):
        observed = {"abilities.wisdom":{"score":14,"modifier":3},"armor_class":17,"hit_points":15,
                    "speed_text":"5 pies FUE CON","challenge_rating":1}
        findings = [*structural("creature",observed),*semantic("creature",observed)]
        mismatch = next(f for f in findings if f.code=="ability_modifier_inconsistent")
        self.assertEqual(mismatch.value,{"score":14,"modifier":3})
        self.assertIn("ability_header_in_speed",{f.code for f in findings})
        self.assertEqual(classify(findings,"entity","matched"),"blocked")

    def test_missing_action_marker_uses_explicit_attack_and_not_passive_tail(self):
        values = ["CRIATURA DE PRUEBA","Bestia Mediana, neutral","Clase de armadura: 14",
                  "Puntos de golpe: 9 (2d8)","Velocidad: 30 pies","FUE DES CON",
                  "12 (+1) 10 (+0) 10 (+0) 8 (-1) 10 (+0) 8 (-1)","Desafío: 1/2 (100 PX)",
                  "Alerta. La criatura percibe luz.","Ataque múltiple. Realiza dos ataques.",
                  "Golpe. Ataque con arma: +3 a impactar. Impacto: 1d6 de daño.",
                  "Picotazo. Ataque con arma: +4 a impactar. Impacto: 2d6 de daño."]
        rows = [block(value,46 if i==5 else 40,50+i*12,ordinal=i+1,flags=16 if i>=8 else 0)
                for i,value in enumerate(values)]
        profile = next(creatures(rows))[1]
        self.assertEqual(profile.fields["speed_text"],"30 pies")
        self.assertEqual([r["name"] for r in profile.fields["actions"]],["Ataque múltiple","Golpe","Picotazo"])
        self.assertEqual([r["name"] for r in profile.fields["special_abilities"]],["Alerta"])

    def test_passive_attack_modifier_does_not_count_as_an_action(self):
        passive = {"name":"Ventaja contextual","text":"Si impacta con un ataque con arma, inflige daño adicional."}
        attack = {"name":"Golpe","text":"Ataque con arma: +4 a impactar, alcance 5 pies. Impacto: daño."}
        findings = list(semantic("creature",{"special_abilities":[passive,attack]}))
        self.assertEqual([f.value for f in findings if f.code=="action_in_passives"],["Golpe"])

    def test_header_gap_requires_next_aligned_label(self):
        source = [block("CONJURO DE MUESTRA",40,29), block("Encantamiento nivel 2",40,43),
                  block("Tiempo de lanzamiento: 1 acción",40,62),block("Alcance: 90 pies",40,75)]
        self.assertEqual(len(list(find_spells(source))),1)
        self.assertFalse(list(find_spells(source[:3])))
        self.assertFalse(list(find_spells(source[:3]+[block("Alcance: 90 pies",300,75,region=1)])))

    def test_stat_panel_reconstructs_challenge_without_treating_object_as_creature(self):
        values = ["DISPOSITIVO DE MUESTRA","Obj eto Grande","Clase de armadura: 14",
                  "Puntos de golpe: 9 (2d8)","DesafTo: 1 O (5900 PX)"]
        rows = [block(value,40,50+i*12,ordinal=i+1) for i,value in enumerate(values)]
        profile = next(creatures(rows))[1]
        self.assertEqual(profile.category,"equipment")
        self.assertEqual(profile.fields["challenge_rating"],10)
        self.assertEqual(profile.fields["challenge_operand_original"],"1 O")

    def test_feat_prerequisite_stops_at_change_of_type(self):
        heading = block("VIGILANTE SINTÉTICO", 50, 20)
        lines = [block("Requisitos: humano o",50,40,font="Italic",ordinal=2),
                 block("elfo",54,53,font="Italic",ordinal=3),
                 block("Puedes avisar a otra criatura.",50,66,ordinal=4)]
        candidate = make("feat",[heading])
        self.assertEqual(feat_prerequisite(candidate,lines),lines[2:])
        self.assertEqual(candidate.fields["prerequisite"],"humano o elfo")

    def test_random_table_keeps_missing_number_and_multiline_entry(self):
        spec = TableSpec("specialty","Ejemplo",(10,0,120,80),(10,32,120),("roll","entry"))
        rows = [[[(12,5,21,11,"d6")],[(34,5,72,11,"Entrada")]],
                [[],[(34,15,82,22,"Una fila")]],
                [[],[(34,24,90,31,"con dos líneas")]],
                [[(13,37,17,44,"2")],[(34,37,74,44,"Otra fila")]]]
        grid = roll_groups(rows,spec,lambda rect:"1" if rect[1]==15 else None)
        self.assertEqual(len(grid),3)
        self.assertEqual(row_text(grid[1]),[None,"Una fila con dos líneas"])

    def test_mixed_small_cap_heading_separates_adjacent_feats(self):
        rows = [block("PRIMER BENEFICIO",50,42,physical=169,size=10,ordinal=1),
                block("• Puedes hacer una cosa",50,55,physical=169,ordinal=2,flags=0),
                block("y luego aplicar su efecto.",58,66,physical=169,ordinal=3),
                block("SEGUNDO DE DOS Casos",50,90,physical=169,size=12,ordinal=4),
                block("Puedes ejecutar otra acción.",50,107,physical=169,ordinal=5)]
        result = [p for _,p in options(rows,"phb",{})]
        self.assertEqual([p.category for p in result],["feat","feat"])
        self.assertNotIn("SEGUNDO"," ".join(result[0].fields["paragraphs"]))
        self.assertIn("aplicar su efecto"," ".join(result[0].fields["benefits"]))

    def test_background_onset_does_not_absorb_adjacent_region(self):
        rows = [block("ANIMADOR",40,590,physical=129,ordinal=1),
                block("Competencias en habilidades: Interpretación.",40,604,physical=129,ordinal=2),
                block("d6 Ideal ajeno.",315,65,physical=129,ordinal=3,region=1),
                block("NOBLE",40,93,physical=130,ordinal=1)]
        current = next(backgrounds(rows,"phb"))[1]
        self.assertNotIn("Ideal ajeno"," ".join(current.fields["paragraphs"]))

    def test_magic_metadata_skips_interleaved_caption_and_stops_at_other_item(self):
        rows = [
            block("ESPADA PRIMERA",40,50,ordinal=1),block("Arma, rara",40,62,ordinal=2),
            block("(requiere sintonización)",40,74,ordinal=3),
            block("Su uso concede un beneficio.",40,90,ordinal=4),
            block("ESPADA SEGUNDA",40,120,ordinal=5),
            block("ETIQUETA DE IMAGEN",380,122,ordinal=6,size=6),
            block("Arma, rara",40,132,ordinal=7),
            block("Maldición propia de la segunda.",40,147,ordinal=8)]
        first,second = [item for _,item in magic_items(rows)]
        self.assertEqual(first.fields["attunement"],"required")
        self.assertEqual(second.fields["attunement"],"pending")
        self.assertNotIn("Maldición"," ".join(first.fields["paragraphs"]))
        self.assertEqual(second.name,"ESPADA SEGUNDA")

    def test_cell_absence_states_and_unlimited_value(self):
        self.assertEqual(cell_status(None,None,1,1,"slot_4"),"pending_review")
        self.assertEqual(cell_status("—",None,1,1,"slot_4"),"not_applicable")
        self.assertEqual(cell_status(None,2,1,1,"slot_4"),"reconstructed")
        self.assertEqual(cell_status(None,None,2,1,"feature"),"merged")
        from pdf_tables import value
        self.assertEqual(value("Ilimitadas"),{"mode":"unlimited"})

    def test_cross_page_prose_with_completed_paragraph(self):
        values = ["CONJURO DE PRUEBA","Evocación nivel 1","Tiempo de lanzamiento: 1 acción","Alcance: 30 pies",
                  "Componentes: V","Duración: Instantáneo"]
        rows = [block(value,40,555+i*12,ordinal=i+1) for i,value in enumerate(values)]
        rows.append(block("Termina el primer párrafo.",40,705,ordinal=7))
        next_page = ["El segundo párrafo continúa el mismo perfil.","OTRO CONJURO","Evocación nivel 2",
                     "Tiempo de lanzamiento: 1 acción","Alcance: 30 pies","Componentes: V","Duración: Instantáneo"]
        rows.extend(block(value,40,45+i*12,physical=2,ordinal=i+1) for i,value in enumerate(next_page))
        first = next(spells(rows))[1]
        self.assertIn("segundo párrafo"," ".join(first.fields["paragraphs"]))
        self.assertNotIn("OTRO CONJURO"," ".join(first.fields["paragraphs"]))
