"""Reconciliación auditable de identidades del compendio de 2014."""
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field

from common import DATA, compact, decode, digest, normalized

POLICY = "01c1.1"
SECTION_OWNERS = {
    "hit-points": {8:"barbarian",11:"bard",15:"cleric",19:"druid",24:"fighter",26:"monk",
                   30:"paladin",35:"ranger",39:"rogue",42:"sorcerer",46:"warlock",52:"wizard"},
    "equipment": {8:"barbarian",11:"bard",15:"cleric",19:"druid",24:"fighter",26:"monk",
                  30:"paladin",35:"ranger",39:"rogue",42:"sorcerer",46:"warlock",52:"wizard"},
    "spellcasting": {11:"bard",15:"cleric",19:"druid",31:"paladin",36:"ranger",
                     43:"sorcerer",52:"wizard"},
    "cantrips": {12:"bard",15:"cleric",20:"druid",43:"sorcerer",46:"warlock",52:"wizard"},
    "spell-slots": {12:"bard",36:"ranger",43:"sorcerer",47:"warlock"},
}
CONTEXT_SOURCES = {
    ("open5e","rules:srd_backgrounds_equipment"): "backgrounds",
    ("open5e","rules:srd_monsters_equipment"): "monsters",
    ("open5e","rules:srd_multiclassing_spellcasting"): "multiclassing",
    ("open5e","rules:srd_monsters_spellcasting"): "monsters",
    ("open5e-data","Rule:srd_monsters_hit-points"): "monsters",
    ("5thsrd","01b:monster_rules:301"): "monsters",
    ("5thsrd","01b:monster_rules:252"): "monsters",
    ("5thsrd","01b:monster_rules:69"): "monsters",
    ("5thsrd","01b:multiclassing:69"): "multiclassing",
}
CONTEXT_PAGES = {
    ("hit-points",255): "monsters",
    ("equipment",60): "backgrounds",
    ("equipment",62): "equipment-chapter",
    ("spellcasting",57): "multiclassing",
    ("spellcasting",258): "monsters",
}
ATYPICAL_LABEL = re.compile(r"(^[1|!]\s*[a-z])|(\b[a-z]\s+[a-z]{4,}\b)|([0-9]\s*(?:po|pp|lb)\b)", re.I)


@dataclass
class Plan:
    decisions: dict = field(default_factory=dict)
    redirects: dict = field(default_factory=dict)
    contexts: dict = field(default_factory=dict)
    records: dict = field(default_factory=dict)
    names: list = field(default_factory=list)
    configurations: dict = field(default_factory=dict)
    issues: dict = field(default_factory=dict)

    def note(self, key, kind, confidence, explanation, evidence):
        self.decisions[key] = (kind, confidence, explanation, evidence)
        return key

    def classify(self, row, kind, key, context=None):
        self.records[row["id"]] = (context, kind, key)

    def name(self, row, name, source, page, key, *, lang="es"):
        self.names.append((row["id"], lang, name, "official", source, page, key))


def source_anchor(row):
    return {k: row[k] for k in ("entity_id", "source_id", "external_id", "digest", "page", "page_printed")}


def spell_signature(row):
    def text(value):
        value = normalized(value or "")
        for original, equivalent in (
            ("concentracion hasta ", ""), ("up to ", ""), ("l accion", "1 action"),
            ("accion", "action"), ("instantaneo", "instantaneous"), ("minutos", "minutes"),
            ("minuto", "minute"), ("horas", "hours"), ("hora", "hour"),
            ("dias", "days"), ("dia", "day"), ("asalto", "round"),
            ("pies", "feet"), ("toque", "touch"), ("lanzador", "self"),
        ):
            value = value.replace(original, equivalent) if original.endswith(" ") else re.sub(
                rf"\b{original}\b", equivalent, value
            )
        return "self" if value.startswith("self ") else value

    return tuple(row[k] for k in ("level","school","concentration","ritual")) + tuple(
        text(row[k]) for k in ("casting_time","duration","range_text")
    )


