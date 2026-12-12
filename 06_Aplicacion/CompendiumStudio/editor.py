"""Composes documentary evidence, private revisions and editor transactions."""
import copy
import hashlib
import json
import uuid

from .catalog import unpack
from .model import REVISION, Conflict, Invalid, Missing, compact, folded, now, number, required
from .profiles import (ABILITIES, REQUIREMENT_TARGETS, VERIFIED_EQUIPMENT, VERIFIED_NAMES, VOCABULARY, ability_modifier,
                       approval_findings, from_catalogue, from_document, validate)


GLOSSARY = (
    ("Strength", "Fuerza", "characteristic"), ("Dexterity", "Destreza", "characteristic"),
    ("Armor Class", "Clase de Armadura", "stat"), ("Hit Points", "Puntos de golpe", "stat"),
    ("Saving Throw", "Tirada de salvación", "rule"), ("Slashing", "Cortante", "damage_type"),
    ("Piercing", "Perforante", "damage_type"), ("Bludgeoning", "Contundente", "damage_type"),
    ("Spell Slot", "Espacio de conjuro", "magic"), ("Attunement", "Sintonización", "magic"),
    ("Finesse", "Sutil", "weapon_property"), ("Versatile", "Versátil", "weapon_property"),
    ("Reach", "Gran alcance", "weapon_property"),
)
REVIEW_ACTIONS = {
    "correct": "La lectura queda confirmada. La discrepancia reglamentaria continúa abierta.",
    "confirmed_extraction": "La extracción queda cotejada. La coherencia reglamentaria se revisa por separado.",
    "extraction_error": "El fallo de extracción queda registrado. La ficha original conserva el valor extraído.",
    "erratum": "La errata queda documentada. Indica la fuente que acredita su alcance.",
    "compare": "La segunda fuente queda registrada como evidencia para la revisión.",
    "correct_ability": "Se guardará una corrección en una propuesta privada y se comprobará la característica.",
    "personal_exception": "La excepción se guardará en una variante privada. La incidencia oficial queda abierta.",
    "reject": "Se recomendará excluir el candidato en esta revisión de Studio.",
    "pending": "El candidato quedará en revisión.",
    "reopen": "Se reabre el cotejo local y se conservan todas las versiones del campo.",
    "undo": "Se recupera la decisión anterior. Si la última decisión creó una corrección, se restaura su valor previo.",
}


def translation_hash(value):
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


