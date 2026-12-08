import re
from collections import defaultdict
from dataclasses import dataclass, field

from common import DATA, NORMALIZED, ORIGINALS, decode, normalized, slug
from acquire import document_key

CATEGORIES = decode(DATA / "Esquemas/bits_categories.json")
EXTERNAL = {"ability-scores":"ability","alignments":"alignment","backgrounds":"background","classes":"class",
            "conditions":"condition","damage-types":"damage_type","equipment-categories":"equipment_category",
            "equipment":"equipment","feats":"feat","features":"class_feature","languages":"language",
            "magic-items":"magic_item","magic-schools":"magic_school","monsters":"creature",
            "proficiencies":"proficiency","races":"race","rule-sections":"rule_section","rules":"rule",
            "skills":"skill","spells":"spell","subclasses":"subclass","subraces":"subrace","traits":"racial_trait",
            "weapon-properties":"weapon_property","levels":"progression"}
OPEN5E = {"spells":"spell","creatures":"creature","magicitems":"magic_item","weapons":"weapon",
           "armor":"armor","items":"equipment","backgrounds":"background","feats":"feat","classes":"class",
           "species":"race","races":"race","conditions":"condition","damagetypes":"damage_type",
           "spellschools":"magic_school","languages":"language","skills":"skill","weaponproperties":"weapon_property",
           "environments":"hazard","sizes":"size","creaturetypes":"creature_type","itemsets":"magic_item",
           "rules":"rule","services":"equipment"}


@dataclass(slots=True)
class Record:
    id: str
    category: str
    external_id: str
    file: str
    lang: str
    payload: dict
    name: str | None
    page: int | None = None
    printed: str | None = None
    review: str = "normalized"
    links: list = field(default_factory=list)
    aliases: list = field(default_factory=list)
    evidence: str = "dataset"


def equipment_category(record):
    armor = record.get("armor_category","").lower()
    if "shield" in armor:
        return "shield"
    if armor:
        return "armor"
    if record.get("weapon_category"):
        return "weapon"
    return "equipment"


def snapshots(source):
    directory = ORIGINALS / source
    for shared_name, kind in CATEGORIES.items():
        file = directory / f"5e-SRD-{shared_name}.json"
        if source == "bits" and shared_name == "Rule-Sections":
            # The live monorepo publishes parent and child rules in the same file.
            continue
        if not file.exists():
            raise FileNotFoundError(file)
        for data in decode(file):
            external = data["index"]
            if not isinstance(external, str) or not re.fullmatch(r"[a-z0-9][a-z0-9áéíóúñ-]*", external):
                raise ValueError(f"{file.name}: identificador inválido {external!r}")
            yield "rule_section" if source == "bits" and kind == "rule" and data.get("parent") else kind, external, file.name, data