def equipment_compatible(category, local, original):
    price = re.fullmatch(r"(\d+(?:\.\d{3})*)\s+(po|pp|pc|pe)", local["price_text"].strip())
    currency = {"po":"gp","pp":"sp","pc":"cp","pe":"ep"}
    if not price or original.get("cost") != {"quantity":int(price[1].replace(".","")),"unit":currency[price[2]]}:
        return False
    table = normalized(local["row_text"]).replace(" ", "").replace("ld", "1d").replace("dl", "d1").replace("1o", "10")
    if category == "weapon":
        die = original.get("damage",{}).get("damage_dice")
        return die is not None and (table.startswith(die) or die == "1" and table.startswith("lperfor"))
    ac = original.get("armor_class",{}).get("base")
    return ac is not None and table.startswith(str(ac))


def curated(db, plan, spec, groups, documents, parents):
    pages = set(map(tuple,db.execute("SELECT source_id,page FROM document_page")))

    def documented(source, page):
        return documents.get(source) == spec["documents"].get(source) and (source,page) in pages

    for local, local_page, english, es_page, name in spec["spell"]:
        old, new = f"spell:phb-{local}", f"spell:{english}"
        if new not in groups:
            continue
        translated = [r for r in groups[old] if r["source_id"]=="phb" and r["page"]==local_page]
        original = next((r for r in groups[new] if r["source_id"]=="bits" and r["level"] is not None), None)
        evidence = {"historical":old,"canonical":new,"srd_es_page":es_page,"phb_page":local_page}
        key = f"merge:{old}"
        if (original is None or not translated or len(translated)!=len(groups[old])
            or not documented("phb",local_page) or not documented("srd-es",es_page)
            or not all(spell_signature(r)==spell_signature(original) for r in translated)):
            plan.note(key,"merge","ambiguous","Falta evidencia o la firma de cabecera difiere.",evidence)
            continue
        evidence.update({"records":[source_anchor(r) for r in [original,*translated]],
                         "signature":spell_signature(original),"srd_es_sha256":documents["srd-es"],
                         "document_sha256":documents["phb"]})
        plan.redirects[old] = (new,plan.note(key,"merge","documented",
            "Título cotejado en las dos ediciones de 2014 y cabeceras compatibles.",evidence))
        plan.name(translated[0],name,"srd-es",es_page,key)

    for category, page in (("weapon",151),("armor",147),("shield",147)):
        for local, english in spec[category].items():
            old_category = "armor" if category=="shield" else category
            old, new = f"{old_category}:phb-{local}", f"{category}:{english}"
            if old not in groups or new not in groups:
                continue
            translated = [r for r in groups[old] if r["source_id"]=="phb" and r["page"]==page]
            original = next((r for r in groups[new] if r["source_id"]=="bits"),None)
            key = f"merge:{old}"
            evidence = {"historical":old,"canonical":new,"page":page,"source":"phb"}
            if (original is None or not translated or len(translated)!=len(groups[old]) or not documented("phb",page)
                or not all(equipment_compatible(category,r["data"],original["data"]) for r in translated)):
                plan.note(key,"merge","ambiguous","La fila de equipo requiere verificar precio, dado o CA.",evidence)
                continue
            evidence.update({"records":[source_anchor(r) for r in [original,*translated]],
                             "document_sha256":documents["phb"]})
            plan.redirects[old] = (new,plan.note(key,"merge","documented",
                "Fila del equipo de 2014 y correspondencia nominal cotejada; precio y dado o CA coinciden.",evidence))

    for old,(source,page) in spec["headings"].items():
        if not documented(source,page):
            continue
        for row in groups.get(old,[]):
            if row["source_id"]==source and row["page"]==page:
                key = plan.note(f"heading:{source}:{row['external_id']}","heading","documented",
                    "Encabezado o sección general de la página cotejada.",source_anchor(row))
                plan.classify(row,"heading",key)

    old, new = "racial_trait:phb-race-dwarf-resistencia-enana", "racial_trait:dwarven-resilience"
    local = [r for r in groups.get(old,[]) if r["source_id"]=="phb" and r["page"]==22
             and r["data"].get("parent_entity")=="race:dwarf"]
    original = [r for r in groups.get(new,[]) if r["source_id"]=="open5e-data"
                and "race:dwarf" in parents[r["id"]] and r["external_id"]=="01b:SpeciesTrait:srd_dwarf_dwarven-resilience"]
    if local and len(local)==len(groups[old]) and original and documented("phb",22):
        key = plan.note(f"merge:{old}","merge","documented",
            "Rasgo del enano de 2014: coinciden el propietario, ventaja frente a veneno y resistencia al daño de veneno.",
            {"historical":old,"canonical":new,"records":[source_anchor(r) for r in local+original],
             "document_sha256":documents["phb"]})
        plan.redirects[old] = (new,key)

    if documented("phb",50) and "class_feature:rage" in groups:
        original = next((r for r in groups["class_feature:rage"] if r["source_id"]=="open5e-data"
                         and "class:barbarian" in parents[r["id"]]),None)
        if original:
            key = plan.note("label:class_feature:rage:es","label","documented",
                            "Rasgo del bárbaro: mismo propietario y activación, duración y recursos de 2014.",
                            {"record":source_anchor(original),"source":"phb","page":50,"sha256":documents["phb"]})
            plan.name(original,"Furia","phb",50,key)

    for local,(page,english,rarity,attunement) in spec["magic_item"].items():
        old,new = f"magic_item:dmg-{local}",f"magic_item:{english}"
        if not documented("dmg",page) or old not in groups or new not in groups:
            continue
        translated = [r for r in groups[old] if r["source_id"]=="dmg" and r["page"]==page]
        original = [r for r in groups[new] if r["source_id"]=="open5e"
                    and (r["data"].get("rarity") or {}).get("key")==rarity.replace(" ","-")
                    and r["data"].get("requires_attunement")==attunement]
        es_rarity = {"very rare":"muy rara","uncommon":"infrecuente","rare":"rara"}[rarity]
        key = f"merge:{old}"
        if (translated and len(translated)==len(groups[old]) and original and any(
            r["data"].get("rarity_es")==es_rarity and r["data"].get("requires_attunement")==attunement
            for r in translated
        )):
            evidence = {"historical":old,"canonical":new,"sha256":documents["dmg"],
                        "records":[source_anchor(r) for r in translated+original]}
            plan.redirects[old] = (new,plan.note(key,"merge","documented",
                "Título y función cotejados con la edición 2014; rareza y vinculación compatibles.",evidence))
        else:
            plan.note(key,"merge","ambiguous","Metadatos incompletos o dispares para la pareja de objetos.",
                      {"historical":old,"candidate":new,"source":"dmg","page":page})

    for entity,(page,name) in spec["headwords"].items():
        if not documented("srd-es",page) or entity not in groups:
            continue
        row = next((r for r in groups[entity] if r["source_id"]=="bits"),groups[entity][0])
        key = plan.note(f"label:{entity}:es","label","documented","Término del DRS 5.1 español.",
                        {"anchor":source_anchor(row),"source":"srd-es","page":page,"sha256":documents["srd-es"]})
        plan.name(row,name,"srd-es",page,key)

    if documented("mpmm",103):
        shadowblade = next((r for r in groups.get("creature:mpmm-drow",[])
                            if r["source_id"]=="mpmm" and r["external_id"]=="01b:creature:drow:p103"
                            and r["page"]==103),None)
        if shadowblade:
            evidence = {
                "anchor":source_anchor(shadowblade),"sha256":documents["mpmm"],
                "previous_book":"Mordenkainen’s Tome of Foes","revised_book":"Monsters of the Multiverse",
                "publisher_index":"https://www.dndbeyond.com/monsters?filter-search=Shadow&sort=-cr",
                "publisher_profiles":["https://www.dndbeyond.com/monsters/2560790-drow-shadowblade"],
            }
            key = plan.note("revision:creature:mpmm-drow","revision","documented",
                "La cabecera partida pertenece a Drow Shadowblade; la ficha revisada tiene una alineación publicada diferente.",
                evidence)
            plan.classify(shadowblade,"revision",key)
            plan.name(shadowblade,"Espadachín de las sombras drow","mpmm",103,key)
            plan.name(shadowblade,"Drow Shadowblade","dndb",None,key,lang="en")

    if documented("phb",265) and documented("srd-es",181):
        corrected = next((r for r in groups.get("spell:thunderwave",[])
                          if r["source_id"]=="phb" and r["page"]==265),None)
        if corrected:
            key = plan.note("label:spell:thunderwave:es","extraction","documented",
                            "La inicial del encabezado se lee como O en el PDF renderizado.",
                            {"record":source_anchor(corrected),"source":"phb","page":265,"sha256":documents["phb"]})
            plan.name(corrected,"Ola atronadora","phb",265,key)


