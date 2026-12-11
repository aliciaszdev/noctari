"""Adaptador de solo lectura y ejecución cancelable de Noctari Auditor."""
import json
import re
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from .model import DATA, REPORTS, ROOT, Conflict, Invalid, Missing, read


RUN_ID = re.compile(r"\d{8}T\d{6}\.\d{6}Z")
AUDITOR = DATA/"Auditoria"


class AuditReports:
    def __init__(self, base=REPORTS):
        self.base = base

    @staticmethod
    def header(path):
        with path.open(encoding="utf-8") as stream:
            prefix = stream.read(65536)
        first, marker, _ = prefix.partition('\n  "checks":')
        return json.loads(first.rstrip().rstrip(",")+"}") if marker else read(path)

    def history(self, revision=None):
        rows = []
        for path in sorted(self.base.glob("*/audit.json"),reverse=True):
            if not RUN_ID.fullmatch(path.parent.name):
                continue
            try:
                report = self.header(path)
            except (OSError,ValueError):
                continue
            if revision and report.get("revision")!=revision:
                continue
            rows.append({**{key:report.get(key) for key in ("run_id","suite","revision","scope","dictamen",
                                                           "summary","created_utc","git")},
                         "html":f"/reports/{path.parent.name}/audit.html"})
            if len(rows)>=30:
                break
        return rows

    def folder(self, run_id):
        if not RUN_ID.fullmatch(str(run_id)):
            raise Invalid("Identificador de auditoría inválido.")
        path = (self.base/run_id).resolve()
        if path.parent!=self.base.resolve() or not (path/"audit.json").is_file():
            raise Missing("No existe un informe completo para esa auditoría.")
        return path

    def details(self, run_id):
        path = self.folder(run_id)
        report = read(path/"audit.json")
        controls = []
        for row in report.get("checks",[]):
            data = row.get("actual")
            affected = []
            if row["status"]=="FAIL" and isinstance(data,dict):
                for issue in data.get("rows",[]) or []:
                    if not isinstance(issue,dict):
                        continue
                    if identifier := issue.get("candidate_id"):
                        affected.append({"id":identifier,"name":issue.get("name",identifier)})
                if (candidate := data.get("after",{})) and (identifier := candidate.get("candidate_id")):
                    affected.append({"id":identifier,"name":data.get("name",identifier)})
            controls.append({**{k:row.get(k) for k in ("id","description","severity","status","explanation")},
                             "candidates":affected})
        return {"controls":controls,"previous":report.get("previous"),"decisions":report.get("decisions"),
                "performance":report.get("performance")}

    def publication(self, revision):
        for report in self.history(revision):
            path = self.base/report["run_id"]/"DEMOSTRACION_APTITUD_01C3A.json"
            if path.is_file():
                data = read(path)
                if data.get("sha256") and data.get("revision")==revision:
                    return {"run_id":report["run_id"],"eligible":data["aptos"],"summary":data["resumen"]}
        return {"run_id":None,"eligible":[],"summary":None}

    def coverage(self, revision):
        for report in self.history(revision):
            path = self.base/report["run_id"]/"COBERTURA_01C3A.json"
            if path.is_file():
                data = read(path)
                if data:
                    return data["groups"]
        return []


class AuditJobs:
    def __init__(self,catalog,reports):
        self.catalog = catalog
        self.reports = reports
        self.jobs = {}
        self.lock = threading.RLock()

    def start(self,revision,mode):
        if mode not in ("quick","full"):
            raise Invalid("Elige auditoría rápida o completa.")
        entry = next((row for row in self.catalog.revisions() if row["id"]==revision),None)
        if not entry:
            raise Missing("No existe esa revisión documental.")
        phase = entry["phase"] or "01C2A"
        if phase not in ("01C2A","01C2B","01C3A"):
            raise Invalid("La suite no reconoce esta fase documental.")
        with self.lock:
            if any(row["state"] in ("running","cancelling") for row in self.jobs.values()):
                raise Conflict("Ya se está ejecutando una auditoría.")
            if len(self.jobs)>=20:
                del self.jobs[next(iter(self.jobs))]
            identifier = uuid.uuid4().hex
            cmd = [sys.executable,"-X","utf8","-u",str(AUDITOR/"audit.py"),"--phase",phase,
                   "--revision",revision,"--mode",mode,"--db",str(self.catalog.path),"--offline","--progress"]
            if mode=="full" and phase=="01C3A":
                manifest = DATA/"Informes/Privados/01c3a/cotejos_demostracion.json"
                if manifest.is_file() and read(manifest).get("revision")==revision:
                    cmd.extend(["--adjudications",str(manifest)])
            process = subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                       text=True,encoding="utf-8",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.jobs[identifier] = {"id":identifier,"process":process,"state":"running","count":0,"last":None,
                                     "mode":mode,"revision":revision,"run_id":None,"error":None}
            threading.Thread(target=self._collect,args=(identifier,),daemon=True).start()
        return self.status(identifier)

    def _collect(self,identifier):
        job = self.jobs[identifier]
        process = job["process"]
        recent = []
        with process.stdout:
            for line in process.stdout:
                line = line.strip()
                with self.lock:
                    if line.startswith("@@STUDIO "):
                        last = json.loads(line.removeprefix("@@STUDIO "))
                        job.update(last=last,count=job["count"]+1)
                    elif RUN_ID.fullmatch(Path(line).name):
                        job["run_id"] = Path(line).name
                    if line:
                        recent = (recent+[line])[-5:]
        code = process.wait()
        with self.lock:
            state = "cancelled" if job["state"]=="cancelling" else "finished" if code in (0,2,3) else "failed"
            job.update(state=state,exit_code=code,error="\n".join(recent) if state=="failed" else None)

    def status(self, identifier):
        with self.lock:
            if identifier not in self.jobs:
                raise Missing("La auditoría solicitada ya no está en esta sesión.")
            return {key:value for key,value in self.jobs[identifier].items() if key!="process"}

    def cancel(self, identifier):
        with self.lock:
            self.status(identifier)
            job = self.jobs[identifier]
            if job["state"]=="running":
                job["state"] = "cancelling"
                job["process"].terminate()
        return self.status(identifier)