def refs(value, path=""):
    if isinstance(value, dict):
        if isinstance(value.get("index"), str) and isinstance(value.get("url"), str) and path:
            yield path, value["url"]
        for key, child in value.items():
            yield from refs(child, f"{path}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from refs(child, f"{path}[{i}]")


def clean_url(value):
    return re.sub(r"^/api/(?:2014/)?", "/", value).rstrip("/")


class Index:
    def __init__(self):
        self.by_external = {}
        self.by_name = defaultdict(set)
        self.by_url = {}
        self.records = []
        for kind, external, file, data in snapshots("bits"):
            category = equipment_category(data) if kind == "equipment" else kind
            eid = f"{category}:{external}"
            if (kind,external) in self.by_external:
                raise ValueError(f"Duplicado de origen: {kind}:{external}")
            self.by_external[kind,external] = eid
            if data.get("url"):
                self.by_url[clean_url(data["url"])] = eid
            name = data.get("name")
            if name:
                self.by_name["en",category,normalized(name)].add(eid)
            self.records.append(Record(eid,category,f"{kind}:{external}",file,"en",data,name))
        self.english = {record.id:record.name for record in self.records if record.name}
        self.entity_ids = {record.id for record in self.records}
        for record in self.records:
            record.links = list(refs(record.payload))
        # Source-independent explicit crosswalks, with evidence in the checked-in mapping.
        for eid, value in decode(DATA / "Esquemas/spanish_crosswalk.json").items():
            for name in value["names"]:
                self.by_name["es",eid.split(":")[0],normalized(name)].add(eid)

    def lookup(self, lang, category, name):
        matches = self.by_name.get((lang,category,normalized(name)),set())
        return next(iter(matches)) if len(matches)==1 else None


def structure(payload):
    """Keep translated prose and field changes separate when comparing a fork snapshot."""
    ignored = {"name","desc","higher_level","material","url","image","full_name"}
    return {k:v for k,v in payload.items() if k not in ignored}


def spanish(index):
    english = {r.external_id: r for r in index.records}
    records, issues, total = [], [], 0
    for group, ext, file, payload in snapshots("magical20"):
        total += 1
        external_id = f"{group}:{ext}"
        canonical = {"spell:prestidigitación":"spell:prestidigitation"}.get(external_id,external_id)
        baseline = english.get(canonical)
        if not baseline:
            issues.append(("missing_match",external_id,"El ID de la traducción no existe en la instantánea canónica"))
            continue
        name, desc = payload.get("name"), description(payload)
        changed_name = bool(name and name != baseline.name)
        changed_description = bool(desc and desc != description(baseline.payload))
        if baseline.category == "spell":
            localized = changed_name or (changed_description and bool(re.search(r"\b(el|la|una|de|que|conjuro)\b",desc,re.I)))
        else:
            localized = changed_name and bool(re.search("[áéíóúñü¿¡ ]",name,re.I)) or (
                changed_description and bool(re.search(r"\b(una|del|para|puedes|criatura|debe)\b",desc,re.I)))
        if not localized:
            issues.append(("untranslated",external_id,"Sin traducción española inequívoca en los campos analizados"))
        else:
            record = Record(baseline.id, baseline.category, external_id,file,"es",payload,
                            name if changed_name else None,review="pending" if not changed_name else "normalized")
            records.append(record)
            if not changed_name or not changed_description:
                issues.append(("partial_translation",external_id,"Falta una traducción inequívoca del nombre o la descripción"))
            if changed_name:
                index.by_name["es",record.category,normalized(name)].add(record.id)
        if baseline.category == "spell":
            for field in ("level","ritual","concentration"):
                if payload.get(field)!=baseline.payload.get(field):
                    issues.append(("discrepancy",external_id + "." + field,
                                   f"5e Bits {baseline.payload.get(field)!r} / Magical20 {payload.get(field)!r}"))
    return records, issues, total


def description(payload):
    text = payload.get("desc", payload.get("description"))
    if isinstance(text, list):
        return "\n\n".join(entry for entry in text if isinstance(entry,str))
    return text if isinstance(text,str) else None


def match_srd_creatures(document,index):
    sizes = {"diminuto":"tiny","diminuta":"tiny","pequeno":"small","pequena":"small",
             "mediano":"medium","mediana":"medium","grande":"large","enorme":"huge",
             "gargantuesco":"gargantuan","gargantuesca":"gargantuan"}
    types = {"aberracion":"aberration","bestia":"beast","celestial":"celestial","autómata":"construct",
             "constructo":"construct","dragon":"dragon","elemental":"elemental","feerico":"fey",
             "infernal":"fiend","gigante":"giant","humanoide":"humanoid","monstruosidad":"monstrosity",
             "cieno":"ooze","planta":"plant","muerto viviente":"undead"}
    profiles = defaultdict(set)
    for r in index.records:
        if r.category != "creature":
            continue
        data = r.payload
        ac = data.get("armor_class") or []
        if len(ac)==1:
            sig = (ac[0]["value"],data["hit_points"],normalized(data.get("hit_points_roll",data["hit_dice"])),
                   data["challenge_rating"],data["size"].lower(),data["type"])
            profiles[sig].add(r.id)
    matches = defaultdict(set)
    for c in document["candidates"]:
        if c["category"]!="creature" or c["challenge_rating"] is None or not c["hit_dice"]:
            continue
        creature_type = normalized(c["type"].split("(")[0])
        target_type = next((value for word,value in types.items() if creature_type.startswith(word+" ")),None)
        size = sizes.get(normalized(c["size"]))
        sig = (c["armor_class"],c["hit_points"],normalized(c["hit_dice"]),c["challenge_rating"],size,target_type)
        ids = profiles.get(sig,set())
        if len(ids)==1:
            matches[next(iter(ids))].add(normalized(c["name"]))
    reverse = defaultdict(set)
    for eid,names in matches.items():
        if len(names)==1:
            reverse[next(iter(names))].add(eid)
    for name,ids in reverse.items():
        if len(ids)==1:
            index.by_name["es","creature",name].update(ids)


def open5e_records(index):
    records, issues, total = [], [], 0
    folder = ORIGINALS / "open5e"
    for manifest in sorted(folder.glob("*.complete.json")):
        endpoint = manifest.name.split(".",1)[0]
        category = OPEN5E.get(endpoint)
        if not category:
            continue
        expected = decode(manifest)
        count = 0
        for number in range(1,expected["pages"]+1):
            file = folder / f"{endpoint}.{number:03}.json"
            for payload in decode(file)["results"]:
                count += 1
                if document_key(payload) != "srd-2014":
                    raise ValueError(f"{file.name}: documento distinto de SRD 2014")
                key, name = payload["key"],payload["name"]
                actual_category = "shield" if category == "armor" and "shield" in normalized(name).split() else category
                if endpoint=="items":
                    actual_category = "weapon" if payload.get("weapon") else (
                        "shield" if payload.get("armor") and "shield" in normalized(name).split()
                        else "armor" if payload.get("armor") else "equipment")
                if category == "class" and payload.get("subclass_of"):
                    actual_category = "subclass"
                if category == "race" and payload.get("is_subspecies"):
                    actual_category = "subrace"
                eid = index.lookup("en",actual_category,name)
                links = []
                if not eid and key.startswith("srd_"):
                    bits_name = key.removeprefix("srd_")
                    possible = f"{actual_category}:{bits_name}"
                    if possible in index.entity_ids:
                        issues.append(("pending_match",key,"Coincide el identificador de referencia, difiere el nombre"))
                        eid = possible
                if not eid and category=="magic_item" and (payload.get("weapon") or payload.get("armor")):
                    base_name = re.sub(r"\s*\([^()]+\)\s*$","",name)
                    eid = index.lookup("en",category,base_name)
                    if eid:
                        links.append(("$.variant_of","entity:"+eid))
                if category=="spell":
                    for i, cls in enumerate(payload.get("classes",[])):
                        class_name = cls["name"]
                        if target:=index.lookup("en","class",class_name):
                            links.append((f"$.classes[{i}]","entity:"+target))
                if not eid:
                    issues.append(("pending_match",key,"Sin correspondencia inequívoca con 5e Bits"))
                    eid = f"{actual_category}:open-srd-{slug(key)}"
                records.append(Record(eid,actual_category,f"{endpoint}:{key}",file.name,"en",payload,name,review="pending",links=links))
        if count != expected["records"]:
            raise ValueError(f"{endpoint}: recuento Open5e inconsistente")
        total += count
    return records,issues,total


def open5e_snapshot(index):
    folder = ORIGINALS / "open5e-data"
    stored = {"AbilityDescription":"ability","AlignmentDescription":"alignment","ConditionDescription":"condition",
              "CreatureTypeDescription":"creature_type","DamageTypeDescription":"damage_type",
              "SkillDescription":"skill","Rule":"rule_section","RuleSet":"rule","ItemSet":"equipment_category"}
    records,issues,total = [],[],0
    for path in sorted(folder.glob("*.json")):
        if path.name=="acquisition.json":
            continue
        data = decode(path)
        total += len(data)
        category = stored.get(path.stem)
        if not category:
            continue
        for item in data:
            payload = item["fields"]
            if payload["document"]!="srd-2014":
                raise ValueError(f"{path.name}: edición distinta de 2014")
            key = payload.get("describes",item["pk"].removeprefix("srd_"))
            eid = index.by_external.get((category,key))
            label = payload.get("name")
            if not eid and label:
                eid = index.lookup("en",category,label)
            if not eid and category in {"ability","alignment","condition","damage_type","skill"}:
                label = label or key.replace("-"," ").title()
                eid = index.lookup("en",category,label)
                if not eid:
                    issues.append(("pending_match",item["pk"],"Descripción sin ID basal inequívoco"))
                    continue
            if not eid:
                eid = f"{category}:srd-{slug(key)}"
            name = label or index.english.get(eid) or key.title()
            links = []
            if "ruleset" in payload:
                parent = payload["ruleset"].removeprefix("srd_")
                rule_files = decode(folder / "RuleSet.json")
                title = next((r["fields"]["name"] for r in rule_files if r["pk"]==payload["ruleset"]),None)
                if title:
                    target = index.lookup("en","rule",title) or ("rule:srd-"+slug(parent))
                    links.append(("$.ruleset","entity:"+target))
            records.append(Record(eid,category,f"{path.stem}:{item['pk']}",path.name,"en",payload,
                                  name,review="pending",links=links))
    return records,issues,total


def document_records(document,index):
    source_id = document["source_id"]
    filename = document["file"]
    issues, records, seen = [], [], set()
    linked_pages = set()
    for candidate in document["candidates"]:
        name, category, page = (candidate[k] for k in ("name","category","page"))
        if source_id=="srd-en":
            categories = (category,) if category!="other" else ("class","race","subclass","rule_section","rule","condition","magic_item")
            possible = {found for k in categories if (found:=index.lookup("en",k,name))}
            if len(possible)!=1:
                continue
            eid = next(iter(possible))
            category = eid.split(":",1)[0]
            key = (eid,page)
            if key in linked_pages:
                continue
            linked_pages.add(key)
            external_id = f"{category}:{slug(name)}:p{page}"
            records.append(Record(eid,category,external_id,filename,"en",
                                  {"name":name,"locator_type":"heading"},name,page,candidate["printed"],
                                  "contrasted",evidence="pdf-heading"))
            continue
        if normalized(name) in {"conjuros", "acciones", "objetos magicos"}:
            continue
        external_id = f"{category}:{slug(name)}:p{page}"
        if external_id in seen:
            continue
        seen.add(external_id)
        eid = index.lookup("es",category,name)
        if source_id == "srd-es" and not eid:
            issues.append(("pending_match",external_id,"Cabecera del SRD sin correspondencia bilingüe inequívoca"))
            continue
        if source_id in {"mpmm","tce"} and eid:
            # These books may revise a profile. Preserve a distinct edition even with the same Spanish title.
            eid = f"{category}:{source_id}-{slug(name)}"
        eid = eid or f"{category}:{source_id}-{slug(name)}"
        if source_id=="tce" and category=="class" and normalized(name)=="artifice":
            eid = "class:artificer"
        if source_id=="tce" and category=="progression":
            eid = f"progression:artificer-{candidate['level']}"
        review = "contrasted" if source_id=="srd-es" and eid in index.entity_ids else "pending"
        aliases = []
        if candidate["method"] != "pdf-bookmark" and source_id in ("phb","mm"):
            mapping = decode(DATA / "Esquemas/spanish_crosswalk.json").get(eid,{})
            if mapping and normalized(name)!=normalized(mapping["names"][0]):
                aliases = [name]
                name = mapping["names"][0]
        links = [("$.class","entity:class:artificer")] if category=="progression" else []
        if candidate.get("variant_of"):
            links.append(("$.variant_of","entity:"+candidate["variant_of"]))
        records.append(Record(eid,category,external_id,filename,"es",candidate,name,page,candidate["printed"],
                              review,aliases=aliases,links=links,evidence=candidate["method"]))
    return records,issues,len(document["candidates"])


def approx_pairs(records, index):
    from difflib import get_close_matches

    names = defaultdict(dict)
    for (lang,category,name), ids in index.by_name.items():
        if lang == "es" and len(ids)==1:
            names[category][name] = next(iter(ids))
    for record in records:
        if not record.page or not record.name or record.category not in {"spell","creature","magic_item"}:
            continue
        name = normalized(record.name)
        candidates = names[record.category]
        if name in candidates:
            continue
        matches = get_close_matches(name,candidates,n=2,cutoff=.85)
        if matches:
            yield ("possible_duplicate",record.external_id,", ".join(candidates[x] for x in matches))