def context_for(row, parents, documents, spec):
    identifier = row["entity_id"]
    category, key = identifier.split(":",1)
    source, page = row["source_id"], row["page"]
    if identifier == "racial_trait:darkvision" and source == "open5e-data" and len(parents)==1:
        owner = next(iter(parents))
        if owner.startswith(("race:","subrace:")):
            return owner.replace(":","-"),owner
    if category not in ("rule","rule_section") or key not in SECTION_OWNERS:
        return None
    if source=="srd-en" and documents.get(source)==spec["documents"].get(source):
        if owner := SECTION_OWNERS[key].get(page):
            return f"class-{owner}",f"class:{owner}"
        if context := CONTEXT_PAGES.get((key,page)):
            return context,None
    if context := CONTEXT_SOURCES.get((source,row["external_id"])):
        return context,None
    return None


def record_kind(row, variants):
    data = row["data"]
    source, external = row["source_id"],row["external_id"]
    category = row["category"]
    if "erratum" in variants or source.startswith("errata-"):
        return "erratum"
    if "revision" in variants:
        return "revision"
    if external.startswith("01b:title:") or "bilingual-profile" in external:
        return "alias"
    if external.startswith("01b:lair:"):
        return "component"
    if "reference" in data or external.startswith("01b:CrossReference:"):
        return "reference"
    if "locator_type" in data or data.get("method") == "pdf-bookmark":
        return "localizer"
    if "snapshot_fields" in data or "foundry_system_fields" in data:
        return "partial"
    if category=="spell":
        return "profile" if row["level"] is not None and data.get("desc") else "partial"
    if category=="creature":
        return "profile" if data.get("ability_scores") and data.get("actions") else "partial"
    if category in ("class_feature","racial_trait","magic_item") and data.get("desc"):
        return "profile"
    if source=="open5e-data" and external.startswith("ItemSet:"):
        return "component"
    if row["page"] is not None or category in ("progression","table"):
        return "component"
    return None


