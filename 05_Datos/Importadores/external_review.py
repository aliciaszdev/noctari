"""Reconcile immutable 2014 snapshots using source IDs, not fuzzy names."""
import json
from collections import defaultdict
from dataclasses import dataclass, field

from common import ORIGINALS, decode, digest, normalized, slug
from normalize import Record, refs, snapshots, clean_url


@dataclass(slots=True)
class Evidence:
    file: str
    key: str
    model: str
    disposition: str
    rationale: str
    checksum: str
    entity: str | None = None
    parent: str | None = None
    detail: dict | None = None


@dataclass(slots=True)
class Batch:
    source: str
    evidence: list[Evidence] = field(default_factory=list)
    records: list[Record] = field(default_factory=list)

    def note(self, file, key, model, original, disposition, rationale,
             *, entity=None, parent=None, detail=None):
        self.evidence.append(Evidence(file,str(key),model,disposition,rationale,digest(original),
                                      entity,parent,detail))

    def add(self, entity, key, file, payload, name=None, *, lang="en", links=(),
            aliases=(), page=None, printed=None, method="snapshot-extra"):
        self.records.append(Record(entity,entity.split(":",1)[0],f"01b:{key}",file,lang,
                                   payload,name,page,printed,"pending",list(links),list(aliases),method))


def canonical(value):
    """Keep content and identifiers apart from delivery-specific URL changes."""
    if isinstance(value,dict):
        return {key:canonical(item) for key,item in value.items() if key not in {"url","image","illustration"}}
    if isinstance(value,list):
        return [canonical(item) for item in value]
    return value.replace("\r\n","\n").strip() if isinstance(value,str) else value


def linked(field,target):
    return field,"entity:"+target


def archive(index):
    batch = Batch("bits-archive")
    current = {row.external_id:row for row in index.records}
    for model,key,file,original in snapshots(batch.source):
        source_id = f"{model}:{key}"
        baseline = current.get(source_id)
        if not baseline:
            batch.note(file,source_id,model,original,"unresolved","ID fuera de la instantánea vigente",
                       detail={"snapshot_fields":sorted(original)})
            continue
        existing, old = canonical(baseline.payload),canonical(original)
        changed = {k:v for k,v in old.items() if v != existing.get(k) and v not in (None,"",[],{})}
        if not changed:
            batch.note(file,source_id,model,original,"duplicate","Campos del archivo ya cubiertos",
                       entity=baseline.id)
            continue
        missing = {k:v for k,v in changed.items() if existing.get(k) in (None,"",[],{})}
        note = {"previous_values":changed,"fields_added_to_evidence":sorted(missing)}
        batch.note(file,source_id,model,original,"historical",
                   "Diferencia entre instantáneas conservada con origen histórico",
                   entity=baseline.id,detail=note)
        if missing:
            links = [(path,target) for path,target in refs(missing) if clean_url(target) in index.by_url]
            batch.add(baseline.id,source_id,file,missing,links=links,method="historical-field")
    return batch


ES_WORDS = set("al aquello cada como con cuando criatura criaturas daño de del durante el efectos en escudo esta este "
               "habilidad hasta la las lanzar lanzas lo los más mientras nivel para por puede puedes que salvacion "
               "ser si sin sobre su sus tienes tirada todas turno un una vez".split())
EN_WORDS = set("a an and any are as at can creature damage for from has have if in is it its level must of on "
               "or saving that the their this to turn was when which with you your".split())
SPANISH_SPELL_IDS = {
    "prestidigitación":"prestidigitation","detectar-el-bien-y-el-mal":"detect-evil-and-good",
    "detectar-trampas":"find-traps","explosion-solar":"sunburst","hablar-con-los-animales":"speak-with-animals",
    "levanta-maldicion":"remove-curse","mente-en-blanco":"mind-blank","portal":"gate",
    "sanctum-privado":"private-sanctum","silencio":"silence","simulacro":"simulacrum","taumaturgia":"thaumaturgy"
}


def spanish_text(value):
    if isinstance(value,str):
        words = normalized(value).split()
        spanish = len(set(words)&ES_WORDS)
        english = len(set(words)&EN_WORDS)
        return spanish >= 2 and spanish >= english + 2
    if isinstance(value,list):
        return any(spanish_text(item) for item in value)
    if isinstance(value,dict):
        return any(spanish_text(item) for item in value.values())
    return False