class Editor:
    def __init__(self, workspace):
        self.workspace = workspace
        self.catalog = workspace.catalog

    def info(self):
        with self.catalog.connection() as db:
            rows = db.execute("""SELECT id,category,coalesce(name_es,name_en) AS name FROM canonical_entity
                WHERE category IN ('size','creature_type','alignment','language','condition')
                ORDER BY category,fold(name),id""")
            library = {}
            for row in rows:
                library.setdefault(row["category"],{})[row["id"]] = row["name"]
        return {"vocabulary": VOCABULARY, "review_actions": REVIEW_ACTIONS,"library":library}

    def catalogue(self, revision, filters):
        area = filters.get("view", "canonical")
        query = dict(filters, studio="yes")
        if area == "drafts":
            return self.workspace.drafts(query)
        if area not in ("canonical", "documentary"):
            raise Invalid("Selecciona una forma de consulta del catálogo.")
        result = self.catalog.list(revision, query, area)
        if area=="canonical" and revision==REVISION and any(row["category"] in ("weapon","armor") for row in result["rows"]):
            with self.catalog.connection() as db:
                placeholders = ",".join("?" for _ in VERIFIED_EQUIPMENT)
                matches = {row["canonical_id"]:unpack(row,"fields") for row in db.execute(
                    "SELECT * FROM pdf_review_candidate_page WHERE revision_id=? AND id IN ("+placeholders+")",
                    (revision,*VERIFIED_EQUIPMENT))}
        else:
            matches = {}
        for row in result["rows"]:
            raw = row.pop("editor_fields", None)
            summary = row.pop("editor_summary",None)
            if raw:
                row["profile"], row["normalizations"] = from_document({
                    **row, "revision_id": revision, "fields": json.loads(raw),
                })
                row["original_name"] = row["name"]
                row["name"] = next((p["proposal"] for p in row["normalizations"] if p["field"]=="name"),row["name"])
            elif row["id"] in matches:
                row["profile"],row["normalizations"] = from_document(matches[row["id"]])
            elif summary:
                fields = json.loads(summary)
                row["profile"] = from_catalogue(row["category"],fields)
                row["level"] = fields.get("level")
        return result

    def _document_data(self, document, english=None):
        fields = copy.deepcopy(document["fields"])
        profile, normalizations = from_document(document)
        fields["studio_profile"] = profile
        name = next((p["proposal"] for p in normalizations if p["field"]=="name"),document["name"])
        return {"name_es": name, "name_en": english or "", "fields": fields}, normalizations

    def matching_documents(self, revision, identifier):
        with self.catalog.connection() as db:
            return [dict(row) for row in db.execute("""SELECT id,name,source_id,physical,printed,resolution,status
                FROM pdf_review_candidate_page WHERE revision_id=? AND canonical_id=? AND kind='entity'
                ORDER BY CASE status WHEN 'blocked' THEN 1 ELSE 0 END,source_id,physical,id LIMIT 25""",
                                                   (revision,identifier))]

    def sheet(self, revision, reference):
        with self.workspace.connection() as db:
            origin = self.workspace.ref(db, reference)
            drafts = [dict(row) for row in db.execute("""SELECT id,version,scope,state FROM current_draft
                WHERE source_ref=? AND state IN ('draft','hidden') ORDER BY updated DESC,id LIMIT 25""", (reference,))]
        category = origin["category"]
        provenance, related, normalizations = None, [], []
        if reference.startswith("candidate:"):
            parsed_revision, _, candidate = reference.partition(":")[2].partition("/")
            document = self.catalog.candidate_details(parsed_revision, candidate)
            english = None
            if document["canonical_id"] and document["resolution"] not in ("ambiguous", "rejected"):
                identity = self.catalog.canonical(document["canonical_id"])
                english = identity.get("name_en")
            data, normalizations = self._document_data(document, english)
            provenance = {key:document[key] for key in ("id","revision_id","source_id","physical","printed","status","digest")}
            if document["canonical_id"]:
                related = self.matching_documents(parsed_revision,document["canonical_id"])
        elif reference.startswith("canonical:"):
            identifier = reference.partition(":")[2]
            related = self.matching_documents(revision, identifier)
            identity = self.catalog.canonical(identifier)
            fields = origin["fields"] | {"studio_profile":from_catalogue(category,origin["fields"])}
            data = {"name_es":identity["name_es"] or "","name_en":identity["name_en"] or "","fields":fields}
            if version := next((r for r in identity["versions"] if r["version_id"]==identity.get("version")), None):
                provenance = {"source_id":version["source_id"],"status":identity.get("record",{}).get("review")}
            for match in related:
                if revision==REVISION and (match["id"] in VERIFIED_EQUIPMENT or match["id"] in VERIFIED_NAMES):
                    document = self.catalog.candidate_details(revision,match["id"])
                    data, normalizations = self._document_data(document,origin.get("name_en"))
                    provenance = {key:document[key] for key in
                                  ("id","revision_id","source_id","physical","printed","status","digest")}
                    break
        else:
            draft = self.workspace.draft(reference.partition(":")[2])
            data = draft["data"]
            original = draft.get("source_ref") or ""
            if original.startswith("candidate:"):
                parsed_revision, _, candidate = original.partition(":")[2].partition("/")
                with self.catalog.connection() as db:
                    document = self.catalog.candidate(db,parsed_revision,candidate)
                provenance = {key:document[key] for key in ("id","revision_id","source_id","physical","printed","status","digest")}
            elif original.startswith("canonical:"):
                related = self.matching_documents(revision,original.partition(":")[2])
            translations = data["fields"].get("studio_profile",{}).get("translations",{})
            source_es = translations.get("es",{}).get("description","")
            source_en = translations.get("en",{}).get("description","")
            stale = [lang for lang,original_text in (("en",source_es),("es",source_en))
                     if translations.get(lang,{}).get("description_original_hash") not in
                     (None,translation_hash(original_text))]
            return {"category":category,"data":data,"draft":draft,"findings":validate(copy.deepcopy(data["fields"])),
                    "approval_findings":approval_findings(category,copy.deepcopy(data["fields"])),
                "provenance":provenance,"documents":related,"stale_translations":stale}
        return {"category":category,"data":data,"provenance":provenance,"documents":related,
                "drafts":drafts,"findings":validate(copy.deepcopy(data["fields"])),"normalizations":normalizations}

    def save(self, payload):
        reason = "Edición desde la ficha"
        operations = payload.get("links",[])
        if not isinstance(operations,list) or len(operations)>50 or any(not isinstance(op,dict) for op in operations):
            raise Invalid("Revisa las relaciones pendientes de guardar.")
        with self.workspace.connection(write=True) as db:
            identifier = payload.get("id")
            body = copy.deepcopy(payload.get("data"))
            payload = dict(payload,data=body)
            if isinstance(body,dict) and isinstance(body.get("fields"),dict):
                profile = body["fields"].get("studio_profile",{})
                if not isinstance(profile,dict):
                    raise Invalid("Revisa los campos del formulario.")
                profile.pop("editorial",None)
                translations = profile.get("translations",{})
                if isinstance(translations,dict) and all(isinstance(t,dict) for t in translations.values()):
                    prior = (self.workspace._draft(db,identifier)["data"]["fields"].get("studio_profile",{})
                             .get("translations",{}) if identifier else {})
                    for lang, source in (("en","es"),("es","en")):
                        translation = translations.get(lang,{})
                        text = translation.get("description")
                        source_text = translations.get(source,{}).get("description")
                        if isinstance(text,str) and text and isinstance(source_text,str):
                            if translation.get("state") in ("reviewed","official") and (
                                text!=prior.get(lang,{}).get("description") or
                                translation.get("state")!=prior.get(lang,{}).get("state")
                            ):
                                translation["description_original_hash"] = translation_hash(source_text)
            if identifier:
                saved = self.workspace.change(identifier,dict(payload,action="edit",reason=reason),db)
            else:
                if payload.get("scope")=="proposal" and payload.get("source_ref") and db.execute("""
                    SELECT 1 FROM current_draft WHERE source_ref=? AND scope='proposal' AND state IN ('draft','hidden')
                """,(payload["source_ref"],)).fetchone():
                    raise Conflict("Ya existe una propuesta abierta. Abre esa versión de trabajo.")
                saved = self.workspace.create(dict(payload,reason=reason),db)
            for requirement in saved["data"]["fields"].get("studio_profile",{}).get("requirements",[]):
                if target := requirement.get("ref"):
                    if not str(target).startswith(("canonical:","draft:","candidate:")):
                        target = "canonical:"+str(target)
                    related = self.workspace.ref(db,target)
                    if related["category"] not in REQUIREMENT_TARGETS.get(requirement["kind"],()):
                        raise Invalid("La ficha seleccionada no coincide con el tipo de requisito.")
                    if related.get("state") in ("archived","inactive","discarded"):
                        raise Conflict("Restaura la ficha relacionada antes de usarla como requisito.")
            for operation in operations:
                self._save_relation(db, "draft:"+saved["id"], operation)
        return self.sheet("", "draft:" + saved["id"])

    def _save_relation(self, db, reference, operation):
        link_id = operation.get("id")
        if link_id:
            link = db.execute("SELECT source,target FROM link WHERE id=?", (link_id,)).fetchone()
            if not link or reference not in link:
                raise Invalid("La relación no pertenece a esta ficha.")
        else:
            other = required(operation.get("other"),"la ficha relacionada",270)
            source, target = (other, reference) if operation.get("from_other") else (reference, other)
            operation = dict(operation, source=source, target=target)
        return self.workspace.save_link(dict(operation,reason="Edición de relaciones desde la ficha"),db)

    def relate(self, payload):
        with self.workspace.connection(write=True) as db:
            reference = payload.get("ref")
            self.workspace.ref(db,reference)
            return self._save_relation(db,reference,payload)

    def review(self, revision, identifier):
        source = self.catalog.candidate_details(revision, identifier)
        with self.workspace.connection() as db:
            issues = []
            for issue in source["issues"]:
                history = [unpack(r,"data") for r in db.execute("""SELECT * FROM decision
                    WHERE area='issue' AND revision=? AND subject=? ORDER BY id DESC""",(revision,issue["id"]))]
                effective = self._effective(history)
                correction = self._effective(history,{"correct_ability","personal_exception","reject","reopen","pending"})
                reading = self._effective(history,{"correct","confirmed_extraction","extraction_error","erratum"})
                state = "open"
                if correction and correction["action"]=="reject":
                    state = "rejected"
                if correction and correction["action"] in ("correct_ability","personal_exception"):
                    details = correction["data"]
                    draft = self.workspace._draft(db,details["draft_id"])
                    current = draft["data"]["fields"].get("studio_profile",{}).get("abilities",{}).get(details["ability"])
                    if draft["state"] in ("draft","hidden") and current == details["value"]:
                        state = "corrected" if correction["action"] == "correct_ability" else "exception"
                issues.append({**issue,"state":state,"effective":effective,"correction":correction,
                               "reading":reading,"history":history})
        return {"issues":issues,"candidate":identifier,"revision":revision,"name":source["name"]}

    @staticmethod
    def _effective(history, actions=None):
        skipped = set()
        for decision in history:
            if decision["id"] in skipped:
                continue
            if decision["action"]=="undo":
                skipped.add(decision["data"]["undone"])
            elif actions is None or decision["action"] in actions:
                return decision
        return None

    def resolve(self, payload):
        revision,candidate,subject = (payload.get(key) for key in ("revision","candidate","issue"))
        action = payload.get("action")
        if action not in REVIEW_ACTIONS:
            raise Invalid("Elige una acción de revisión.")
        document = self.catalog.candidate_details(revision,candidate)
        issue = next((i for i in document["issues"] if i["id"]==subject), None)
        if not issue:
            raise Missing("La incidencia no pertenece a esta ficha.")
        reason = required(payload.get("reason"),"la justificación")
        reference = (required(payload.get("reference"),"la referencia del cotejo")
                     if action in ("erratum","compare","correct_ability") else "")
        source_ref = f"candidate:{revision}/{candidate}"
        with self.workspace.connection(write=True) as db:
            history = [unpack(row,"data") for row in db.execute("""SELECT * FROM decision
                WHERE area='issue' AND revision=? AND subject=? ORDER BY id DESC""",(revision,subject))]
            previous = history[0]["id"] if history else None
            if previous != payload.get("previous"):
                raise Conflict("La incidencia cambió. Vuelve a abrir la revisión.")
            details = {"field":issue["field"],"reference":reference,"observed":issue["observed"],
                       "page":issue["physical"],"code":issue["code"]}
            if action in ("correct_ability","personal_exception"):
                details.update(self._correct_ability(db,source_ref,document,issue,action,payload,reason))
            if action=="undo":
                effective = self._effective(history)
                if not effective:
                    raise Conflict("No hay una decisión que se pueda deshacer.")
                details["undone"] = effective["id"]
                data = effective["data"]
                if "draft_id" in data:
                    self._undo_correction(db,data,reason)
            db.execute("""INSERT INTO decision(area,revision,subject,candidate,source_digest,action,data,previous,reason,created)
                VALUES('issue',?,?,?,?,?,?,?,?,?)""",
                       (revision,subject,candidate,document["digest"],action,compact(details),previous,reason,now()))
        return self.review(revision,candidate)

    def _correct_ability(self, db, source_ref, document, issue, action, payload, reason):
        ability = issue["field"].removeprefix("abilities.")
        if issue["code"]!="ability_modifier_inconsistent" or ability not in ABILITIES:
            raise Invalid("Este ajuste se aplica a discrepancias de característica.")
        scope = "variant" if action=="personal_exception" else "proposal"
        score = number(payload.get("score"),1,30,"La puntuación")
        expected = ability_modifier(score)
        modifier = number(payload.get("modifier",expected),-30,30,"El modificador")
        if scope=="proposal" and modifier!=expected:
            raise Invalid(f"La puntuación {score} corresponde a {expected:+d}.")
        row = db.execute("""SELECT id FROM current_draft WHERE source_ref=? AND scope=? AND state IN ('draft','hidden')
            ORDER BY updated DESC,id LIMIT 1""",(source_ref,scope)).fetchone()
        if row:
            draft = self.workspace._draft(db,row["id"])
        else:
            initial,_ = self._document_data(document)
            draft = self.workspace.create({"scope":scope,"source_ref":source_ref,"data":initial,"reason":reason},db)
        data = copy.deepcopy(draft["data"])
        values = data["fields"].setdefault("studio_profile",{}).setdefault("abilities",{})
        previous_value = values.get(ability)
        value = {"score":score,"modifier":modifier}
        values[ability] = value
        saved = self.workspace.change(draft["id"],{"version":draft["version"],"action":"edit",
                                                   "data":data,"reason":reason},db)
        return {"ability":ability,"value":value,"prior_value":previous_value,"draft_id":saved["id"],
                "draft_version":saved["version"],"scope":scope}

    def _undo_correction(self, db, details, reason):
        draft = self.workspace._draft(db,details["draft_id"])
        data = copy.deepcopy(draft["data"])
        values = data["fields"].get("studio_profile",{}).get("abilities",{})
        ability = details["ability"]
        if values.get(ability) != details["value"]:
            raise Conflict("El campo tiene cambios posteriores. Revisa su historial antes de deshacer.")
        if details["prior_value"] is None:
            values.pop(ability,None)
        else:
            values[ability] = details["prior_value"]
        self.workspace.change(draft["id"],{"version":draft["version"],"action":"edit","data":data,"reason":reason},db)

    def normalizations(self, revision, filters):
        page = number(filters.get("page",1),1,10000,"La página")
        limit = number(filters.get("limit",25),1,100,"El tamaño de página")
        with self.catalog.connection() as db:
            self.catalog.revision(db,revision)
            verified = tuple(VERIFIED_NAMES) if revision==REVISION else ()
            exact = " OR id IN (" + ",".join("?" for _ in verified) + ")" if verified else ""
            rows = db.execute("""SELECT id,revision_id,name,category,kind,fields,digest,source_id,physical,printed
                FROM pdf_review_candidate_page WHERE revision_id=?
                  AND ((kind='entity' AND category IN ('weapon','armor','shield','equipment','tool'))""" + exact + """)
                  AND (?='' OR source_id=?) ORDER BY source_id,physical,id""",
                              (revision,*verified,filters.get("manual",""),filters.get("manual","")))
            proposed = []
            for row in rows:
                source = unpack(row,"fields")
                _,changes = from_document(source)
                if changes:
                    proposed.append({key:source[key] for key in (
                        "id","name","kind","source_id","physical","printed","digest"
                    )} | {"changes":changes})
        return {"total":len(proposed),"page":page,"limit":limit,"rows":proposed[(page-1)*limit:page*limit]}

    def normalize_batch(self, payload):
        revision = required(payload.get("revision"),"la revisión",128)
        selected = payload.get("items")
        if not isinstance(selected,list) or not 1<=len(selected)<=50:
            raise Invalid("Selecciona de una a cincuenta propuestas.")
        result = []
        with self.workspace.connection(write=True) as db:
            for item in selected:
                if not isinstance(item,dict):
                    raise Invalid("Revisa las filas seleccionadas.")
                identifier = required(item.get("id"),"el expediente",128)
                source_ref = f"candidate:{revision}/{identifier}"
                with self.catalog.connection() as original:
                    source = self.catalog.candidate(original,revision,identifier)
                if source["digest"] != item.get("digest"):
                    raise Conflict("La huella del manual cambió. Vuelve a previsualizar el lote.")
                data,changes = self._document_data(source)
                if not changes:
                    raise Invalid("La ficha no contiene una normalización aplicable.")
                if source["kind"] not in ("entity","partial"):
                    raise Invalid("El resultado corrige una etiqueta documental. Su clasificación requiere cotejo.")
                existing = db.execute("""SELECT id FROM current_draft WHERE source_ref=? AND scope='proposal'
                    AND state<>'discarded' LIMIT 1""",(source_ref,)).fetchone()
                if existing:
                    result.append({"id":existing["id"],"status":"existing"})
                    continue
                saved = self.workspace.create({"scope":"proposal","source_ref":source_ref,"data":data,
                                               "reason":"Normalización con evidencia del expediente"},db)
                result.append({"id":saved["id"],"status":"created"})
        return {"results":result}

    def glossary(self):
        builtins = [{"id":f"builtin-{i}","version":0,"english":en,"spanish":es,"context":context,
                     "source":"Vocabulario de Studio"} for i,(en,es,context) in enumerate(GLOSSARY,1)]
        with self.workspace.connection() as db:
            saved = {r["id"]:dict(r) for r in db.execute("SELECT * FROM current_glossary")}
        return {"rows":sorted(({r["id"]:r for r in builtins} | saved).values(),key=lambda row:folded(row["english"]))}

    def save_glossary(self, payload):
        identifier = payload.get("id") or uuid.uuid4().hex
        values = [required(payload.get(key),label,250) for key,label in (
            ("english","el término en inglés"),("spanish","el término en español"),
            ("context","el contexto"),("source","la procedencia"),
        )]
        with self.workspace.connection(write=True) as db:
            row = db.execute("SELECT version FROM current_glossary WHERE id=?",(identifier,)).fetchone()
            version = row[0] if row else 0
            if payload.get("version",0)!=version:
                raise Conflict("El glosario cambió. Vuelve a abrirlo antes de guardar.")
            db.execute("INSERT INTO glossary_version VALUES(?,?,?,?,?,?,?)",
                       (identifier,version+1,*values,now()))
        return self.glossary()

    def translations(self, filters):
        page = number(filters.get("page",1),1,1000,"La página")
        category = filters.get("category","")
        with self.catalog.connection() as db:
            active = dict(db.execute("""SELECT count(*) AS total,count(nullif(name_es,'')) AS es,
                count(nullif(name_en,'')) AS en FROM canonical_entity WHERE (?='' OR category=?)""",
                                     (category,category)).fetchone())
        with self.workspace.connection() as db:
            counts = dict(db.execute("""SELECT count(*) AS total,count(nullif(json_extract(data,'$.name_es'),'')) AS es,
                count(nullif(json_extract(data,'$.name_en'),'')) AS en,
                count(nullif(json_extract(data,'$.fields.studio_profile.translations.es.description'),'')) AS description_es,
                count(nullif(json_extract(data,'$.fields.studio_profile.translations.en.description'),'')) AS description_en
                FROM current_draft WHERE (?='' OR category=?) AND state IN ('draft','hidden')""",
                                     (category,category)).fetchone())
            rows = list(db.execute("""SELECT id,category,version,data FROM current_draft
                WHERE (?='' OR category=?) AND state IN ('draft','hidden')
                ORDER BY id LIMIT 25 OFFSET ?""",(category,category,(page-1)*25)))
        glossary = self.glossary()["rows"]
        proposals = []
        for row in rows:
            data = json.loads(row["data"])
            if data["name_en"] or not data["name_es"]:
                continue
            matches = [entry for entry in glossary if folded(entry["spanish"])==folded(data["name_es"])
                       and entry["context"]==row["category"]]
            if len(matches)==1:
                match = matches[0]
                proposals.append({"id":row["id"],"version":row["version"],"name":data["name_es"],
                                  "target":match["english"],"glossary":match["id"],"glossary_version":match["version"]})
        return {"active":active,"workspace":counts,"page":page,"limit":25,"proposals":proposals}

    def translate_batch(self, payload):
        selected = payload.get("items")
        if not isinstance(selected,list) or not 1<=len(selected)<=25:
            raise Invalid("Selecciona al menos una propuesta de la página.")
        with self.workspace.connection(write=True) as db:
            glossary = {row["id"]:row for row in self.glossary()["rows"]}
            for proposal in selected:
                draft = self.workspace._draft(db,proposal.get("id"))
                data = copy.deepcopy(draft["data"])
                entry = glossary.get(proposal.get("glossary"))
                if (draft["version"]!=proposal.get("version") or data["name_en"] or not entry
                        or entry["version"]!=proposal.get("glossary_version") or entry["context"]!=draft["category"]
                        or folded(entry["spanish"])!=folded(data["name_es"])):
                    raise Conflict("Una ficha o un término ha cambiado. Previsualiza el lote de nuevo.")
                translations = data["fields"].setdefault("studio_profile",{}).setdefault("translations",{})
                if translations.get("en",{}).get("state") in ("reviewed","official"):
                    raise Conflict("La traducción ya está revisada. Revisa la ficha.")
                data["name_en"] = entry["english"]
                translations.setdefault("en",{}).update(state="pending",source="Glosario · "+entry["source"],
                                                        original_hash=translation_hash(data["name_es"]))
                self.workspace.change(draft["id"],{"version":draft["version"],"action":"edit","data":data,
                                                   "reason":"Propuesta del glosario local"},db)
        return {"applied":len(selected)}