def configuration(row, bases, entities):
    source, external, data = row["source_id"],row["external_id"],row["data"]
    if source=="open5e":
        options = ((kind,(data.get(kind) or {}).get("key")) for kind in ("weapon","armor"))
    elif source=="open5e-data":
        options = ((kind,data.get("snapshot_fields",{}).get(kind)) for kind in ("weapon","armor"))
    else:
        return None
    for kind,key in options:
        if not key:
            continue
        base = bases.get((kind,key))
        if base:
            return base,base,{"base_key":key,"type":kind}
        fallback = f"{kind}:{key.removeprefix('srd_')}"
        if fallback in entities and key.startswith("srd_"):
            return fallback,fallback,{"base_key":key,"type":kind}
    return None


def build_plan(db):
    spec = decode(DATA/"Esquemas/identity_2014.json")
    documents = dict(db.execute("SELECT source_id,sha256 FROM document"))
    entities = dict(db.execute("SELECT id,category FROM entity"))
    versions = {}
    groups = defaultdict(list)
    for record in db.execute("""SELECT v.*,e.category,s.level,s.school,s.casting_time,s.range_text,
                              s.duration,s.concentration,s.ritual FROM entity_version v
                              JOIN entity e ON e.id=v.entity_id LEFT JOIN spell s ON s.version_id=v.id
                              WHERE v.active ORDER BY v.id"""):
        row = dict(record)
        row["data"] = json.loads(row.pop("payload"))
        groups[row["entity_id"]].append(row)
        versions[row["id"]] = row
    parents, variants = defaultdict(set), defaultdict(set)
    for vid,target in db.execute("SELECT version_id,target_id FROM relation WHERE kind='parent'"):
        parents[vid].add(target)
    for vid,kind in db.execute("SELECT version_id,kind FROM variant"):
        variants[vid].add(kind)
    plan = Plan()
    curated(db,plan,spec,groups,documents,parents)
    bases = {(r["category"],r["external_id"].split(":")[-1]):r["entity_id"] for r in versions.values()
             if r["category"] in ("weapon","armor") and r["source_id"]=="open5e"
             and r["external_id"].startswith(("weapons:","armor:"))}
    base_configurations = {}
    for row in versions.values():
        if row["category"]!="magic_item" or "official_variant" not in variants[row["id"]]:
            continue
        result = configuration(row,bases,entities)
        if result:
            base_configurations[(row["entity_id"],row["external_id"].split(":")[-1])] = result

    for row in versions.values():
        vid, source, external = row["id"],row["source_id"],row["external_id"]
        if vid in plan.records:
            continue
        kind = record_kind(row,variants[vid])
        context = context_for(row,parents[vid],documents,spec)
        anchor = source_anchor(row)
        key = f"record:{source}:{external}"
        if context and (context[1] is None or context[1] in entities):
            context_key,parent = context
            historical = row["entity_id"]
            identity = f"{historical}@{context_key}"
            plan.contexts[identity] = (historical,parent,context_key)
            plan.classify(row,kind or "component",plan.note(key,"split","identifier",
                "Contexto explícito de capítulo, propietario o localizador del DRS.",{**anchor,"context":context}),identity)
        elif row["category"]=="magic_item" and source in ("open5e","open5e-data") and (
            match := base_configurations.get((row["entity_id"],external.split(":")[-1]))
        ):
            plan.classify(row,"configuration",plan.note(key,"configuration","identifier",
                "Configuración del mismo objeto y equipo base identificados por clave original.",anchor))
            base,parameter,properties = match
            plan.configurations[vid] = (row["entity_id"],base,parameter,properties)
        elif (source=="phb" and row["category"]=="weapon" and row["page"]==152
              and documents.get("phb")==spec["documents"]["phb"]):
            plan.classify(row,"fragment",plan.note(key,"fragment","documented",
                "Fila de la tabla de equipo de aventureros importada bajo armas; requiere identificación por columna.",anchor))
        elif kind:
            plan.classify(row,kind,plan.note(key,"classification","identifier",
                "Clasificación estructural por formato de origen; conserva el registro original.",anchor))
    candidates(db,plan,versions,groups,parents)
    return plan


