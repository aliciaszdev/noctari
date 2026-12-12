"""Servidor HTTP de escritorio. Las rutas exponen operaciones cerradas."""
import argparse
import json
import logging
import mimetypes
import secrets
import sqlite3
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .audits import AUDITOR, AuditJobs, AuditReports
from .catalog import Catalog
from .coverage import class_coverage
from .editor import Editor
from .localization import automatic_preview
from .model import (ACCESS, BOOKS, DATABASE, FIELDS, IDENTITY_ACTIONS, ISSUE_ACTIONS, LINKS, REVISION, WORK,
                    Conflict, Invalid, Missing, compact, number)
from .workspace import Workspace


STATIC = Path(__file__).with_name("web")
sys.path.insert(0,str(AUDITOR))
from checks.eligibility import assess


class Studio:
    def __init__(self, path, workspace, reports=None):
        self.catalog = Catalog(path)
        self.catalog.revisions()
        self.workspace = Workspace(workspace,self.catalog)
        self.editor = Editor(self.workspace)
        self.reports = AuditReports() if reports is None else AuditReports(reports)
        self.jobs = AuditJobs(self.catalog,self.reports)
        self.token = secrets.token_urlsafe(32)

    def info(self):
        revisions = self.catalog.revisions()
        return {"revisions":revisions,"revision":revisions[0]["id"] if revisions else REVISION,
                "books":BOOKS,"categories":self.catalog.options(),"forms":FIELDS,"links":LINKS,"access":ACCESS,
                "issue_actions":ISSUE_ACTIONS,"identity_actions":IDENTITY_ACTIONS,"token":self.token,
                "editor":self.editor.info()}

    def dashboard(self, revision):
        result = self.catalog.dashboard(revision)
        history = self.reports.history(revision)
        return result | {"audit":history[0] if history else None,"coverage":self.reports.coverage(revision),
                         "validity":self.reports.publication(revision)}

    def candidate(self, revision, identifier):
        result = self.catalog.candidate_details(revision,identifier)
        result["decisions"] = self.workspace.decisions(revision,identifier)
        result["quality"] = self.quality(result)
        return result

    def quality(self, candidate):
        signed = self.reports.publication(candidate["revision_id"])
        audited = next((p for p in signed["eligible"] if p["id"]==candidate["id"]),None)
        if audited:
            return {**audited,"authority":signed["run_id"]}
        with self.catalog.connection() as db:
            rows = db.execute("""SELECT path,state,confidence FROM pdf_review_field
                        WHERE revision_id=? AND candidate_id=?""",(candidate["revision_id"],candidate["id"]))
            by_path = {}
            for row in rows:
                by_path.setdefault(row["path"],[]).append(dict(row))
            dependencies = []
            if candidate["origin_version_id"]:
                dependencies.append({"role":"origin_version","state":"linked_unconfirmed",
                                     "version_id":candidate["origin_version_id"]})
            field = candidate["fields"]
            if owner := field.get("documentary_owner") or field.get("spell_heading") or field.get("table_title"):
                dependencies.append({"role":"documentary_owner","state":"staged_unconfirmed","name":owner})
        outcome = assess(candidate,by_path,[i for i in candidate["issues"] if i["status"]=="open"],dependencies)
        return {"authority":None,**outcome}

    def publication(self, revision):
        report = self.reports.publication(revision)
        draft_rows = self.workspace.drafts({"state":"draft"})["rows"]
        return {**report,"drafts":draft_rows,"authorized":False}

    def listing(self, revision, filters):
        area = filters.get("area","documentary")
        result = self.catalog.list(revision,filters,area)
        if area=="issues":
            decisions = self.workspace.issue_summaries(revision,[r["issue_id"] for r in result["rows"]])
            for row in result["rows"]:
                row["decision"] = decisions.get(row["issue_id"])
        return result