def magical(db,index):
    batch = Batch("magical20")
    current = {row.external_id:row for row in index.records}
    old = {(group,key):data for group,key,_,data in snapshots("bits-archive")}
    previous = {row[0] for row in db.execute("""SELECT external_id FROM entity_version
        WHERE source_id='magical20' AND active AND external_id NOT LIKE '01b:%'""")}
    for model,key,file,original in snapshots(batch.source):
        source_id = f"{model}:{key}"
        common_key = SPANISH_SPELL_IDS.get(key,key) if model=="spell" else key
        baseline = current.get(f"{model}:{common_key}")
        verified_id = model=="spell" and key in SPANISH_SPELL_IDS and baseline and (
            str(original.get("level"))==str(baseline.payload.get("level")))
        if not baseline or (model=="spell" and key in SPANISH_SPELL_IDS and not verified_id and source_id not in previous):
            batch.note(file,source_id,model,original,"unresolved","Identificador sin correspondencia inequívoca")
            continue
        inherited = canonical(old.get((model,common_key),baseline.payload))
        translated = {k:v for k,v in canonical(original).items()
                      if k!="name" and v != inherited.get(k) and spanish_text(v)}
        name = original.get("name")
        known_label = bool(name and name != inherited.get("name") and
                           (verified_id or spanish_text(name) or index.lookup("es",baseline.category,name)==baseline.id))
        if source_id in previous or translated or known_label:
            disposition = "translation"
            rationale = "Versión comunitaria disponible" if source_id in previous else "Traducción parcial recuperada"
        else:
            disposition,rationale = "untranslated","Sin campos traducidos identificados con suficiente evidencia"
        batch.note(file,source_id,model,original,disposition,rationale,entity=baseline.id,
                   detail={"translated_fields":sorted(translated),"confirmed_label":known_label,
                           "already_imported":source_id in previous,"canonical_source_id":baseline.external_id})
        if disposition=="translation" and source_id not in previous:
            if known_label:
                translated["name"] = name
            batch.add(baseline.id,source_id,file,translated,name if known_label else None,
                      lang="es",method="community-translation")
    return batch


PRIMARY = {
    "Armor":("armor","armor"),"Background":("background","backgrounds"),
    "CharacterClass":("class","classes"),"Creature":("creature","creatures"),
    "CreatureSet":("equipment_category",""),"Environment":("hazard","environments"),
    "Feat":("feat","feats"),"Item":("equipment","items"),"ItemSet":("equipment_category",""),
    "MagicItem":("magic_item","magicitems"),"Rule":("rule_section","rules"),
    "RuleSet":("rule","rules"),"Species":("race","species"),
    "Spell":("spell","spells"),"Weapon":("weapon","weapons"),
    "WeaponProperty":("weapon_property","weaponproperties"),
}
DESCRIPTIONS = {"AbilityDescription","AlignmentDescription","ConditionDescription","CreatureTypeDescription",
                "DamageTypeDescription","SkillDescription"}
OWNERS = {
    "BackgroundBenefit":"Background","ClassFeature":"CharacterClass","ClassFeatureItem":"ClassFeature",
    "CreatureAction":"Creature","CreatureActionAttack":"CreatureAction","CreatureTrait":"Creature",
    "FeatBenefit":"Feat","SpeciesTrait":"Species","SpellCastingOption":"Spell",
}


def matching_feature(db):
    result = defaultdict(set)
    for entity, payload in db.execute("""SELECT entity_id,payload FROM entity_version
        WHERE source_id='bits' AND active AND (entity_id LIKE 'class_feature:%' OR entity_id LIKE 'racial_trait:%')"""):
        data = json.loads(payload)
        parent = data.get("subclass") or data.get("class")
        if isinstance(parent,dict) and parent.get("index") and data.get("name"):
            result["class_feature",parent["index"],normalized(data["name"])].add(entity)
        for race in data.get("races",[])+data.get("subraces",[]):
            if data.get("name") and race.get("index"):
                result["racial_trait",race["index"],normalized(data["name"])].add(entity)
    return result


def open5e_review(db,index):
    batch = Batch("open5e-data")
    tables = {file.stem:decode(file) for file in sorted((ORIGINALS / batch.source).glob("*.json"))
              if file.name!="acquisition.json"}
    active = {(row[0],row[1]):(row[2],json.loads(row[3])) for row in db.execute("""
        SELECT source_id,external_id,entity_id,payload FROM entity_version
        WHERE active AND source_id IN ('open5e','open5e-data') AND external_id NOT LIKE '01b:%'""")}
    mapped = {}
    features = matching_feature(db)
    for model,(category,endpoint) in PRIMARY.items():
        for row in tables[model]:
            key, data = str(row["pk"]),row["fields"]
            if data.get("document")!="srd-2014":
                raise ValueError(f"{model}:{key} no pertenece al SRD de 2014")
            existing = active.get(("open5e-data",f"{model}:{key}")) or active.get(("open5e",f"{endpoint}:{key}"))
            if existing:
                mapped[model,key] = existing
                continue
            actual = ("subclass" if data.get("subclass_of") else "subrace" if data.get("subspecies_of")
                      else category)
            name = data["name"]
            identity = index.lookup("en",actual,name)
            if not identity and model not in {"CreatureSet","ItemSet","Environment"}:
                identity = index.by_external.get((actual,key.removeprefix("srd_")))
            mapped[model,key] = (identity or f"{actual}:open-srd-{slug(key)}",None)

    for model in OWNERS:
        for row in tables[model]:
            key, data = str(row["pk"]),row["fields"]
            parent_key = data["parent"]
            parent = mapped.get((OWNERS[model],parent_key))
            if parent and model in {"ClassFeature","SpeciesTrait"}:
                category = "class_feature" if model=="ClassFeature" else "racial_trait"
                match = features[category,parent_key.removeprefix("srd_"),normalized(data["name"])]
                eid = next(iter(match)) if len(match)==1 else f"{category}:open-srd-{slug(key)}"
                mapped[model,key] = (eid,None)
            elif parent:
                mapped[model,key] = parent

    for model,entries in tables.items():
        for row in entries:
            _review_open_row(batch,model,row,mapped,active)
    return batch