def candidates(db, plan, versions, groups, parents):
    names = defaultdict(set)
    spell_signatures = defaultdict(set)
    for r in versions.values():
        if r["category"]=="spell" and r["level"] is not None and r["source_id"]=="bits":
            spell_signatures[spell_signature(r)].add(r["entity_id"])
    for row in db.execute("""SELECT l.entity_id,l.name,e.category FROM label l
                           JOIN entity e ON e.id=l.entity_id JOIN entity_version v ON v.id=l.version_id
                           WHERE v.active AND l.lang='es' AND l.role='name'"""):
        names[(row["category"],normalized(row["name"]))].add(row["entity_id"])
    merged_targets = {target for target,_ in plan.redirects.values()}
    for row in db.execute("SELECT * FROM current_entity ORDER BY id"):
        entity,category,name = row["id"],row["category"],row["name_es"]
        if category=="spell" and row["name_en"] and not name:
            if entity not in merged_targets:
                plan.note(f"missing-es:{entity}","translation","pending","No consta un nombre español acreditado.",
                          {"identity":entity,"sources":[source_anchor(r) for r in groups[entity]]})
        if not name or entity in plan.redirects:
            continue
        matches = names[(category,normalized(name))] - {entity}
        if category=="spell" and row["name_en"] is None:
            for record in groups[entity]:
                if record["level"] is not None:
                    matches.update(spell_signatures[spell_signature(record)] - {entity})
            plan.note(f"spell-review:{entity}","translation","ambiguous" if matches else "pending",
                      "Revisión por título español acreditado y cabecera; requiere comprobar el texto y su edición.",
                      {"identity":entity,"candidates":sorted(matches),
                       "sources":[source_anchor(r) for r in groups[entity]]})
        elif matches:
            disposition = "ambiguous"
            evidence = {"identity":entity,"candidates":sorted(matches)}
            if category in ("class_feature","racial_trait"):
                context = set().union(*(parents[r["id"]] for r in groups[entity]))
                other = set().union(*(parents[r["id"]] for target in matches for r in groups[target]))
                evidence.update({"owners":sorted(context),"candidate_owners":sorted(other)})
                if context and other and context.isdisjoint(other):
                    disposition = "rejected"
            plan.note(f"homonym:{entity}","candidate",disposition,
                      "Nombre coincidente; requiere distinguir propietario, propiedades y edición.",evidence)
        if ATYPICAL_LABEL.search(name):
            plan.note(f"label-review:{entity}","extraction","pending",
                      "Patrón tipográfico o de columna; comprobar en página antes de corregir.",
                      {"identity":entity,"label":name,"sources":[source_anchor(r) for r in groups[entity]]})

    for old,new in (("creature:mm-drow","creature:mpmm-drow"),):
        if old in groups and new in groups:
            plan.note(f"profile:{old}:{new}","candidate","rejected",
                      "El perfil de MPMM corresponde al espadachín de las sombras. El Drow del Manual de Monstruos tiene desafío, CA y PG distintos.",
                      {"identities":[old,new],"sources":[source_anchor(r) for r in groups[old]+groups[new]]})

    by_external = {(r["source_id"],r["external_id"]):r["id"] for r in versions.values()}
    for row in db.execute("SELECT id,source_id,location,kind FROM issue WHERE active AND version_id IS NULL ORDER BY id"):
        direct = by_external.get((row["source_id"],row["location"]))
        if direct is not None:
            record = versions[direct]
            key = plan.note(f"issue:{row['id']}","issue","identifier",
                           "El localizador es el identificador de registro activo en la misma fuente.",
                           source_anchor(record))
            plan.issues[row["id"]] = (direct,key)


