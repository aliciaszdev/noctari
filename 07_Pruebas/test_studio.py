import http.client
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"06_Aplicacion"))
sys.path.insert(0,str(ROOT/"05_Datos/Importadores"))

from CompendiumStudio.audits import AuditReports
from CompendiumStudio.catalog import Catalog
from CompendiumStudio.coverage import class_coverage
from CompendiumStudio.model import DATABASE, REVISION, Conflict, Invalid, Missing
from CompendiumStudio.server import Handler, Studio, ThreadingHTTPServer
from CompendiumStudio.workspace import Workspace
from common import connect, migrate, register


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db_path=self.root/"original.sqlite"
        with closing(connect(self.db_path)) as db:
            migrate(db)
            with db:
                register(db)
                db.execute("""INSERT INTO import_run(id,source_id,fingerprint,started,elapsed_ms,status,
                    read_count,new_count,duplicate_count) VALUES(1,'phb','hash','today',0,'complete',2,2,0)""")
                for version,key,category,name_es,name_en in (
                    (1,"spell:step","spell","Paso de prueba","Trial Step"),(2,"class:test","class","Clase de prueba","Trial Class"),
                ):
                    db.execute("INSERT INTO entity VALUES(?,?,?,'official','es')",(key,category,key))
                    db.execute("""INSERT INTO entity_version(id,entity_id,source_id,run_id,external_id,file,page,digest,payload,active)
                         VALUES(?,?,'phb',1,?,'local',1,'hash','{}',1)""",(version,key,key))
                    db.executemany("INSERT INTO label(entity_id,version_id,lang,name,role) VALUES(?,?,?,?,'name')",
                                   [(key,version,"es",name_es),(key,version,"en",name_en)])
                db.execute("INSERT INTO pdf_revision(id,versions,baseline_sha,metrics) VALUES('r1','{}','hash','{}')")
                db.execute("""INSERT INTO pdf_review_page VALUES('r1',1,'phb','hash',1,'1','native','columns',
                             '[]','{}','[]','native_text')""")
                db.execute("""INSERT INTO pdf_review_block VALUES('r1',1,1,1,0,'paragraph','[1,2,3,4]',
                              'Lectura original','Lectura reconstruida')""")
                db.execute("""INSERT INTO pdf_review_candidate VALUES('r1','cand',1,1,'spell','Paso de prueba',
                             'entity','proposed','spell:step',1,'{}','{"level":2,"paragraphs":["Prueba"]}','[]','blocked')""")
                db.execute("""INSERT INTO pdf_review_field VALUES('r1','cand','level',0,1,1,'2','observed',
                             'native','candidate')""")
                db.execute("""INSERT INTO pdf_review_issue VALUES('r1','err','cand',1,1,'invalid',
                              'critical','Caso de prueba','level','2','open')""")
        self.initial=self.db_path.read_bytes()
        self.catalog=Catalog(self.db_path)
        self.workspace=Workspace(self.root/"studio.sqlite",self.catalog)

    def tearDown(self):
        self.assertEqual(self.initial,self.db_path.read_bytes())

    def create(self, name="Borrador", category="spell"):
        return self.workspace.create({"category":category,"scope":"homebrew",
                                       "data":{"name_es":name,"fields":{}}})

    def test_create_edit_cancel_and_restore(self):
        draft=self.create()
        reservation=self.workspace.draft(draft["id"])
        reservation["data"]["name_es"]="Cambio cancelado"
        self.assertEqual(self.workspace.draft(draft["id"])["data"]["name_es"],"Borrador")
        changed=self.workspace.change(draft["id"],{"version":1,"action":"edit","reason":"Cotejo",
          "data":{"name_es":"Cambio guardado","fields":{"level":2}}})
        self.assertEqual(changed["version"],2)
        self.assertEqual(changed["history"][0]["changes"]["name_es"],
                         {"before":"Borrador","after":"Cambio guardado"})
        with self.assertRaises(Conflict):
            self.workspace.change(draft["id"],{"version":1,"action":"archive","reason":"Desactualizado"})
        result=self.workspace.change(draft["id"],{"version":2,"action":"restore","restore_version":1,"reason":"Restaurar base"})
        self.assertEqual((result["version"],result["data"]["name_es"]),(3,"Borrador"))

    def test_duplicate_archive_restore_and_retirement(self):
        draft=self.create()
        duplicate=self.workspace.change(draft["id"],{"version":1,"action":"duplicate","name":"Una copia"})
        self.assertNotEqual(draft["id"],duplicate["id"])
        with self.assertRaises(Conflict):
            self.workspace.change(draft["id"],{"version":1,"action":"discard","reason":"Tiene derivados"})
        archived=self.workspace.change(duplicate["id"],{"version":1,"action":"archive","reason":"Fin de revisión"})
        self.assertEqual(archived["state"],"archived")
        restored=self.workspace.change(duplicate["id"],{"version":2,"action":"restore","restore_version":1,"reason":"Volver"})
        self.assertEqual(restored["state"],"draft")
        self.workspace.change(duplicate["id"],{"version":3,"action":"discard","reason":"Descartado"})
        with self.assertRaises(Conflict):
            self.workspace.change(duplicate["id"],{"version":4,"action":"purge","reason":"Propio"})
        result=self.workspace.change(duplicate["id"],{"version":4,"action":"purge","reason":"Propio","confirmation":"ELIMINAR"})
        self.assertTrue(result["purged"])
        with self.assertRaises(Missing):
            self.workspace.draft(duplicate["id"])

    def test_only_workspace_is_writable(self):
        with self.assertRaises(Invalid):
            Workspace(self.db_path,self.catalog)
        with self.catalog.connection() as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("UPDATE pdf_review_issue SET severity='low'")
        draft=self.workspace.create({"source_ref":"candidate:r1/cand","scope":"variant","reason":"Trabajo local"})
        self.assertEqual(draft["data"]["fields"]["level"],2)
        self.assertEqual(self.catalog.candidate_details("r1","cand")["status"],"blocked")

    def test_evidence_and_issue_proposal_are_versioned_without_changing_original(self):
        data=self.catalog.evidence("r1","cand","level")[0]
        self.assertEqual((data["value"], data["raw"], data["bbox"]),(2,"Lectura original",[1,2,3,4]))
        payload={"revision":"r1","candidate":"cand","issue":"err","reference":"Página 1","reason":"Cotejo",
                 "action":"propose","previous":None,"value":3}
        proposed=self.workspace.decide("issue",payload)
        with self.assertRaises(Conflict):
            self.workspace.decide("issue",payload)
        agreed=self.workspace.decide("issue",payload|{"action":"accept","previous":proposed["id"],"value":None})
        self.assertEqual(agreed["data"]["value"],3)
        self.assertEqual((agreed["source_digest"],agreed["data"]["sequences"]),("hash",[0]))
        opened=self.workspace.decide("issue",payload|{"action":"reopen","previous":agreed["id"]})
        self.assertEqual(opened["previous"],agreed["id"])
        original=self.catalog.candidate_details("r1","cand")
        self.assertEqual((original["fields"]["level"],original["issues"][0]["severity"],
                          original["issues"][0]["status"]),(2,"critical","open"))

    def test_canonical_decisions_keep_same_category_and_contain_trace(self):
        choice={"revision":"r1","candidate":"cand","action":"equivalent","reference":"Original",
                "target":"canonical:class:test","previous":None,"reason":"Propuesta revisada"}
        with self.assertRaises(Invalid):
            self.workspace.decide("identity",choice)
        result=self.workspace.decide("identity",choice|{"target":"canonical:spell:step"})
        self.assertEqual(result["data"]["target"],"canonical:spell:step")
        self.assertEqual(result["revision"],"r1")

    def test_spell_access_is_bidirectional_and_requires_evidence(self):
        spell=self.create("Conjuro asociado")
        source,target="canonical:class:test","draft:"+spell["id"]
        details={"source":source,"target":target,"kind":"spell_access","reason":"Prueba",
                 "data":{"mode":"always_prepared","class_level":3}}
        with self.assertRaises(Invalid):
            self.workspace.save_link(details)
        details["data"]["reference"]="Clase, p. 1"
        row=self.workspace.save_link(details)
        self.assertEqual(self.workspace.links(source)["drafts"][0]["id"],row["id"])
        self.assertEqual(self.workspace.links(target)["drafts"][0]["id"],row["id"])
        with self.assertRaises(Conflict):
            self.workspace.change(spell["id"],{"version":1,"action":"deactivate","reason":"Afecta vínculos"})
        removed=self.workspace.save_link({"id":row["id"],"version":1,"archive":True,"reason":"Archivar"})
        self.assertEqual(removed["active"],0)
        restored=self.workspace.save_link({"id":row["id"],"version":2,"restore":1,"reason":"Restaurar"})
        self.assertEqual(restored["data"]["mode"],"always_prepared")
        self.assertEqual(len(self.workspace.links(target)["drafts"][0]["history"]),3)

    def test_interrupted_transaction_does_not_leave_half_a_draft(self):
        with patch.object(self.workspace,"_append",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.create("Interrumpido")
        with self.workspace.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM draft").fetchone()[0],0)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertIsNone(db.execute("PRAGMA foreign_key_check").fetchone())
        self.assertEqual(self.create("Reanudado")["version"],1)

    def test_resource_access_uses_a_stable_reference(self):
        created=self.create("Reserva propia","resource")
        spell=self.create("Columna vinculada")
        resource="draft:"+created["id"]
        details={"source":"canonical:class:test","target":"draft:"+spell["id"],"kind":"spell_access",
                 "reason":"Cotejo","data":{"mode":"resource","reference":"Fuente local"}}
        with self.assertRaises(Invalid):
            self.workspace.save_link(details)
        details["data"]["resource_ref"]=resource
        outcome=self.workspace.save_link(details)
        self.assertEqual(outcome["data"]["resource_ref"],resource)
        self.assertEqual(self.workspace.draft(created["id"])["dependencies"][0]["id"],outcome["id"])
        with self.assertRaises(Conflict):
            self.workspace.change(created["id"],{"version":1,"action":"deactivate","reason":"Dependencia activa"})

    def test_paginated_search_queries_data_without_losing_names(self):
        with closing(connect(self.db_path)) as db:
            with db:
                db.executemany("""INSERT INTO pdf_review_candidate VALUES('r1',?,1,1,'equipment',?,'entity',
                     'pending',NULL,NULL,'{}','{}','[]','extracted')""",
                               [(str(i),f"Prueba {i:04}") for i in range(3000)])
        self.initial=self.db_path.read_bytes()
        page=self.catalog.list("r1",{"category":"equipment","page":2,"limit":20})
        self.assertEqual((page["total"],len(page["rows"]),page["rows"][0]["name"]),(3000,20,"Prueba 0020"))
        match=self.catalog.list("r1",{"q":"trial step","lang":"en"})
        self.assertEqual([r["id"] for r in match["rows"]],["cand"])
        self.assertEqual(self.catalog.list("r1",{"q":"%'"})["total"],0)
        result=class_coverage(self.catalog,"r1")
        self.assertEqual(len(result["classes"]),1)
        self.assertIsNone(result["classes"][0]["spell_list_structured_coverage"])

    def test_audit_history_reads_only_local_run_directories(self):
        base=self.root/"reports"
        run=base/"20261211T200241.023446Z"
        run.mkdir(parents=True)
        (run/"audit.json").write_text(json.dumps({"run_id":run.name,"revision":"r1","checks":[
            {"id":"REG","status":"FAIL","description":"Ancla","actual":{"after":{"candidate_id":"cand"}}}]},indent=2))
        reports=AuditReports(base)
        self.assertEqual(reports.history("r1")[0]["run_id"],run.name)
        self.assertEqual(reports.details(run.name)["controls"][0]["candidates"][0]["id"],"cand")
        with self.assertRaises(Invalid):
            reports.folder("../reports")

    def test_http_draft_creation_and_unavailable_publication(self):
        application=Studio(self.db_path,self.root/"api.sqlite",self.root/"reports")
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            server.studio=application
            worker=threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                with closing(http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=10)) as client:
                    origin=f"http://127.0.0.1:{server.server_port}"
                    payload=json.dumps({"scope":"homebrew","category":"spell","data":{"name_es":"Vía HTTP","fields":{}}})
                    headers={"Origin":origin,"Content-Type":"application/json","X-Studio-Token":application.token}
                    client.request("POST","/api/drafts",payload,headers|{"Origin":"https://example.test"})
                    response=client.getresponse();self.assertEqual(response.status,403);response.read()
                    client.request("POST","/api/drafts",payload,headers)
                    response=client.getresponse();self.assertEqual(response.status,200)
                    created=json.loads(response.read())
                    self.assertEqual(created["data"]["name_es"],"Vía HTTP")
                    client.request("POST","/api/publish","{}",headers)
                    response=client.getresponse();self.assertEqual(response.status,404);response.read()
            finally:
                server.shutdown()
                worker.join()


@unittest.skipUnless(DATABASE.is_file(),"No consta el ejemplar local de la fase")
class StudioLocalEvidence(unittest.TestCase):
    def test_real_pdf_evidence_and_five_critical_incidences(self):
        catalog=Catalog(DATABASE)
        if REVISION not in {r["id"] for r in catalog.revisions()}:
            self.skipTest("Falta la revisión documental 01C.3A")
        cases=catalog.list(REVISION,{"severity":"critical"},"issues")
        self.assertEqual(cases["total"],5)
        row=next(row for row in cases["rows"] if row["physical"]==104)
        evidence=catalog.evidence(REVISION,row["id"],"abilities.strength")[0]
        self.assertEqual(evidence["field_value"],{"score":11,"modifier":1})
        image,width,height=catalog.render(REVISION,row["source_id"],row["physical"],"normal")
        self.assertTrue(image.startswith(b"\x89PNG") and width>0 and height>0)
        catapulta=catalog.list(REVISION,{"q":"catapulta","severity":"high"},"issues")
        self.assertEqual(catapulta["rows"][0]["code"],"prose_geometry_conflict")