def _review_open_row(batch,model,row,mapped,active):
    key,data = str(row["pk"]),row["fields"]
    file = model+".json"
    if "document" in data and data["document"]!="srd-2014":
        raise ValueError(f"{file}:{key} no pertenece al SRD de 2014")
    rels = []
    if model=="Document":
        if key!="srd-2014":
            raise ValueError(f"Documento Open5e inesperado: {key}")
        batch.note(file,key,model,row,"metadata","Ficha del documento y licencias",detail=canonical(data))
        return
    if model in DESCRIPTIONS:
        stored = active.get(("open5e-data",f"{model}:{key}"))
        batch.note(file,key,model,row,"duplicate" if stored else "unresolved",
                   "Descripción ya incorporada" if stored else "Descripción sin identidad de destino",
                   entity=stored[0] if stored else None)
        return
    if model in {"CrossReference","WeaponPropertyAssignment"}:
        if model=="CrossReference":
            types = {x.lower():x for x in (*PRIMARY,*OWNERS)}
            a = (types.get(data["source_content_type"][-1]),data["source_object_key"])
            b = (types.get(data["reference_content_type"][-1]),data["reference_object_key"])
        else:
            a,b = ("Weapon",data["weapon"]),("WeaponProperty",data["property"])
        left,right = mapped.get(a),mapped.get(b)
        if a[0]=="Item" and not left:
            left = mapped.get(("MagicItem",a[1]))
        if b[0]=="Item" and not right:
            right = mapped.get(("MagicItem",b[1]))
        if left and right:
            batch.add(left[0],f"{model}:{key}",file,{"reference":canonical(data)},
                      links=[linked("$.cross_reference" if model=="CrossReference" else "$.weapon_property",right[0])])
        batch.note(file,key,model,row,"reference" if left and right else "unresolved",
                   "Relación entre claves SRD" if left and right else "Extremo de referencia sin resolver",
                   entity=left[0] if left else None,parent=str(a[1]),detail=canonical(data))
        return
    hit = mapped.get((model,key))
    if not hit:
        batch.note(file,key,model,row,"unresolved","Componente sin padre SRD registrado",parent=data.get("parent"))
        return
    eid,existing = hit
    if model in OWNERS:
        parent = mapped[OWNERS[model],data["parent"]]
        if model=="SpellCastingOption" and data.get("type")=="default" and all(
                v is None for k,v in data.items() if k not in {"parent","type"}):
            batch.note(file,key,model,row,"empty","Opción sin valores, heredada del conjuro",
                       entity=eid,parent=data["parent"])
            return
        if model in {"ClassFeature","SpeciesTrait"}:
            batch.add(eid,f"{model}:{key}",file,canonical(data),data["name"],
                      links=[linked("$.parent",parent[0])])
        batch.note(file,key,model,row,"component","Componente enlazado, con clave estable y campos de origen",
                   entity=eid,parent=data["parent"],detail=canonical(data))
        return
    for field,wanted in {"subclass_of":"CharacterClass","subspecies_of":"Species","creatures":"Creature",
                         "items":"Item","environments":"Environment"}.items():
        values = data.get(field) or []
        for i,value in enumerate(values if isinstance(values,list) else [values]):
            if target:=mapped.get((wanted,value)):
                rels.append(linked(f"$.{field}[{i}]",target[0]))
    stored = canonical(existing or {})
    delta = {k:v for k,v in canonical(data).items()
             if v not in (None,"",[],{}) and k not in {"name","document"} and v!=stored.get(k)}
    if existing is None:
        batch.add(eid,f"{model}:{key}",file,canonical(data),data.get("name"),links=rels)
        disposition,rationale = "entity","Ficha incorporada o enlazada por clave SRD"
    elif delta or rels:
        batch.add(eid,f"{model}:{key}",file,{"snapshot_fields":delta},links=rels)
        disposition,rationale = "component","Campos y referencias de la forma relacional del archivo"
    else:
        disposition,rationale = "duplicate","Campos cubiertos por una ficha ya activa"
    batch.note(file,key,model,row,disposition,rationale,entity=eid,
               detail={"projected_fields":sorted(delta)} if delta else None)