def clear(db):
    for table in ("identity_issue","identity_configuration","identity_name","identity_record",
                  "identity_context","identity_redirect","identity_decision"):
        db.execute(f"DELETE FROM {table}")


def reconcile(db, operation="apply"):
    """Evalúa y materializa con un bloqueo de escritura; preview solo usa una lectura coherente."""
    db.execute("BEGIN" if operation=="preview" else "BEGIN IMMEDIATE")
    try:
        plan = Plan() if operation=="revert" else build_plan(db)
        payload = vars(plan)
        fingerprint = digest(payload)
        summary = {k:len(v) for k,v in payload.items()}
        previous = db.execute("SELECT id,operation,policy,fingerprint FROM identity_run ORDER BY id DESC LIMIT 1").fetchone()
        if operation=="preview":
            db.rollback()
            return {"operation":operation,"fingerprint":fingerprint,"counts":summary,"plan":payload}
        if previous and tuple(previous)[1:]==(operation,POLICY,fingerprint):
            db.rollback()
            return {"operation":operation,"fingerprint":fingerprint,"counts":summary,"changed":False,"run":previous[0]}
        run = db.execute("INSERT INTO identity_run(operation,policy,fingerprint,plan) VALUES(?,?,?,?)",
                         (operation,POLICY,fingerprint,compact(payload))).lastrowid
        clear(db)
        db.executemany("INSERT INTO identity_decision VALUES(?,?,?,?,?,?)",
                      ((key,kind,confidence,reason,compact(evidence),run)
                       for key,(kind,confidence,reason,evidence) in plan.decisions.items()))
        db.executemany("INSERT INTO identity_redirect VALUES(?,?,?)",
                       ((key,*value) for key,value in plan.redirects.items()))
        db.executemany("INSERT INTO identity_context VALUES(?,?,?,?)",
                       ((key,*value) for key,value in plan.contexts.items()))
        db.executemany("INSERT INTO identity_record VALUES(?,?,?,?)",
                       ((key,*value) for key,value in plan.records.items()))
        db.executemany("""INSERT INTO identity_name
              (version_id,lang,name,provenance,source_id,page,decision_id) VALUES(?,?,?,?,?,?,?)""",plan.names)
        db.executemany("INSERT INTO identity_configuration VALUES(?,?,?,?,?)",
                       ((vid,family,base,key,compact(params))
                        for vid,(family,base,key,params) in plan.configurations.items()))
        db.executemany("INSERT INTO identity_issue VALUES(?,?,?)",
                       ((key,*value) for key,value in plan.issues.items()))
        if db.execute("SELECT 1 FROM identity_redirect a JOIN identity_redirect b ON b.historical_id=a.canonical_id").fetchone():
            raise ValueError("La reconciliación contiene una cadena de redirecciones")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("La reconciliación contiene referencias rotas")
        db.commit()
        return {"operation":operation,"fingerprint":fingerprint,"counts":summary,"changed":True,"run":run}
    except BaseException:
        db.rollback()
        raise
