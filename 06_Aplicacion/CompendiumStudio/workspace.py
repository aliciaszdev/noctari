"""Servicios de escritura local versionada. Solo escriben la base de Studio."""
import json
import sqlite3
import uuid
from contextlib import contextmanager, nullcontext
from pathlib import Path

from . import effective
from .catalog import unpack
from .model import (ACCESS, FIELDS, IDENTITY_ACTIONS, ISSUE_ACTIONS, LINKS, REVISION, Conflict, Invalid, Missing,
                    compact, folded, literal_like, now, number, required)
from .profiles import approval_findings, validate


class Workspace:
    def __init__(self, path, catalog):
        self.path = path.resolve()
        self.catalog = catalog
        if self.path==catalog.path or (self.path.exists() and self.path.samefile(catalog.path)):
            raise Invalid("La base de Studio debe ser distinta del compendio.")
        existed = self.path.exists()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        # Acquire the lock before inspecting the version, including during simultaneous launches.
        with self.connection(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0 and not existed:
                self._apply_schema(db, Path(__file__).with_name("schema.sql"))
                db.execute("PRAGMA user_version=1")
                version = 1
            if version == 1:
                self._apply_schema(db, Path(__file__).with_name("migrations") / "002_editor.sql")
                version = 2
            if version == 2:
                self._apply_schema(db, Path(__file__).with_name("migrations") / "003_effective.sql")
            elif version != 3:
                raise Invalid("La base de Studio existente tiene un esquema desconocido.")

    @staticmethod
    def _apply_schema(db, path):
        statement = ""
        for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
            statement += line
            if sqlite3.complete_statement(statement):
                db.execute(statement)
                statement = ""

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path,timeout=8)
        db.row_factory = sqlite3.Row
        db.create_function("fold",1,folded,deterministic=True)
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def drafts(self, filters):
        page = number(filters.get("page",1),1,10000,"La página")
        limit = number(filters.get("limit",25),1,100,"El tamaño de página")
        where, values = ["state<>'purged'"],[]
        for field in ("scope","category","state"):
            if filters.get(field):
                where.append(field+"=?")
                values.append(filters[field])
        if filters.get("q"):
            where.append("""(fold(json_extract(data,'$.name_es')) LIKE ? ESCAPE '\\'
                         OR fold(json_extract(data,'$.name_en')) LIKE ? ESCAPE '\\'
                         OR EXISTS (SELECT 1 FROM json_each(data,'$.fields.studio_profile.translations') language,
                                           json_each(language.value,'$.aliases') alias
                                    WHERE fold(alias.value) LIKE ? ESCAPE '\\'))""")
            values.extend([literal_like(filters["q"])]*3)
        where = " WHERE " + " AND ".join(where)
        with self.connection() as db:
            count = db.execute("SELECT count(*) FROM current_draft"+where,values).fetchone()[0]
            order = "fold(name),id" if filters.get("sort") == "name" else "updated DESC,id"
            rows = db.execute("""SELECT id,category,scope,state,source_ref,version,updated,
                coalesce(nullif(json_extract(data,'$.name_es'),''),json_extract(data,'$.name_en')) AS name,
                json_extract(data,'$.name_es') AS name_es,
                json_extract(data,'$.name_en') AS name_en,
                json_extract(data,'$.fields.studio_profile') AS profile,
                json_extract(data,'$.fields.level') AS level
                FROM current_draft"""+where+f" ORDER BY {order} LIMIT ? OFFSET ?",[*values,limit,(page-1)*limit])
            return {"total":count,"page":page,"limit":limit,"rows":[unpack(row,"profile") for row in rows]}

    def _draft(self, db, identifier):
        row = db.execute("SELECT * FROM current_draft WHERE id=?",(identifier,)).fetchone()
        if not row:
            raise Missing("No existe el borrador solicitado.")
        return unpack(row,"data")

    def draft(self, identifier):
        with self.connection() as db:
            result = self._draft(db,identifier)
            result["history"] = [unpack(row,"data") for row in db.execute("""SELECT * FROM draft_version
                                              WHERE draft_id=? ORDER BY version DESC""",(identifier,))]
            for entry in result["history"]:
                previous = next((v["data"] for v in result["history"] if v["version"]==entry["previous"]),{})
                current = entry["data"]
                entry["changes"] = {key:{"before":previous.get(key),"after":current.get(key)}
                                    for key in previous.keys() | current.keys() if previous.get(key)!=current.get(key)}
            result["dependencies"] = self._dependencies(db,"draft:"+identifier)
            return result

    def ref(self, db, value):
        prefix,separator,key = str(value or "").partition(":")
        if not separator or not key or len(key)>270:
            raise Invalid("Selecciona un identificador de registro válido.")
        if prefix=="draft":
            draft = self._draft(db,key)
            return {"id":value,"name":draft["data"]["name_es"] or draft["data"]["name_en"],"category":draft["category"],
                    "name_es":draft["data"]["name_es"],"name_en":draft["data"]["name_en"],
                    "state":draft["state"],"fields":draft["data"].get("fields",{})}
        if prefix=="canonical":
            entity = self.catalog.canonical(key)
            return {"id":value,"name":entity["name_es"] or entity["name_en"] or key,
                    "name_es":entity["name_es"],"name_en":entity["name_en"],
                    "category":entity["category"],"version":entity.get("version"),
                    "fields":entity.get("record",{}).get("payload",{})}
        if prefix=="candidate":
            revision,slash,identifier = key.partition("/")
            if not slash:
                raise Invalid("El candidato requiere una revisión documental.")
            with self.catalog.connection() as original:
                candidate = self.catalog.candidate(original,revision,identifier)
            return {"id":value,"name":candidate["name"],"name_es":candidate["name"],"category":candidate["category"],"fields":candidate["fields"],
                    "revision":revision,"digest":candidate["digest"],"manual":candidate["source_id"]}
        raise Invalid("Tipo de identificador no admitido.")

    @staticmethod
    def content(payload, category, documentary=None):
        if not isinstance(payload,dict) or not isinstance(payload.get("fields",{}),dict):
            raise Invalid("El contenido del borrador debe tener campos estructurados.")
        name = required(payload.get("name_es") or payload.get("name_en"),"el nombre",250)
        name_es = payload.get("name_es") if "studio_profile" in payload.get("fields",{}) else payload.get("name_es") or name
        record = {"name_es":str(name_es or "").strip(),"name_en":str(payload.get("name_en") or "").strip(),
                  "fields":payload.get("fields",{})}
        if any(len(record[k])>250 for k in ("name_es","name_en")) or len(compact(record))>350000:
            raise Invalid("El borrador supera el tamaño permitido.")
        fields = record["fields"]
        if any(not isinstance(key,str) or not key.strip() or len(key)>120 for key in fields):
            raise Invalid("Hay nombres de campo inválidos.")
        # Source snapshots may carry readings outside the editor's typed grammar.
        # Validate changes while keeping the documentary values that were left alone.
        checked = fields if documentary is None else {
            key:value for key,value in fields.items() if key not in documentary or value!=documentary[key]
        }
        if category=="spell" and checked.get("level") is not None:
            checked["level"] = number(checked["level"],0,9,"El nivel del conjuro")
        if category in ("class","subclass") and checked.get("level") is not None:
            checked["level"] = number(checked["level"],1,20,"El nivel de clase")
        for key in ("armor_class","hit_points","charges"):
            if checked.get(key) is not None:
                checked[key] = number(checked[key],0,10000,key if key!="armor_class" else "La clase de armadura")
        if ((documentary is None or {"rows","column_keys"} & checked.keys()) and
                isinstance(fields.get("rows"),list) and isinstance(fields.get("column_keys"),list)):
            width = len(fields["column_keys"])
            if any(not isinstance(row,list) or len(row)!=width for row in fields["rows"]):
                raise Invalid("Todas las filas deben tener la misma cantidad de columnas.")
        if documentary is not None and isinstance(checked.get("studio_profile"),dict):
            profile = fields["studio_profile"]
            original = documentary.get("studio_profile",{})
            checked["studio_profile"] = {key:value for key,value in profile.items()
                                         if key not in original or value!=original[key]}
            validate(checked)
            checked["studio_profile"] = profile | checked["studio_profile"]
        else:
            validate(checked)
        fields.update(checked)
        return record

    def _append(self, db, identifier, version, state, data, reason, previous):
        db.execute("INSERT INTO draft_version VALUES(?,?,?,?,?,?,?)",
                   (identifier,version,state,compact(data),previous,now(),reason))

    def create(self, payload, transaction=None):
        scope = payload.get("scope","homebrew")
        if scope not in ("proposal","variant","homebrew"):
            raise Invalid("Elige el tipo de borrador.")
        category = payload.get("category")
        source = payload.get("source_ref") or None
        with (nullcontext(transaction) if transaction is not None else self.connection(write=True)) as db:
            origin = self.ref(db,source) if source else None
            if scope in ("proposal","variant") and not origin:
                raise Invalid("Selecciona el registro que da origen a la propuesta o variante.")
            if origin:
                category = origin["category"]
            if category not in self.catalog.options() and category not in FIELDS:
                raise Invalid("Elige una categoría del compendio.")
            content = payload.get("data") or ({"name_es":origin["name"],"name_en":origin.get("name_en"),
                                               "fields":origin["fields"]} if origin else {})
            if not payload.get("data") and category=="table" and origin and source.startswith("candidate:"):
                _, reference = source.split(":",1)
                revision,candidate = reference.split("/",1)
                cells = self.catalog.candidate_details(revision,candidate)["cells"]
                width = content["fields"].get("column_count",0)
                grid = {}
                for cell in cells:
                    if cell["column_no"]<width:
                        grid.setdefault(cell["row_no"],[None]*width)[cell["column_no"]] = cell["value"]
                content["fields"]["rows"] = list(grid.values())
            identifier = uuid.uuid4().hex
            db.execute("INSERT INTO draft VALUES(?,?,?,?,?)",(identifier,category,scope,source,now()))
            self._append(db,identifier,1,"draft",self.content(content,category),
                         required(payload.get("reason","Creación del borrador"),"el motivo"),None)
            if transaction is not None:
                return self._draft(db,identifier)
        return self.draft(identifier)

    def _dependencies(self, db, reference):
        rows = [dict(row) for row in db.execute("""SELECT id,source,target,kind FROM current_link
                        WHERE active AND (source=? OR target=? OR json_extract(data,'$.resource_ref')=?)
                        ORDER BY kind,id""",(reference,reference,reference))]
        derived = [{"source":"draft:"+r["id"],"target":reference,"kind":"derived","name":r["name"]}
                   for r in db.execute("""SELECT id,json_extract(data,'$.name_es') AS name FROM current_draft
                                          WHERE source_ref=? AND state<>'discarded'""",(reference,))]
        requirements = [{"source":"draft:"+r["id"],"target":reference,"kind":"prerequisite","name":r["name"]}
                        for r in db.execute("""SELECT DISTINCT d.id,json_extract(d.data,'$.name_es') AS name
                            FROM current_draft d,json_each(d.data,'$.fields.studio_profile.requirements') requirement
                            WHERE json_extract(requirement.value,'$.ref')=? AND d.state IN ('draft','hidden')""",
                                            (reference,))]
        return rows+derived+requirements

    def change(self, identifier, payload, transaction=None, resolved_fields=None):
        action = payload.get("action")
        with (nullcontext(transaction) if transaction is not None else self.connection(write=True)) as db:
            draft = self._draft(db,identifier)
            version = draft["version"]
            if payload.get("version")!=version:
                raise Conflict("El borrador cambió. Vuelve a abrir la versión más reciente.")
            state,data = draft["state"],draft["data"]
            reason = None
            if action=="edit":
                if state not in ("draft","hidden"):
                    raise Conflict("Restaura el borrador antes de editarlo.")
                data = self.content(payload.get("data"),draft["category"])
                if data==draft["data"]:
                    return draft
                if profile := data["fields"].get("studio_profile"):
                    profile.pop("editorial", None)
            elif action in ("approve","reject"):
                if state not in ("draft","hidden"):
                    raise Conflict("Restaura la ficha antes de tomar una decisión editorial.")
                if action=="approve":
                    if draft["scope"]=="proposal":
                        raise Conflict("La aprobación de una corrección oficial requiere un cotejo documental.")
                    if findings := approval_findings(draft["category"],resolved_fields if resolved_fields is not None else data["fields"]):
                        raise Invalid(" ".join(findings))
                data["fields"].setdefault("studio_profile",{})["editorial"] = action
            elif action=="restore":
                target = number(payload.get("restore_version"),1,version,"La versión que se restaura")
                row = db.execute("SELECT data FROM draft_version WHERE draft_id=? AND version=?",(identifier,target)).fetchone()
                if not row:
                    raise Missing("La versión seleccionada no existe.")
                state,data = "draft",json.loads(row[0])
            elif action in ("hide","archive","deactivate","discard"):
                dependencies = self._dependencies(db,"draft:"+identifier)
                if ((action in ("deactivate","discard") and dependencies) or
                        (action=="archive" and any(item["kind"]!="derived" for item in dependencies))):
                    raise Conflict("Retira o revisa las relaciones y los borradores dependientes antes de continuar.")
                state = {"hide":"hidden","archive":"archived","deactivate":"inactive","discard":"discarded"}[action]
                if state==draft["state"]:
                    return draft
            elif action=="duplicate":
                name = dict(data,name_es=required(payload.get("name"),"el nombre de la copia",250))
                new_id = uuid.uuid4().hex
                db.execute("INSERT INTO draft VALUES(?,?,?,?,?)",
                           (new_id,draft["category"],draft["scope"],"draft:"+identifier,now()))
                self._append(db,new_id,1,"draft",name,"Duplicación de la versión "+str(version),None)
            elif action=="purge":
                if (draft["scope"]=="proposal" or state!="discarded" or payload.get("confirmation")!="ELIMINAR"
                        or any(db.execute(query,params).fetchone() for query,params in (
                            ("SELECT 1 FROM draft WHERE source_ref=?",("draft:"+identifier,)),
                            ("SELECT 1 FROM link WHERE source=? OR target=?",("draft:"+identifier,)*2),
                            ("SELECT 1 FROM link_version WHERE json_extract(data,'$.resource_ref')=?",
                             ("draft:"+identifier,)),
                            ("SELECT 1 FROM decision WHERE json_extract(data,'$.draft_id')=?",(identifier,)),
                            ("""SELECT 1 FROM draft_version d,json_each(d.data,'$.fields.studio_profile.requirements') r
                                WHERE json_extract(r.value,'$.ref')=?""",("draft:"+identifier,)),
                        ))):
                    raise Conflict("Solo se puede eliminar un borrador descartado y sin referencias, confirmando ELIMINAR.")
                # El historial del compendio y sus referencias nunca se escriben aquí.
                db.execute("DELETE FROM draft_version WHERE draft_id=?",(identifier,))
                db.execute("DELETE FROM draft WHERE id=?",(identifier,))
                reason = required(payload.get("reason"),"la justificación")
                db.execute("""INSERT INTO decision(area,revision,subject,candidate,source_digest,action,data,reason,created)
                              VALUES('identity','','','','','purged',?,?,?)""",
                           (compact({"draft_id":identifier}),reason,now()))
            else:
                raise Invalid("Acción de borrador desconocida.")
            if action not in ("duplicate","purge"):
                self._append(db,identifier,version+1,state,data,required(payload.get("reason"),"la justificación"),version)
                if transaction is not None:
                    return self._draft(db,identifier)
        if action=="duplicate":
            return self.draft(new_id)
        return {"purged":True} if action=="purge" else self.draft(identifier)

    def decisions(self, revision, candidate):
        with self.connection() as db:
            return [unpack(row,"data") for row in db.execute("""SELECT * FROM decision WHERE revision=? AND candidate=?
                                     ORDER BY id DESC""",(revision,candidate))]

    def issue_summaries(self, revision, identifiers):
        if not identifiers:
            return {}
        marks=",".join("?" for _ in identifiers)
        with self.connection() as db:
            rows=db.execute("""SELECT subject,action,id,created FROM decision WHERE area='issue' AND revision=?
                AND subject IN ("""+marks+") ORDER BY id",(revision,*identifiers))
            return {row["subject"]:dict(row) for row in rows}

    def decide(self, area, payload):
        action = payload.get("action")
        choices = {"issue":ISSUE_ACTIONS,"identity":IDENTITY_ACTIONS}.get(area,{})
        if action not in choices:
            raise Invalid("Decisión desconocida.")
        revision,candidate = (payload.get(key) for key in ("revision","candidate"))
        with self.catalog.connection() as source:
            document = self.catalog.candidate(source,revision,candidate)
            subject = candidate if area=="identity" else payload.get("issue")
            row = None
            if area=="issue":
                row = source.execute("""SELECT field,code,value,status FROM pdf_review_issue
                    WHERE revision_id=? AND candidate_id=? AND id=?""",(revision,candidate,subject)).fetchone()
                if not row:
                    raise Missing("La incidencia no pertenece al candidato seleccionado.")
            field = payload.get("field") or (row["field"] if row else "name")
            locators = [r[0] for r in source.execute("""SELECT sequence FROM pdf_review_field
                                      WHERE revision_id=? AND candidate_id=? AND path=? ORDER BY sequence""",
                                                     (revision,candidate,field))]
        reason = required(payload.get("reason"),"la justificación")
        with self.connection(write=True) as db:
            last = db.execute("""SELECT id,action,data FROM decision WHERE area=? AND revision=? AND subject=?
                                ORDER BY id DESC LIMIT 1""",(area,revision,subject)).fetchone()
            expected = last["id"] if last else None
            if payload.get("previous")!=expected:
                raise Conflict("Ya existe una decisión posterior. Recarga el expediente.")
            details = {"field":field,"sequences":locators,"reference":str(payload.get("reference") or "")[:4000],
                       "page":document["physical"],"value":payload.get("value")}
            if row:
                details.update(observed=json.loads(row["value"]),code=row["code"])
                if action in ("propose","erratum"):
                    required(payload.get("reference"),"la fuente de la propuesta")
                if action=="propose" and payload.get("value") in (None,""):
                    raise Invalid("Indica el valor propuesto.")
                if action=="accept":
                    if not last or last["action"]!="propose":
                        raise Conflict("Confirma una propuesta registrada en el paso anterior.")
                    details["value"] = json.loads(last["data"])["value"]
                    required(payload.get("reference"),"la evidencia de la confirmación")
            else:
                target = payload.get("target")
                if action in ("equivalent","variant","revision","component","reference"):
                    match = self.ref(db,target)
                    if not target.startswith("canonical:"):
                        raise Invalid("Selecciona una identidad canónica existente.")
                    if action in ("equivalent","variant","revision") and match["category"]!=document["category"]:
                        raise Invalid("La categoría del destino no coincide con la del candidato.")
                    required(payload.get("reference"),"la evidencia del vínculo")
                details["target"] = target
            if len(compact(details))>100000:
                raise Invalid("Reduce el tamaño de la propuesta.")
            cursor = db.execute("""INSERT INTO decision(area,revision,subject,candidate,source_digest,action,data,
                 previous,reason,created) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                                (area,revision,subject,candidate,document["digest"],action,compact(details),
                                 expected,reason,now()))
            return unpack(db.execute("SELECT * FROM decision WHERE id=?",(cursor.lastrowid,)).fetchone(),"data")

    def links(self, reference, page=1, access=False, revision=REVISION):
        with self.connection() as db:
            origin = self.ref(db,reference)
            rows = [unpack(row,"data") for row in db.execute("""SELECT * FROM current_link
                    WHERE source=? OR target=? ORDER BY active DESC,created DESC LIMIT 150""",(reference,reference))]
            for row in rows:
                other = row["target"] if row["source"]==reference else row["source"]
                profile = self.ref(db,other)
                saved = effective.current(db,revision,other)
                if saved and saved["data"]:
                    profile = {**profile,**saved["data"]}
                row["name_es"],row["name_en"] = profile.get("name_es"),profile.get("name_en")
                row["other"] = row["name_es"] or row["name_en"] or profile["name"]
                row["history"] = [unpack(v,"data") for v in db.execute("""
                         SELECT * FROM link_version WHERE link_id=? ORDER BY version DESC""",(row["id"],))]
        canonical = reference.partition(":")[2] if reference.startswith("canonical:") else None
        return {"origin":origin,"drafts":rows,
                "canonical":self.catalog.relationships(canonical,page,access) if canonical else None}

    def save_link(self, payload, transaction=None):
        with (nullcontext(transaction) if transaction is not None else self.connection(write=True)) as db:
            link_id = payload.get("id")
            previous = db.execute("SELECT * FROM current_link WHERE id=?",(link_id,)).fetchone() if link_id else None
            if link_id and (not previous or payload.get("version")!=previous["version"]):
                raise Conflict("La relación cambió. Recarga su historial.")
            source,target,kind = (previous[k] if previous else payload.get(k) for k in ("source","target","kind"))
            if kind not in LINKS or source==target:
                raise Invalid("La relación requiere un tipo y dos registros distintos.")
            first,last = self.ref(db,source),self.ref(db,target)
            _,allowed,targets = LINKS[kind]
            if first["category"] not in allowed or targets and last["category"] not in targets:
                raise Invalid("Las categorías de origen y destino no admiten esta relación.")
            data = payload.get("data",{})
            active = not payload.get("archive",False)
            if payload.get("restore"):
                if not previous:
                    raise Invalid("Crea la relación antes de restaurar una versión.")
                restore = db.execute("SELECT data,active FROM link_version WHERE link_id=? AND version=?",
                                     (link_id,payload["restore"])).fetchone()
                if not restore:
                    raise Missing("No existe esa versión de la relación.")
                data,active = json.loads(restore["data"]),bool(restore["active"])
            if not active and previous and data=={}:
                data = json.loads(previous["data"])
            if not isinstance(data,dict):
                raise Invalid("Los requisitos deben ser campos estructurados.")
            if active and any(ref.get("state") in ("inactive","discarded","archived") for ref in (first,last)):
                raise Conflict("Un extremo está retirado. Restaura ese borrador antes de vincularlo.")
            if kind=="spell_access" and active:
                if data.get("mode") not in ACCESS:
                    raise Invalid("Selecciona la forma de acceso al conjuro.")
                if data.get("mode")=="resource" and not data.get("resource_ref"):
                    raise Invalid("Selecciona el registro del recurso independiente.")
                if resource := data.get("resource_ref"):
                    resource_record = self.ref(db,resource)
                    if resource_record["category"]!="resource" or resource_record.get("state") in (
                        "inactive","discarded","archived",
                    ):
                        raise Invalid("Selecciona un recurso disponible.")
                for key,lower,upper in (("class_level",1,20),("spell_level",0,9),("uses",1,1000)):
                    if data.get(key) not in (None,""):
                        data[key] = number(data[key],lower,upper,"El requisito numérico")
                required(data.get("reference"),"la fuente o evidencia del acceso")
            if active and db.execute("""SELECT 1 FROM current_link WHERE source=? AND target=? AND kind=?
                 AND id<>? AND active AND coalesce(json_extract(data,'$.mode'),'')=?""",
                                     (source,target,kind,link_id or "",data.get("mode",""))).fetchone():
                raise Conflict("Ya existe esa relación. Ábrela para editar sus requisitos.")
            if not previous:
                link_id = uuid.uuid4().hex
                db.execute("INSERT INTO link VALUES(?,?,?,?)",(link_id,source,target,kind))
            version = previous["version"]+1 if previous else 1
            reason = required(payload.get("reason"),"la justificación")
            db.execute("INSERT INTO link_version VALUES(?,?,?,?,?,?)",
                       (link_id,version,int(active),compact(data),reason,now()))
            return unpack(db.execute("SELECT * FROM current_link WHERE id=?",(link_id,)).fetchone(),"data")