class Handler(BaseHTTPRequestHandler):
    server_version = "NoctariStudio"
    timeout = 8

    @property
    def studio(self):
        return self.server.studio

    def log_message(self, fmt, *args):
        # Los nombres y los identificadores de expedientes permanecen en la interfaz local.
        return

    def reply(self, body, content_type="application/json; charset=utf-8", status=200, extra=None):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        policy = ("default-src 'self'; img-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; "
                  "base-uri 'none'; form-action 'self'")
        if content_type.startswith("text/html") and self.path.startswith("/reports/"):
            policy = "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'"
        self.send_header("Content-Security-Policy",policy)
        for key,value in (extra or {}).items():
            self.send_header(key,value)
        self.end_headers()
        self.wfile.write(body)

    def json(self, data, status=200):
        self.reply(compact(data).encode(),status=status)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def reject(self, message, write):
        size = self.headers.get("Content-Length","")
        if write and size.isascii() and size.isdecimal() and len(size)<=6 and int(size)<=450000:
            # Draining a bounded body lets Windows deliver the 403 before closing the socket.
            self.rfile.read(int(size))
        self.json({"error":message},403)

    def dispatch(self, write):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}",f"localhost:{port}"}
        try:
            if self.headers.get("Host","").lower() not in hosts:
                self.reject("Studio solo admite el host local.",write)
                return
            url = urlsplit(self.path)
            route = unquote(url.path)
            q = {key:values[-1] for key,values in parse_qs(url.query,max_num_fields=40).items()}
            if write:
                allowed_origins = {"http://"+host for host in hosts}
                if (self.headers.get("Origin") not in allowed_origins
                        or not secrets.compare_digest(self.headers.get("X-Studio-Token",""),self.studio.token)):
                    self.reject("La sesión local no autoriza esta escritura.",write)
                    return
                if self.headers.get_content_type()!="application/json":
                    raise Invalid("Se esperaba un formulario estructurado.")
                size = number(self.headers.get("Content-Length"),2,450000,"El tamaño del formulario")
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload,dict):
                    raise Invalid("Se esperaba un objeto de formulario.")
                self.json(self.write(route,payload))
            else:
                self.read(route,q)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,TimeoutError):
            return
        except Missing as error:
            self.json({"error":str(error)},404)
        except Conflict as error:
            self.json({"error":str(error)},409)
        except (ValueError,TypeError) as error:
            self.json({"error":str(error)},400)
        except (OSError,sqlite3.Error,RuntimeError) as error:
            logging.error("Operación de Studio: %s",error)
            self.json({"error":"La operación local no pudo completarse. Comprueba los archivos y vuelve a intentar."},500)

    def read(self, route, q):
        studio = self.studio
        catalog = studio.catalog
        revision = q.get("revision") or REVISION
        if route in ("/","/app.js","/editor.js","/reading.js","/unified.js","/administration.js","/localization.js","/style.css","/icons.svg"):
            path = STATIC/("index.html" if route=="/" else route.removeprefix("/"))
            self.reply(path.read_bytes(),mimetypes.guess_type(path)[0] or "application/octet-stream")
            return
        if route.startswith("/reports/"):
            parts = route.split("/")
            if len(parts)!=4 or parts[3] not in ("audit.html","audit.md","audit.json","AUDIT_REVIEW_01C3B1.md"):
                raise Missing("No existe ese recurso de auditoría.")
            path = studio.reports.folder(parts[2])/parts[3]
            if not path.is_file():
                raise Missing("Esta ejecución no generó ese formato.")
            self.reply(path.read_bytes(),mimetypes.guess_type(path)[0] or "text/plain; charset=utf-8")
            return
        if route=="/api/pdf":
            physical = number(q.get("physical"),1,4000,"La página física")
            image,width,height = catalog.render(revision,q.get("source"),physical,q.get("quality","normal"))
            self.reply(image,"image/png",extra={"X-Page-Size":f"{width},{height}"})
            return
        routes = {
            "/api/info":studio.info,
            "/api/dashboard":lambda:studio.dashboard(revision),
            "/api/catalog":lambda:studio.listing(revision,q),
            "/api/candidate":lambda:studio.candidate(revision,q.get("id")),
            "/api/evidence":lambda:catalog.evidence(revision,q.get("id"),q.get("field")),
            "/api/entity":lambda:catalog.canonical(q.get("id"),q.get("version")),
            "/api/drafts":lambda:studio.workspace.drafts(q),
            "/api/draft":lambda:studio.workspace.draft(q.get("id")),
            "/api/links":lambda:studio.workspace.links(q.get("ref"),q.get("page",1),q.get("access")=="true",
                                                        q.get("revision") or REVISION),
            "/api/audits":lambda:studio.reports.history(q.get("revision")),
            "/api/audit":lambda:studio.reports.details(q.get("run")),
            "/api/job":lambda:studio.jobs.status(q.get("id")),
            "/api/publication":lambda:studio.publication(revision),
            "/api/classes":lambda:class_coverage(catalog,revision),
            "/api/studio/catalog":lambda:studio.editor.catalogue(revision,q),
            "/api/studio/sheet":lambda:studio.editor.sheet(revision,q.get("ref"),q.get("edition"),q.get("version"),
                                                           q.get("display")=="compact",q.get("work_version")),
            "/api/studio/sheet-links":lambda:studio.editor.sheet_links(revision,q.get("ref"),q.get("edition"),q.get("kinds")),
            "/api/studio/review":lambda:studio.editor.review(revision,q.get("id")),
            "/api/studio/normalizations":lambda:studio.editor.normalizations(revision,q),
            "/api/studio/glossary":studio.editor.glossary,
            "/api/studio/translations":lambda:studio.editor.translations(q),
            "/api/studio/translation-catalogue":lambda:studio.editor.translation_catalogue(q),
        }
        operation = routes.get(route)
        if not operation:
            raise Missing("Ruta de Studio desconocida.")
        self.json(operation())

    def write(self, route, payload):
        studio = self.studio
        operations = {
            "/api/drafts":lambda:studio.workspace.create(payload),
            "/api/draft":lambda:studio.editor.change_draft(payload),
            "/api/decide":lambda:studio.workspace.decide(payload.get("area"),payload),
            "/api/links":lambda:studio.workspace.save_link(payload),
            "/api/audit":lambda:studio.jobs.start(payload.get("revision"),payload.get("mode")),
            "/api/cancel":lambda:studio.jobs.cancel(payload.get("id")),
            "/api/studio/sheet":lambda:studio.editor.save(payload),
            "/api/studio/effective":lambda:studio.editor.save_effective(payload),
            "/api/studio/effective/recover":lambda:studio.editor.recover_effective(payload),
            "/api/studio/impact":lambda:studio.editor.impact(payload),
            "/api/studio/relation":lambda:studio.editor.relate(payload),
            "/api/studio/review":lambda:studio.editor.resolve(payload),
            "/api/studio/normalizations":lambda:studio.editor.normalize_batch(payload),
            "/api/studio/glossary":lambda:studio.editor.save_glossary(payload),
            "/api/studio/glossary/impact":lambda:studio.editor.glossary_impact(payload),
            "/api/studio/translations":lambda:studio.editor.translate_batch(payload),
            "/api/studio/translations/preview":lambda:automatic_preview(studio.editor,payload.get("revision") or REVISION,payload),
        }
        operation = operations.get(route)
        if not operation:
            raise Missing("Operación de Studio desconocida.")
        return operation()


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db",type=Path,default=DATABASE)
    cli.add_argument("--workspace",type=Path,default=WORK/"studio.sqlite")
    cli.add_argument("--port",type=int,default=8765)
    cli.add_argument("--no-browser",action="store_true")
    args = cli.parse_args(argv)
    studio = Studio(args.db,args.workspace)
    with ThreadingHTTPServer(("127.0.0.1",args.port),Handler) as server:
        server.studio = studio
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Compendium Studio · {url}",flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            for job in list(studio.jobs.jobs):
                studio.jobs.cancel(job)
