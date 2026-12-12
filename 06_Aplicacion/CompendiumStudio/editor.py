"""Composes documentary evidence, private revisions and editor transactions."""
import copy
import hashlib
import json
import re
import uuid

from .catalog import unpack
from .configurations import Configurations
from .editorial import Editorial
from . import effective, localization
from .inheritance import apply, diff, display_changes
from .model import REVISION, Conflict, Invalid, Missing, compact, folded, now, number, required
from .profiles import (ABILITIES, REQUIREMENT_TARGETS, VERIFIED_NAMES, VOCABULARY, ability_modifier,
                       approval_findings, from_document, validate)
from .reconciliation import Reconciliation, editor_data
from .reconcile_fields import name_key, project


GLOSSARY = (
    ("Strength", "Fuerza", "characteristic"), ("Dexterity", "Destreza", "characteristic"),
    ("Armor Class", "Clase de Armadura", "stat"), ("Hit Points", "Puntos de golpe", "stat"),
    ("Saving Throw", "Tirada de salvación", "rule"), ("Slashing", "Cortante", "damage_type"),
    ("Piercing", "Perforante", "damage_type"), ("Bludgeoning", "Contundente", "damage_type"),
    ("Spell Slot", "Espacio de conjuro", "magic"), ("Attunement", "Sintonización", "magic"),
    ("Finesse", "Sutil", "weapon_property"), ("Versatile", "Versátil", "weapon_property"),
    ("Reach", "Gran alcance", "weapon_property"),
    ("Constitution", "Constitución", "characteristic"), ("Intelligence", "Inteligencia", "characteristic"),
    ("Wisdom", "Sabiduría", "characteristic"), ("Charisma", "Carisma", "characteristic"),
    ("Rage", "Furia", "class_feature"), ("Unarmored Defense", "Defensa sin armadura", "class_feature"),
    ("Ability Score Improvement", "Mejora de característica", "class_feature"),
    ("Proficiency Bonus", "Bonificador de competencia", "stat"),
    ("Temporary Hit Points", "Puntos de golpe temporales", "stat"),
    ("Opportunity Attack", "Ataque de oportunidad", "action"), ("Concentration", "Concentración", "rule"),
    ("Ritual", "Ritual", "magic"), ("Loading", "Recarga", "weapon_property"),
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


def stamp_translations(data, prior):
    current = data["fields"].get("studio_profile",{}).get("translations",{})
    previous = prior["fields"].get("studio_profile",{}).get("translations",{})
    for language,source in (("en","es"),("es","en")):
        translation = current.get(language,{})
        before = previous.get(language,{})
        text = translation.get("description")
        original = current.get(source,{}).get("description")
        if text and isinstance(original,str) and translation.get("state") in ("reviewed","official"):
            if (text,translation.get("state"))!=(before.get("description"),before.get("state")):
                translation["description_original_hash"] = translation_hash(original)


class Editor:
    def __init__(self, workspace):
        self.workspace = workspace
        self.catalog = workspace.catalog
        self.reconciliation = Reconciliation(self.catalog)
        self.configurations = Configurations(self.catalog)
        self.editorial = Editorial(workspace)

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
        if area == "working":
            return self.working_catalogue(revision,query)
        if area not in ("canonical", "documentary"):
            raise Invalid("Selecciona una forma de consulta del catálogo.")
        q = filters.get("q","")
        requested_bonus = re.fullmatch(r"(.+?)\s*\+([1-3])",q.strip())
        if area=="canonical" and (requested_bonus or filters.get("variants") in ("only","both")):
            return self._variant_catalog(revision,query,requested_bonus)
        result = self.catalog.list(revision, query, area)
        unified = self.reconciliation.profiles(revision,result["rows"],with_relations=False) if area=="canonical" else {}
        for row in result["rows"]:
            raw = row.pop("editor_fields", None)
            if raw:
                row["profile"], row["normalizations"] = from_document({
                    **row, "revision_id": revision, "fields": json.loads(raw),
                })
                row["original_name"] = row["name"]
                row["name"] = next((p["proposal"] for p in row["normalizations"] if p["field"]=="name"),row["name"])
            elif profile := unified.get(row["id"]):
                self._list_profile(row,profile)
        return result

    def working_catalogue(self, revision, filters):
        bonus = re.fullmatch(r"(.+?)\s*\+([1-3])",(filters.get("q") or "").strip())
        if bonus or filters.get("status")=="variants":
            variants = self._variant_catalog(revision,dict(filters,variants="only"),bonus)
            for row in variants["rows"]:
                row["type"] = "configuration"
            if bonus:
                return variants
        result = self.editorial.listing(revision,filters)
        rows = [row for row in result["rows"] if row["type"]=="canonical"]
        candidates = [row for row in result["rows"] if row["type"]=="candidate"]
        if candidates:
            with self.catalog.connection() as db, self.workspace.connection() as work:
                for row in candidates:
                    document = self.catalog.candidate(db,revision,row["id"])
                    row["profile"] = project(row["category"],document["fields"],"document","es",row["kind"])
                    saved = effective.current(work,revision,f"candidate:{revision}/{row['id']}","document")
                    if saved and saved["data"]:
                        row["profile"].update(saved["data"]["fields"].get("studio_profile",{}))
                        row["level"] = saved["data"]["fields"].get("level")
        if rows:
            profiles = self.reconciliation.profiles(revision,rows,with_relations=False)
            with self.workspace.connection() as db:
                for row in rows:
                    profile = profiles[row["id"]]
                    work = effective.current(db,revision,"canonical:"+row["id"],profile["edition"] or "")
                    self._list_profile(row,profile,work["data"] if work and work["data"] else None)
        if filters.get("status")=="variants":
            result["configurations"] = variants
        return result

    @staticmethod
    def _list_profile(row,profile,data=None):
        data = data or editor_data(profile)
        fields = data["fields"]
        row["name"] = data["name_es"] or data["name_en"] or row["name"]
        row["name_es"] = data["name_es"] or None
        row["name_en"] = data["name_en"] or None
        if profile["fields"].get("name_es",{}).get("decision")=="corroborated_spacing":
            row["edition_hint"] = row["source_id"]
        row["profile"] = {key:value for key,value in fields["studio_profile"].items()
                          if key not in ("translations","progression","abilities")}
        row["level"] = fields.get("level")
        row["completion"] = profile["completion"]
        row["blocked"] = any(item["status"]=="blocked" for item in profile["fields"].values())
        if profile["category"]=="creature":
            row["profile"].update({key:item["value"] for key,item in profile["fields"].items()
                                   if key in ("size","creature_type") and key not in row["profile"]})
        row["source_count"] = len({entry["source_id"] for entry in profile["sources"] if entry.get("active",True)})
        return row

    def _variant_catalog(self, revision, query, requested_bonus):
        page = number(query.get("page",1),1,10000,"La página")
        limit = number(query.get("limit",25),1,100,"El tamaño de página")
        categories = (query["category"],) if query.get("category") else ("weapon","armor","shield")
        variants = []
        term = requested_bonus[1] if requested_bonus else query.get("q","")
        key = name_key(term)
        with self.workspace.connection() as db:
            local = effective.catalogue_names(db,revision)
        aliases = [identifier for identifier,names in local.items()
                   if key and any(key in name_key(name) for name in names)]
        for category in categories:
            if category not in ("weapon","armor","shield"):
                continue
            filters = dict(query,category=category,page=1,limit=100,q=term,studio="yes")
            while True:
                listing = self.catalog.list(revision,filters,"canonical",aliases)
                profiles = self.reconciliation.profiles(revision,listing["rows"],with_relations=False)
                for row in listing["rows"]:
                    profile = profiles[row["id"]]
                    data = editor_data(profile)
                    with self.workspace.connection() as db:
                        work = effective.current(db,revision,"canonical:"+row["id"],profile["edition"] or "")
                    if work and work["data"]:
                        data = work["data"]
                    if not requested_bonus and query.get("variants")=="both":
                        variants.append(self._list_profile(row,profile,data))
                    for option in self.configurations.options(revision,profile,data):
                        if requested_bonus and option["parameters"].get("bonus")!=int(requested_bonus[2]):
                            continue
                        results,_ = self.configurations.apply(data,option)
                        variants.append({**row,"id":option["id"],"name":option["name"],
                                         "name_es":results["name_es"],"name_en":results["name_en"],
                                         "profile":results["fields"]["studio_profile"],"configuration":True,
                                         "source_id":option["sources"][0]["source_id"],"level":None})
                if filters["page"]*filters["limit"]>=listing["total"]:
                    break
                filters["page"]+=1
        variants.sort(key=lambda row:(name_key(row["name"]),row["id"]),reverse=query.get("sort")=="name_desc")
        return {"rows":variants[(page-1)*limit:page*limit],"total":len(variants),"page":page,"limit":limit}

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

    def _published_data(self, revision, identifier, edition=None, include_spell_access=True):
        profile = self.reconciliation.sheet(revision,identifier,edition,include_spell_access)
        if profile["category"]=="subclass":
            parent = next((row for row in profile["relations"] if row["kind"]=="subclass"
                           and row["category"]=="class" and row["name"]),None)
            if parent:
                profile["parent_link"] = {"ref":"canonical:"+parent["other"],
                                          **{key:parent[key] for key in ("name","name_es","name_en")}}
        return profile,editor_data(profile)

    def _canonical_data(self, revision, identifier, edition=None, include_spell_access=True):
        profile,data = self._published_data(revision,identifier,edition,include_spell_access)
        with self.workspace.connection() as db:
            row = effective.current(db,revision,"canonical:"+identifier,profile["edition"])
        if row and row["data"]:
            return effective.overlay(profile,data,row["data"]),row["data"]
        return profile,data

    def _base(self, db, revision, reference, edition=None, seen=(), pinned=None):
        if reference in seen or len(seen)>=12:
            raise Invalid("La dependencia de variante contiene un ciclo o es demasiado profunda.")
        scope,_,identifier = reference.partition(":")
        if scope=="canonical":
            effective_row = None
            if pinned is None:
                effective_row = effective.current(db,revision,reference,edition)
            elif pinned.get("effective_version"):
                effective_row = effective.current(db,revision,reference,pinned["edition"],pinned["effective_version"])
            if effective_row and effective_row["data"]:
                category = self.workspace.ref(db,reference)["category"]
                return effective_row["data"]["fields"],category,{
                    "edition":effective_row["edition"],"effective_version":effective_row["version"],
                }
            if effective_row:
                profile,data = self._published_data(revision,identifier,effective_row["edition"] or None)
                return data["fields"],profile["category"],{
                    "edition":effective_row["edition"],"effective_version":effective_row["version"],
                }
            work = None
            if pinned and pinned.get("draft_id"):
                work = {"id":pinned["draft_id"],"version":pinned["draft_version"]}
            if work:
                fields,category,_ = self._base(db,revision,"draft:"+work["id"],edition,(*seen,reference),
                                               {"draft_version":work["version"]} if pinned else None)
                return fields,category,{"draft_id":work["id"],"draft_version":work["version"],"edition":edition}
            profile,data = self._published_data(revision,identifier,edition)
            return data["fields"],profile["category"],{"edition":profile["edition"]}
        if scope=="candidate":
            source_revision,_,candidate = identifier.partition("/")
            saved = (effective.current(db,revision,reference,"document",
                                       pinned["effective_version"] if pinned else None)
                     if not pinned or pinned.get("effective_version") else None)
            with self.catalog.connection() as original:
                document = self.catalog.candidate(original,source_revision,candidate)
            data,_ = self._document_data(document)
            if saved:
                return (saved["data"].get("fields",data["fields"]),document["category"],
                        {"edition":"document","effective_version":saved["version"]})
            return data["fields"],document["category"],{}
        if scope=="draft":
            draft = self.workspace._draft(db,identifier)
            version = pinned.get("draft_version") if pinned else draft["version"]
            if version!=draft["version"]:
                row = db.execute("SELECT data FROM draft_version WHERE draft_id=? AND version=?",(identifier,version)).fetchone()
                if row is None:
                    raise Missing("No existe la versión fijada de la ficha base.")
                fields = json.loads(row["data"])["fields"]
            else:
                fields = draft["data"]["fields"]
            if payload := fields.get("_inheritance"):
                fields,_,_ = self._variant_data(db,revision,draft["source_ref"],payload,(*seen,reference),bool(pinned))
            return fields,draft["category"],{"draft_id":identifier,"draft_version":version}
        raise Invalid("La ficha no admite herencia desde ese tipo de referencia.")

    def _variant_data(self, db, revision, source_ref, instruction, seen=(), historical=False):
        fixed_revision = instruction.get("revision") or revision
        base,category,_ = self._base(db,fixed_revision,source_ref,instruction.get("edition"),seen,
                                     instruction.get("pin") if historical else None)
        base = {key:value for key,value in base.items() if not key.startswith("_base_")}
        return apply(base,instruction.get("delta")),category,base

    def _drafts_for(self, db, reference):
        return [dict(row) for row in db.execute("""SELECT id,version,scope,state,
            coalesce(nullif(json_extract(data,'$.name_es'),''),json_extract(data,'$.name_en')) AS name,
            json_extract(data,'$.fields._base_edition') AS edition
            FROM current_draft WHERE source_ref=? AND state IN ('draft','hidden')
            ORDER BY updated DESC,id LIMIT 50""",(reference,))]

    def sheet(self, revision, reference, edition=None, version=None, compact_reading=False, work_version=None):
        revision = revision or REVISION
        if not isinstance(reference,str):
            raise Invalid("Selecciona la ficha que quieres consultar.")
        if reference.startswith("config:"):
            profile,data,option,changes = self.configurations.select(revision,reference,self._canonical_data)
            return {"category":profile["category"],"data":data,"configuration":option,
                    "base_ref":"canonical:"+profile["id"],"changes":changes,"documents":[]}
        if reference.startswith("canonical:"):
            canonical,data = self._published_data(revision,reference.partition(":")[2],edition,not compact_reading)
            with self.workspace.connection() as db:
                work,saved = effective.selection(db,revision,reference,canonical["edition"] or "",work_version)
                if saved:
                    canonical = effective.overlay(canonical,data,saved)
                    data = saved
                drafts = self._drafts_for(db,reference)
                documentary_drafts = [item for candidate in canonical["documents"]
                                      for item in self._drafts_for(db,f"candidate:{revision}/{candidate['id']}")]
            provenance = canonical["provenance"]
            if provenance:
                provenance = dict(provenance,id=provenance["candidate_id"],revision_id=revision,physical=provenance["page"])
            if compact_reading:
                canonical = {**canonical,"relations":[]}
            return {"category":canonical["category"],"data":data,"provenance":provenance,
                    "documents":canonical["documents"],"drafts":drafts,"findings":[],"unified":canonical,
                    "documentary_drafts":documentary_drafts,"work":work,
                    "configurations":self.configurations.options(revision,canonical,data)}
        with self.workspace.connection() as db:
            origin = self.workspace.ref(db, reference)
            drafts = self._drafts_for(db,reference)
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
        else:
            draft = self.workspace.draft(reference.partition(":")[2])
            history = None
            if version:
                version = number(version,1,draft["version"],"La versión")
                history = next(row for row in draft["history"] if row["version"]==version)
            data = copy.deepcopy(history["data"] if history else draft["data"])
            original = draft.get("source_ref") or ""
            changes = None
            if instruction := data["fields"].get("_inheritance"):
                decision = data["fields"].get("studio_profile",{}).get("editorial")
                with self.workspace.connection() as db:
                    inherited,_,base = self._variant_data(db,revision,original,instruction,(reference,),bool(history))
                data["fields"] = inherited
                if decision:
                    inherited.setdefault("studio_profile",{})["editorial"] = decision
                changes = display_changes(base,inherited)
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
            edit_ref = None
            if draft["scope"]=="proposal":
                edit_ref = self._editable_reference(revision,original)
            return {"category":category,"data":data,"draft":draft,"findings":validate(copy.deepcopy(data["fields"])),
                    "approval_findings":approval_findings(category,copy.deepcopy(data["fields"])),
                    "provenance":provenance,"documents":related,"stale_translations":stale,"changes":changes,
                    "base_ref":original or None,"drafts":drafts,"historical_version":version,"edit_ref":edit_ref}
        editorial = self.editorial.candidate(parsed_revision,candidate)
        edit_ref = self._editable_reference(revision,reference,editorial)
        work = None
        reading = project(category,document["fields"],"document","es",document["kind"])
        if edit_ref==reference:
            with self.workspace.connection() as db:
                work,saved = effective.selection(db,revision,reference,"document",work_version)
            if saved:
                data = saved
                reading = {**reading,**data["fields"].get("studio_profile",{})}
        return {"category":category,"data":data,"provenance":provenance,"documents":related,
                "drafts":drafts,"findings":validate(copy.deepcopy(data["fields"])),"normalizations":normalizations,
                "editorial":editorial,"reading":reading,"work":work,"edit_ref":edit_ref}

    def _editable_reference(self, revision, reference, editorial=None):
        if reference.startswith("canonical:"):
            return reference
        if reference.startswith("candidate:"):
            source_revision,_,identifier = reference.partition(":")[2].partition("/")
            if source_revision!=revision:
                return None
            row = editorial or self.editorial.candidate(revision,identifier)
            if row and row["state"]=="linked":
                return "canonical:"+row["canonical_id"]
            if row and row["state"]=="proposal":
                return reference
        return None

    def _edit_base(self, revision, reference, edition):
        if not isinstance(reference,str) or self._editable_reference(revision,reference)!=reference:
            raise Invalid("Abre la ficha reconocida para guardar los cambios.")
        if reference.startswith("canonical:"):
            profile,data = self._published_data(revision,reference.partition(":")[2],edition,False)
            return profile["category"],profile["edition"] or "",profile["edition"]==profile["preferred"],data
        document = self.catalog.candidate_details(revision,reference.partition("/")[2])
        data,_ = self._document_data(document)
        return document["category"],"document",True,data

    def sheet_links(self, revision, reference, edition, kinds):
        if not reference or not reference.startswith("canonical:"):
            raise Invalid("Selecciona una identidad del compendio.")
        allowed = set((kinds or "").split(","))
        profile = self.reconciliation.sheet(revision,reference.partition(":")[2],edition,"spell_access" in allowed)
        rows = [row for row in profile["relations"] if row["kind"] in allowed]
        with self.workspace.connection() as db:
            names = effective.catalogue_names(db,revision)
        for row in rows:
            if localized := names.get(row["other"]):
                row["name"] = localized[0] or localized[1] or row["name"]
                row["name_es"],row["name_en"] = localized
        spells = sorted({row["other"] for row in rows if row["other"].startswith("spell:")})
        if spells:
            marks = ",".join("?" for _ in spells)
            with self.catalog.connection() as db:
                levels = {row["canonical_id"]:row["level"] for row in db.execute(f"""
                    SELECT r.canonical_id,CASE WHEN min(s.level)=max(s.level) THEN min(s.level) END AS level
                      FROM canonical_record r JOIN spell s ON s.version_id=r.version_id
                      JOIN source o ON o.id=r.source_id AND o.edition='2014'
                     WHERE r.active AND r.canonical_id IN ({marks}) GROUP BY r.canonical_id""",spells)}
            rows = [{**row,"spell_level":levels.get(row["other"])} for row in rows]
        return {"rows":rows}

    def save_effective(self, payload):
        ref = payload.get("ref")
        revision = payload.get("revision") or REVISION
        edition = payload.get("edition")
        category,identity_edition,catalogue,original = self._edit_base(revision,ref,edition)
        restore = payload.get("restore")
        data = None
        if restore is not None:
            restore = number(restore,0,2**53-1,"La versión que quieres restaurar")
        else:
            data = self.workspace.content(copy.deepcopy(payload.get("data")),category,original["fields"])
            effective.validate_work(data,category)
        operations = payload.get("links",[])
        if not isinstance(operations,list) or len(operations)>50 or any(not isinstance(op,dict) for op in operations):
            raise Invalid("Revisa las relaciones pendientes de guardar.")
        with self.workspace.connection(write=True) as db:
            if data is not None:
                latest = effective.current(db,revision,ref,identity_edition)
                stamp_translations(data,(latest and latest["data"]) or original)
                if data==original:
                    data = {}
            effective.append(db,revision,ref,identity_edition,catalogue,
                             payload.get("version"),data,restore)
            if data:
                self._validate_requirements(db,data)
            for operation in operations:
                self._save_relation(db,ref,operation)
        return self.sheet(revision,ref,edition,compact_reading=True)

    def recover_effective(self, payload):
        revision = payload.get("revision") or REVISION
        reference = required(payload.get("ref"),"la ficha de destino",280)
        legacy_id = required(payload.get("id"),"la propuesta anterior",40)
        applying = payload.get("apply") is True
        category,edition,catalogue,original = self._edit_base(revision,reference,payload.get("edition"))
        with self.workspace.connection(write=applying) as db:
            legacy = self.workspace._draft(db,legacy_id)
            origin = legacy["source_ref"] or ""
            if (legacy["scope"]!="proposal" or legacy["state"] not in ("draft","hidden")
                    or self._editable_reference(revision,origin)!=reference):
                raise Invalid("Esta propuesta histórica no corresponde a la ficha.")
            version = number(payload.get("source_version"),1,legacy["version"],"La versión de la propuesta")
            row = db.execute("SELECT data FROM draft_version WHERE draft_id=? AND version=?",(legacy_id,version)).fetchone()
            proposal = json.loads(row["data"])
            source_edition = proposal["fields"].pop("_base_edition",None)
            proposal["fields"].get("studio_profile",{}).pop("editorial",None)
            baseline = original
            if origin.startswith("candidate:"):
                document = self.catalog.candidate_details(revision,origin.partition("/")[2])
                baseline,_ = self._document_data(document)
                if origin!=reference:
                    baseline["name_en"] = original["name_en"]
            elif source_edition and source_edition!=edition:
                raise Invalid("Abre la edición de la propuesta para recuperar sus cambios.")
            current = effective.current(db,revision,reference,edition)
            target_version = current["version"] if current else 0
            active = (current and current["data"]) or original
            selected = payload.get("paths")
            if selected is not None:
                if not isinstance(selected,list) or not 1<=len(selected)<=250 or any(
                        not isinstance(path,list) or not path or any(not isinstance(key,str) for key in path)
                        for path in selected):
                    raise Invalid("Selecciona los campos que quieres recuperar.")
                selected = {tuple(path) for path in selected}
            merged,changes,conflicts,details = effective.recover(baseline,proposal,active,selected)
            if applying:
                if payload.get("source_latest")!=legacy["version"] or payload.get("version")!=target_version:
                    raise Conflict("La ficha o la propuesta cambió. Vuelve a revisar la recuperación.")
                if not changes or (conflicts and selected is None) or (
                        selected is not None and not selected<={tuple(path) for path in changes}):
                    raise Conflict("La propuesta no se puede recuperar sin resolver las diferencias.")
                traces = merged["fields"].setdefault("_recovered_proposals",[])
                traces.append({"id":legacy_id,"version":version})
                merged = self.workspace.content(merged,category,original["fields"])
                effective.validate_work(merged,category)
                stamp_translations(merged,active)
                self._validate_requirements(db,merged)
                effective.append(db,revision,reference,edition,catalogue,target_version,merged)
        return {"changes":changes,"conflicts":conflicts,"details":details,"version":target_version,
                "source_version":version,"source_latest":legacy["version"],"applied":applying}

    def save(self, payload):
        reason = "Edición desde la ficha"
        operations = payload.get("links",[])
        if not isinstance(operations,list) or len(operations)>50 or any(not isinstance(op,dict) for op in operations):
            raise Invalid("Revisa las relaciones pendientes de guardar.")
        with self.workspace.connection(write=True) as db:
            identifier = payload.get("id")
            body = copy.deepcopy(payload.get("data"))
            payload = dict(payload,data=body)
            effective = body
            draft = self.workspace._draft(db,identifier) if identifier else None
            kind = draft["scope"] if draft else payload.get("scope")
            source_ref = draft["source_ref"] if draft else payload.get("source_ref")
            revision = payload.get("revision") or REVISION
            if isinstance(body,dict) and isinstance(body.get("fields"),dict):
                profile = body["fields"].get("studio_profile",{})
                if not isinstance(profile,dict):
                    raise Invalid("Revisa los campos del formulario.")
                profile.pop("editorial",None)
                translations = profile.get("translations",{})
                if isinstance(translations,dict) and all(isinstance(t,dict) for t in translations.values()):
                    prior = draft["data"]["fields"].get("studio_profile",{}).get("translations",{}) if draft else {}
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
                body["fields"].pop("_inheritance",None)
                body["fields"].pop("_base_edition",None)
                if kind=="variant":
                    prior = draft["data"]["fields"].get("_inheritance",{}) if draft else {}
                    edition = prior.get("edition") or payload.get("edition")
                    fixed = prior.get("revision") or revision
                    base,category,pin = self._base(db,fixed,source_ref or "",edition,("draft:"+identifier,) if identifier else ())
                    base = {key:value for key,value in base.items() if not key.startswith("_base_")}
                    if payload.get("restore_inheritance") is True:
                        body["fields"] = copy.deepcopy(base)
                    if field := payload.get("inherit_field"):
                        original = base.get("studio_profile",{})
                        edited = body["fields"].setdefault("studio_profile",{})
                        if field in original:
                            edited[field] = copy.deepcopy(original[field])
                        else:
                            edited.pop(field,None)
                    effective = self.workspace.content(body,category,base)
                    instructions = {"revision":fixed,"edition":edition,"pin":pin,
                                    "delta":diff(base,effective["fields"])}
                    payload = dict(payload,data=dict(body,fields={"_inheritance":instructions}))
                elif kind=="proposal":
                    edition = payload.get("edition") or (draft["data"]["fields"].get("_base_edition") if draft else None)
                    if edition:
                        body["fields"]["_base_edition"] = edition
            if identifier:
                saved = self.workspace.change(identifier,dict(payload,action="edit",reason=reason),db)
            else:
                if payload.get("scope")=="proposal" and payload.get("source_ref") and db.execute("""
                    SELECT 1 FROM current_draft WHERE source_ref=? AND scope='proposal' AND state IN ('draft','hidden')
                """,(payload["source_ref"],)).fetchone():
                    raise Conflict("Ya existe una propuesta abierta. Abre esa versión de trabajo.")
                saved = self.workspace.create(dict(payload,reason=reason),db)
            if effective:
                self._validate_requirements(db,effective)
            for operation in operations:
                self._save_relation(db, "draft:"+saved["id"], operation)
        return self.sheet(revision,"draft:"+saved["id"])

    def _validate_requirements(self, db, data):
        for requirement in data.get("fields",{}).get("studio_profile",{}).get("requirements",[]):
            if target := requirement.get("ref"):
                if not str(target).startswith(("canonical:","draft:","candidate:")):
                    target = "canonical:"+str(target)
                related = self.workspace.ref(db,target)
                if related["category"] not in REQUIREMENT_TARGETS.get(requirement["kind"],()):
                    raise Invalid("La ficha seleccionada no coincide con el tipo de requisito.")
                if related.get("state") in ("archived","inactive","discarded"):
                    raise Conflict("Restaura la ficha relacionada antes de usarla como requisito.")

    def impact(self, payload):
        reference = required(payload.get("ref"),"la ficha base",280)
        revision = payload.get("revision") or REVISION
        edition = payload.get("edition")
        with self.workspace.connection() as db:
            baseline,category,_ = self._base(db,revision,reference,edition)
            revised = self.workspace.content(copy.deepcopy(payload.get("data")),category,baseline)["fields"]
            options = [reference]
            if reference.startswith("draft:"):
                base = self.workspace._draft(db,reference.partition(":")[2])
                if base["scope"]=="proposal" and base["source_ref"]:
                    options.append(base["source_ref"])
            result = []
            for parent in options:
                for entry in self._drafts_for(db,parent):
                    if entry["scope"]!="variant":
                        continue
                    fields = self.workspace._draft(db,entry["id"])["data"]["fields"]
                    instruction = fields.get("_inheritance")
                    if not instruction or instruction.get("edition")!=edition:
                        continue
                    previous = apply(baseline,instruction["delta"])
                    proposed = apply(revised,instruction["delta"])
                    changes = [row for row in display_changes(previous,proposed) if row["kind"]!="inherited"]
                    if changes:
                        result.append({"id":entry["id"],"name":entry["name"],"changes":changes})
        return {"variants":result}

    def change_draft(self,payload):
        identifier = payload.get("id")
        if payload.get("action")!="approve":
            return self.workspace.change(identifier,payload)
        with self.workspace.connection(write=True) as db:
            draft = self.workspace._draft(db,identifier)
            instruction = draft["data"]["fields"].get("_inheritance")
            fields = None
            if instruction:
                fields,_,_ = self._variant_data(db,REVISION,draft["source_ref"],instruction,("draft:"+identifier,))
            result = self.workspace.change(identifier,payload,db,resolved_fields=fields)
        return self.workspace.draft(result["id"])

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
        rows = sorted(({r["id"]:r for r in builtins} | saved).values(),key=lambda row:folded(row["english"]))
        return {"rows":rows}

    def glossary_impact(self, payload):
        context = required(payload.get("context"),"el contexto",80)
        en = folded(required(payload.get("english"),"el término en inglés",250))
        es = folded(required(payload.get("spanish"),"el término en español",250))
        rows = self.workspace.drafts({"scope":"homebrew","category":context,"q":payload["spanish"],"limit":100})
        matches = [row for row in rows["rows"] if folded(row["name"])==es and not row["name_en"]]
        with self.catalog.connection() as db:
            documented = db.execute("""SELECT count(*) FROM canonical_entity WHERE category=?
                AND (fold(name_es)=? OR fold(name_en)=?)""",(context,es,en)).fetchone()[0]
        competing = [row["english"] for row in self.glossary()["rows"] if row["context"]==context
                     and row["id"]!=payload.get("id") and (folded(row["english"])==en or folded(row["spanish"])==es)]
        return {"documented_matches":documented,"homebrew_matches_on_page":len(matches),
                "page_limit":100,"competing":competing}

    def translation_catalogue(self, filters):
        revision = filters.get("revision") or REVISION
        return localization.listing(self.workspace,revision,filters,self.editorial.index(revision)["candidates"])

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
