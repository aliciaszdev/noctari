"""C1 comparison of reference inventory rows. Opens Noctari's catalogue read-only."""
import argparse
import csv
import html
import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlencode

from .catalog import Catalog
from .editorial import inventory as documentary_inventory
from .model import DATA, DATABASE, REVISION, ROOT, now
from .profiles import SCHOOLS
from .reconcile_fields import CORE, name_key, project
from .reconciliation import Reconciliation, _fingerprint
from .reference_inventories import snapshot
from .verify import write


OUT = DATA/"Informes/Privados/01c3b2a/c1"
INPUT = ROOT/"04_Recursos/10_RecursosListados"
MAPPING = DATA/"Esquemas/reference_inventories.json"
RACES = {"race","subrace","lineage"}
CONTEXT = {"subclass","class","class_feature","racial_trait","rule_section","feat"}
STRUCTURED = {"bits","bits-archive","magical20","foundry-331","open5e","open5e-data"}
OPEN_REFERENCE = STRUCTURED | {"srd-en","srd-es","5thsrd"}
SOURCE_TITLES = {
    "phb":("manual del jugador","player's handbook"),"dmg":("guía del dungeon master","dungeon master's guide"),
    "tce":("caldero de tasha para todo","tasha's cauldron of everything"),
    "xge":("guía de xanathar para todo","xanathar's guide to everything"),
    "mpmm":("monstruos del multiverso","mordenkainen presents: monsters of the multiverse"),
    "erlw":("eberron: rising from the last war",),"eecp":("elemental evil player's companion",),
    "egtw":("explorer's guide to wildemount",),"ai":("acquisitions incorporated",),
    "ftd":("fizban's treasury of dragons","tesoro de dragones de fizban"),
    "scc":("strixhaven: a curriculum of chaos",),"llk":("lost laboratory of kwalish",),
    "bmt":("the book of many things",),"aag":("spelljammer: astral adventurer's guide",),
    "pso":("planescape: sigil and the outlands",),"ggtr":("guildmasters' guide to ravnica",),
    "idrotf":("icewind dale: rime of the frostmaiden",),
    "scag":("guía del aventurero de la costa de la espada","sword coast adventurer's guide"),
    "mot":("mythic odysseys of theros",),"vrgr":("van richten's guide to ravenloft",),
    "bgg":("bigby presents: glory of the giants",),"dsotdq":("dragonlance: shadow of the dragon queen",),
}
BOOK_KEYS = {name_key(value):code for code,names in SOURCE_TITLES.items() for value in (code,*names)}
SCHOOL_KEYS = {name_key(label):key for key,spanish in SCHOOLS.items() for label in (key,spanish)}
SRD_SPELL_ALIASES = {name_key(published):name_key(srd) for published,srd in (
    ("Leomund's Secret Chest","Secret Chest"),("Mordenkainen's Faithful Hound","Faithful Hound"),
    ("Mordenkainen's Private Sanctum","Private Sanctum"),("Otto's Irresistible Dance","Irresistible Dance"),
    ("Rary's Telepathic Bond","Telepathic Bond"),
)}
STATUS = {
    "complete":"Encontrada y completa","partial":"Encontrada parcialmente","reference":"Solo referencia",
    "documentary":"Propuesta documental","ambiguous":"Correspondencia ambigua","absent":"Ausente",
    "pending":"Pendiente de comprobación","incompatible":"Incompatible con 2014",
    "context":"Contextual fuera del denominador",
}


def publication(value):
    cleaned = re.sub(r"\s*\(20\d\d\)$","",str(value or "").strip())
    return BOOK_KEYS.get(name_key(cleaned),name_key(cleaned))


def row_publications(row):
    values = row["values"]
    first = values.get("manual_code") or values.get("manual") or ""
    expected = {publication(value) for value in str(first).split(" / ") if value}
    alternatives = {publication(value) for value in str(values.get("other_publications") or "").split(" / ") if value}
    return expected,alternatives


def expected_key(row):
    """Keep distinct publications of races and hierarchies of subclasses."""
    category,keys = row["category"],row["keys"]
    name = keys.get("name_en") or keys.get("name_es") or ""
    return (category,name,keys.get("parent_en") or keys.get("parent_es") or "",
            tuple(sorted(row_publications(row)[0])) if category=="race" else ())


def publication_compatible(row):
    seen = (row["values"].get("edition"),row["values"].get("manual"),row["values"].get("classification"))
    return not any(re.search(r"\b(?:2024|2025|5\.2(?:\.\d+)?)\b",str(value or "")) for value in seen)


def profile_state(profile):
    fields = profile["fields"]
    actual = {key:item["value"] for key,item in fields.items()}
    category = profile["category"]
    required = set(CORE.get(category,()))-{"features_or_text"}
    have = set(actual)
    if category=="spell":
        required.update(("concentration","ritual","components","access"))
        if {"verbal","somatic","material"}<=have:
            have.add("components")
        if any(row["kind"]=="spell_access" for row in profile["relations"]):
            have.add("access")
        if actual.get("material") is True or "M" in (actual.get("components") or []):
            required.add("material_text")
    elif category=="class":
        required.update(("saving_throws","progression_features","subclass_access"))
        steps = actual.get("progression") or []
        if ({step["level"] for step in steps}!=set(range(1,21)) or
                any(step["proficiency_state"]!="observed" for step in steps)):
            have.discard("progression")
        if len(steps)==20 and all(step.get("feature_entries") or step.get("printed_features") for step in steps):
            have.add("progression_features")
        if any(row["kind"]=="subclass" and row["category"]=="subclass" for row in profile["relations"]):
            have.add("subclass_access")
    elif category=="subclass":
        required.update(("level","feature_descriptions"))
        if any(row["category"]=="class" and row["kind"]=="subclass" for row in profile["relations"]):
            have.add("parent")
        steps = actual.get("subclass_levels") or []
        if steps:
            have.add("features")
            if all(step.get("features") and all(feature.get("text") for feature in step["features"])
                   for step in steps):
                have.add("feature_descriptions")
            if any(step.get("level") is not None for step in steps):
                have.add("level")
    elif category in RACES:
        required.update(("size","speed","traits"))
        if "trait_text" in have or any(row["kind"]=="racial_trait" for row in profile["relations"]):
            have.add("traits")
    descriptions = {lang:bool(fields.get("description_"+lang)) for lang in ("es","en")}
    documented = any(any(mark.get("method")!="local_excerpt" for mark in fields.get("description_"+lang,{}).get("sources",[]))
                     for lang in ("es","en"))
    editions = {variation["id"]:variation["sources"] for variation in profile["versions"] if not variation["historical"]}
    blocked = sorted(key for key,field in fields.items() if field["status"]=="blocked")
    missing = required-have
    names = {lang:actual.get("name_"+lang) for lang in ("es","en")}
    mechanics = sorted(key for key in actual if key not in {"name_es","name_en","description_es","description_en","parent"})
    complete = documented and all(names.values()) and bool(editions) and not missing and not blocked
    state = "complete" if complete else "partial" if mechanics or any(descriptions.values()) else "reference"
    return {"state":state,"missing_core":sorted(missing),"core":sorted(required),"core_present":sorted(required & have),
            "description":descriptions,"non_excerpt_documentation":documented,"names":names,
            "mechanics":mechanics,"editions":editions,"blocked":blocked,
            "conflicts":sorted(key for key,value in fields.items() if value.get("conflict")),
            "selected_edition":profile["edition"],
            "values":{key:actual[key] for key in ("level","school","hit_die","size","speed","casting_time","range",
                         "duration","verbal","somatic","material","ritual","concentration") if key in actual}}


def read_catalogue(catalog, revision):
    with catalog.connection() as db:
        identities = {row["id"]:dict(row) for row in db.execute("SELECT * FROM canonical_entity ORDER BY id")}
        catalogue = {key:{"category":row["category"],"labels":defaultdict(set),"manuals":set(),
                          "parents":set(),"records":defaultdict(set),"externals":set()}
                     for key,row in identities.items()}
        for key,row in identities.items():
            catalogue[key]["parents"].update({row["parent_id"]}-{None})
            for lang in ("es","en"):
                if label := row["name_"+lang]:
                    catalogue[key]["labels"][lang].add(label)
        for row in db.execute("""SELECT l.canonical_id,l.lang,l.name FROM canonical_label l
                              JOIN source s ON s.id=l.source_id AND s.edition='2014'"""):
            catalogue[row["canonical_id"]]["labels"][row["lang"]].add(row["name"])
        for row in db.execute("""SELECT x.origin_id,x.target_id FROM canonical_relation x
              JOIN canonical_entity origin ON origin.id=x.origin_id
              JOIN canonical_entity target ON target.id=x.target_id
              JOIN canonical_record r ON r.version_id=x.version_id AND r.active
              WHERE (origin.category='subclass' AND target.category='class')
                OR (origin.category IN ('race','subrace','lineage') AND target.category IN ('race','subrace','lineage'))
                OR (origin.category='class' AND target.category='subclass' AND x.kind IN ('subclass','subclasses'))"""):
            child,parent = row
            if identities[child]["category"]=="class":
                child,parent = parent,child
            catalogue[child]["parents"].add(parent)
        for row in db.execute("""SELECT r.canonical_id,r.source_id,r.kind,r.external_id,s.kind AS source_kind,
                     s.language,v.payload FROM canonical_record r JOIN source s ON s.id=r.source_id
                     JOIN entity_version v ON v.id=r.version_id WHERE r.active AND s.edition='2014'"""):
            item = catalogue.get(row["canonical_id"])
            if item is None:
                continue
            if row["external_id"]:
                item["externals"].add((row["source_id"],name_key(row["external_id"])))
            if row["source_kind"]=="manual" and row["kind"] in ("entity","partial","revision","variant"):
                item["manuals"].add(row["source_id"])
            if row["source_id"] in OPEN_REFERENCE:
                data = project(item["category"],json.loads(row["payload"]),row["source_id"],row["language"],row["kind"])
                item["records"][row["source_id"]].update(key for key in data if not key.startswith("_"))
    resolver = Reconciliation(catalog)
    relevant = [row for row in identities.values() if row["category"] in RACES|{"spell","class","subclass"}]
    for offset in range(0,len(relevant),100):
        for identifier,profile in resolver.profiles(revision,relevant[offset:offset+100]).items():
            catalogue[identifier]["profile"] = profile_state(profile)
    return identities,catalogue


def exact_index(catalogue):
    result = defaultdict(set)
    spaced = defaultdict(set)
    for identifier,item in catalogue.items():
        for lang,labels in item["labels"].items():
            for label in labels:
                key = name_key(label)
                if key:
                    result[lang,key].add(identifier)
                    spaced[lang,key.replace(" ","")].add(identifier)
    return result,spaced


def candidates_index(rows):
    result = defaultdict(list)
    for row in rows:
        if row["state"]!="expediente":
            result[name_key(row["name"])].append(row)
    return result


def row_names(row):
    return {lang:row["keys"]["name_"+lang] for lang in ("en","es") if row["keys"].get("name_"+lang)}


def spell_comparison_fields(row):
    source = row["original"]
    fields = {"level":row["values"].get("level"),"school":row["values"].get("classification"),
              "casting_time":source.get("Lanzamiento"),"range":source.get("Alcance"),"duration":source.get("Duración")}
    for key,column in (("verbal","Verbal"),("somatic","Somático"),("material","Material"),
                       ("ritual","Ritual"),("concentration","Concentración")):
        if (value := name_key(source.get(column))) in ("si","no"):
            fields[key] = value=="si"
    return {key:value for key,value in fields.items() if value is not None}


def spell_signatures(row, catalogue, publications):
    expected = spell_comparison_fields(row)
    if "level" not in expected or "school" not in expected:
        return []
    def comparable(key,value):
        if key=="school":
            label = name_key(value)
            return SCHOOL_KEYS.get(label,label)
        if isinstance(value,str):
            return _fingerprint(key,value)
        return value

    hints = []
    for identifier,item in catalogue.items():
        if item["category"]!="spell" or not (item["manuals"] & publications):
            continue
        values = item["profile"]["values"]
        keys = expected.keys() & values.keys()
        if not {"level","school"}<=keys:
            continue
        matched = sorted(key for key in keys if comparable(key,expected[key])==comparable(key,values[key]))
        if not {"level","school"}<=set(matched) or len(matched)<7:
            continue
        differs = sorted(keys-set(matched))
        if len(differs)>1:
            continue
        hints.append({"id":identifier,"agree":matched,"differ":differs,"manuals":sorted(item["manuals"] & publications)})
    return sorted(hints,key=lambda hint:(-len(hint["agree"]),len(hint["differ"]),hint["id"]))[:5]


def compare(row, identities, catalogue, exact, spaced, candidates, local_manuals):
    names = row_names(row)
    expected,alternatives = row_publications(row)
    accepted = RACES if row["category"]=="race" else CONTEXT if row["role"]=="context" else {row["category"]}
    by_label = {lang:set(exact[lang,name]) for lang,name in names.items()}
    label_methods = {(lang,identifier):"label" for lang,ids in by_label.items() for identifier in ids}
    for lang,name in names.items():
        if not by_label[lang] and len(name.replace(" ",""))>=6:
            for identifier in spaced[lang,name.replace(" ","")]:
                record = catalogue[identifier]
                if record["category"] in accepted and expected & record["manuals"]:
                    by_label[lang].add(identifier)
                    label_methods[lang,identifier] = "ocr_spacing"
    if row["category"]=="spell" and (alias := SRD_SPELL_ALIASES.get(names.get("en"))):
        for identifier in exact["en",alias]:
            if catalogue[identifier]["records"].keys() & {"srd-en","srd-es","bits","open5e","open5e-data"}:
                by_label["en"].add(identifier)
                label_methods["en",identifier] = "srd_alias"
    hits = set().union(*by_label.values())
    external = row["keys"].get("external_id")
    if external:
        hits.update(identifier for identifier,item in catalogue.items() if any(
            value==external and (not expected or origin in expected) for origin,value in item["externals"]))
    cross = sorted(key for key in hits if catalogue[key]["category"] not in accepted)
    matches = {key for key in hits if catalogue[key]["category"] in accepted}
    docs = {}
    for key in names.values():
        for doc in candidates[key]:
            if doc["category"] in accepted:
                docs[doc["id"]] = {field:doc[field] for field in ("id","state","source_id","physical","status","canonical_id")}
                docs[doc["id"]]["publication_match"] = (not expected or doc["source_id"] in expected|alternatives)
    candidates_by_identity = defaultdict(set)
    for doc in docs.values():
        if doc["canonical_id"] and doc["state"]=="linked":
            candidates_by_identity[doc["canonical_id"]].add(doc["source_id"])
    context = {row["keys"].get("parent_"+lang) for lang in ("es","en")}-{None}
    evidence = {}
    for identifier in sorted(matches):
        item = catalogue[identifier]
        sources = item["manuals"] | candidates_by_identity[identifier]
        parent_labels = {name_key(name) for parent in item["parents"] for labels in catalogue[parent]["labels"].values()
                         for name in labels}
        profile = item.get("profile",{})
        evidence[identifier] = {
            "category":item["category"],"matched_languages":[lang for lang in names if identifier in by_label[lang]],
            "label_methods":{lang:label_methods[lang,identifier] for lang in names if (lang,identifier) in label_methods},
            "manuals":sorted(sources),"first_publication":sorted(sources & expected),
            "alternate_publication":sorted(sources & alternatives),"parents":sorted(item["parents"]),
            "parent_match":bool(context & parent_labels),"profile":profile,
        }
    compatible = publication_compatible(row)
    label_sets = [matches & by_label[lang] for lang in names]
    cross_language_conflict = len(label_sets)==2 and all(label_sets) and not (label_sets[0]&label_sets[1])
    state,selected,method = "absent",None,None
    if row["role"]=="context":
        state = "context"
    elif not compatible:
        state = "incompatible"
    elif row.get("pending_formula_identity"):
        state = "pending"
    elif cross_language_conflict:
        state = "ambiguous"
    elif matches:
        chosen = set(matches)
        established = {key for key in chosen if evidence[key]["first_publication"]}
        if established:
            chosen &= established
        elif row["category"]!="race":
            reprints = {key for key in chosen if evidence[key]["alternate_publication"]}
            if reprints:
                chosen &= reprints
        if row["category"]=="subclass" and context:
            corresponding = {key for key in chosen if evidence[key]["parent_match"]}
            if corresponding:
                chosen &= corresponding
        if len(chosen)>1:
            both = {key for key in chosen if len(evidence[key]["matched_languages"])==2}
            if len(both)==1:
                chosen &= both
        if len(chosen)!=1:
            state = "ambiguous"
        else:
            key = next(iter(chosen))
            info = evidence[key]
            if row["category"]=="race" and expected and not info["first_publication"]:
                state = "pending"
            elif row["category"]=="subclass" and context and info["parents"] and not info["parent_match"]:
                state = "pending"
            else:
                selected = key
                state = info["profile"].get("state","reference")
                if state=="complete" and expected and not (info["first_publication"] or info["alternate_publication"]):
                    state = "partial"
                if state=="complete" and row["category"]=="subclass" and context and not info["parent_match"]:
                    state = "partial"
                exact_names = [lang for lang in names if names[lang]==name_key(identities[key].get("name_"+lang))]
                routes = set(info["label_methods"].values())
                method = ("external_id" if external and not routes else "srd_alias" if "srd_alias" in routes else
                          "ocr_spacing" if "ocr_spacing" in routes else "canonical_label" if exact_names else "alias")
    if state=="absent":
        if any(doc["state"] in ("proposal","linked") and doc["publication_match"] for doc in docs.values()):
            state = "documentary"
        elif docs or cross:
            state = "pending"
    fuzzy = {}
    if state in ("absent","pending") and not matches:
        for lang,value in names.items():
            if len(value)<6:
                continue
            for (known_lang,label),ids in exact.items():
                if lang!=known_lang or not ids or abs(len(value)-len(label))>6:
                    continue
                candidates_for_category = [key for key in ids if catalogue[key]["category"] in accepted and
                                           catalogue[key]["manuals"] & expected]
                if candidates_for_category:
                    ratio = SequenceMatcher(None,value,label,autojunk=False).ratio()
                    if ratio>=.91:
                        fuzzy.update({key:max(fuzzy.get(key,0),round(ratio,3)) for key in candidates_for_category})
        if fuzzy and state=="absent":
            state = "pending"
    signatures = []
    if row["category"]=="spell" and state in ("absent","pending") and not matches:
        signatures = spell_signatures(row,catalogue,expected)
        if signatures and state=="absent":
            state = "pending"
    opportunity = {}
    discrepancy = []
    if selected:
        profile = evidence[selected]["profile"]
        missing = set(profile.get("missing_core",[]))
        missing.update("description_"+lang for lang,value in profile.get("description",{}).items() if not value)
        printed = {*expected,*alternatives}
        # A supplement-only publication cannot borrow a different edition's mechanics.
        eligible = row["category"]!="race" or bool(printed & {"phb","dmg","tce"} and
                                                    profile.get("selected_edition") in ("srd2014","2014-core"))
        for source,fields in catalogue[selected]["records"].items():
            if eligible and fields & missing:
                opportunity[source] = sorted(fields & missing)
        for key in ("level","school"):
            column = "classification" if key=="school" else key
            value,observed = row["values"].get(column),profile.get("values",{}).get(key)
            left,right = name_key(value),name_key(observed)
            if key=="school":
                left,right = SCHOOL_KEYS.get(left,left),SCHOOL_KEYS.get(right,right)
            if value is not None and observed is not None and left!=right:
                discrepancy.append({"field":key,"inventory":value,"profile":observed})
    return {key:row[key] for key in ("file","sheet","row","category","role")} | {
        "names":{lang:row["values"].get("name_"+lang) for lang in ("es","en")},
        "classification":row["values"].get("classification"),"reference_manual":row["values"].get("manual"),
        "book_ids":sorted(expected),"reprints":sorted(alternatives),
        "local_books":sorted((expected|alternatives) & local_manuals),"compatible_scope":compatible,
        "status":state,"identity":selected,"method":method,"exact_candidates":evidence,"candidate_records":list(docs.values()),
        "cross_language_conflict":cross_language_conflict,
        "near_matches":dict(sorted(fuzzy.items(),key=lambda item:(-item[1],item[0]))[:5]),
        "mechanical_signatures_for_review":signatures,
        "cross_category":cross,"structured_existing_field_gaps":opportunity,"inventory_discrepancies":discrepancy,
    }


def report(catalog, revision, references):
    identities,records = read_catalogue(catalog,revision)
    exact,spaced = exact_index(records)
    docs = candidates_index(documentary_inventory(catalog,revision)["candidates"])
    with catalog.connection() as db:
        local = {row[0] for row in db.execute("SELECT id FROM source WHERE kind='manual' AND access='local'")}
    original_rows = [row for workbook in references for row in workbook["entries"]]
    duplicate_keys = Counter(expected_key(row) for row in original_rows if row["role"]=="expected")
    rows = []
    for row in original_rows:
        result = compare(row,identities,records,exact,spaced,docs,local)
        result["possible_duplicate"] = duplicate_keys[expected_key(row)]>1
        rows.append(result)
    distribution = defaultdict(Counter)
    selected = defaultdict(set)
    possible_spells = set()
    for row in rows:
        counts = distribution[row["category"]]
        counts.update(rows=1,compatible_scope=row["compatible_scope"],candidate_evidence=bool(row["candidate_records"]),
                      alternate_label=row["method"] in ("alias","ocr_spacing","srd_alias"),possible_duplicate=row["possible_duplicate"],
                      with_structured_fields=bool(row["structured_existing_field_gaps"]),
                      with_structured_dataset_fields=bool(STRUCTURED & row["structured_existing_field_gaps"].keys()))
        counts[row["status"]] += 1
        if row["identity"]:
            selected[row["category"]].add(row["identity"])
        if row["category"]=="spell":
            possible_spells.update(row["exact_candidates"])
            possible_spells.update(row["near_matches"])
            possible_spells.update(hint["id"] for hint in row["mechanical_signatures_for_review"])
            possible_spells.update(doc["canonical_id"] for doc in row["candidate_records"] if doc["canonical_id"])
    spell_additional = [{"id":key,"names":records[key]["profile"]["names"],"state":records[key]["profile"]["state"]}
                        for key,row in identities.items() if row["category"]=="spell" and key not in selected["spell"]]
    for row in spell_additional:
        row["pending_inventory_evidence"] = row["id"] in possible_spells
    races = [row for row in original_rows if row["category"]=="race"]
    race_inventory = {"publication_rows":len(races),"en_labels":len({row["keys"]["name_en"] for row in races}),
                      "families":len({row["keys"]["parent_en"] for row in races if row["keys"].get("parent_en")}),
                      "types":dict(Counter(row["values"]["classification"] for row in races))}
    cross = [{"row":row["row"],"category":row["category"],"sheet":row["sheet"],"names":row["names"],
              "selected":row["identity"],"alternate_ids":row["exact_candidates"],"other_categories":row["cross_category"]}
             for row in rows if row["possible_duplicate"] or len(row["exact_candidates"])>1 or row["cross_category"]]
    catalogue_counts = Counter(row["category"] for row in identities.values())
    return {"revision":revision,"date_utc":now(),"status_labels":STATUS,"inventory_rows":rows,
            "by_category":{key:dict(value) for key,value in sorted(distribution.items())},
            "catalogue_counts":dict(sorted(catalogue_counts.items())),
            "unique_inventory":dict(Counter(key[0] for key in duplicate_keys)),
            "unique_matched":{key:len(value) for key,value in selected.items()},
            "race_inventory":race_inventory,"duplicate_or_classification_review":cross,
            "spell_canonical_without_link":spell_additional,
            "workbooks":[{key:value for key,value in ref.items() if key not in ("entries","auxiliary")} for ref in references]}


def studio_link(row, revision):
    if row["identity"]:
        return "http://127.0.0.1:8765/#ficha?"+urlencode({"ref":"canonical:"+row["identity"]})
    if len(row["candidate_records"])==1:
        return "http://127.0.0.1:8765/#expediente?"+urlencode({"id":row["candidate_records"][0]["id"],"revision":revision})
    return ""


def write_rows(output, data):
    def safe(value):
        value = str(value or "")
        return "'"+value if re.match(r"^\s*[=+\-@]",value) else value
    fields = ("file","sheet","row","category","name_es","name_en","manual","status","identity","method","candidates","studio")
    output.mkdir(parents=True,exist_ok=True)
    with (output/"COBERTURA_POR_FILA.csv").open("w",encoding="utf-8-sig",newline="") as file:
        writer = csv.writer(file)
        writer.writerow(fields)
        for row in data["inventory_rows"]:
            writer.writerow(map(safe,[row["file"],row["sheet"],row["row"],row["category"],row["names"]["es"],
                row["names"]["en"],row["reference_manual"],row["status"],row["identity"],row["method"],
                " ".join(doc["id"] for doc in row["candidate_records"]),studio_link(row,data["revision"])]))
    for status in ("absent","partial","reference","documentary","ambiguous","pending"):
        write(output/f"FILAS_{status.upper()}.json",[row for row in data["inventory_rows"] if row["status"]==status])
    write(output/"CONJUROS_SIN_FILA_VINCULADA.json",data["spell_canonical_without_link"])
    write(output/"DUPLICADOS_Y_CLASIFICACIONES_POR_REVISAR.json",data["duplicate_or_classification_review"])
    write(output/"COBERTURA_C1.json",data)
    write(output/"COBERTURA_C1.html",coverage_html(data))


def coverage_html(data):
    categories = {"spell":"Conjuros","class":"Clases","subclass":"Subclases","race":"Razas y variantes","option":"Opciones"}
    counts = data["by_category"]
    esc = lambda value:html.escape(str(value or ""),quote=True)
    headers = ("complete","partial","reference","documentary","ambiguous","pending","absent","incompatible")
    summary = "".join("<tr><th>"+name+"</th>"+f"<td>{counts.get(key,{}).get('rows',0)}</td>"+
                      "".join(f"<td>{counts.get(key,{}).get(state,0)}</td>" for state in headers)+"</tr>"
                      for key,name in categories.items() if key!="option" and key in counts)
    table = []
    for row in data["inventory_rows"]:
        open_studio = studio_link(row,data["revision"])
        route = f'<a href="{esc(open_studio)}">Abrir en Studio</a>' if open_studio else ""
        proof = f'{len(row["exact_candidates"])} coincidencias · {len(row["candidate_records"])} registros documentales'
        table.append(f'<tr data-category="{esc(row["category"])}" data-status="{esc(row["status"])}">' +
                     "".join("<td>"+esc(value)+"</td>" for value in (categories.get(row["category"],row["category"]),
                         row["names"]["es"],row["names"]["en"],row["reference_manual"],
                         f'{row["sheet"]} · {row["row"]}',STATUS[row["status"]],proof))+f'<td>{route}</td></tr>')
    def options(labels):
        return "".join(f'<option value="{esc(key)}">{esc(value)}</option>' for key,value in labels.items())
    return rf"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Noctari · Cobertura C1</title><style>
body{{font:1rem/1.5 system-ui;background:#19151f;color:#f4eef9;margin:2rem auto;max-width:90rem;padding:0 1rem}}
a{{color:#dcc1fc}}table{{border-collapse:collapse;width:100%}}th,td{{padding:.5rem;text-align:left;border-bottom:1px solid #51425f}}
th{{background:#282033}}.table{{overflow:auto;margin-block:1rem 2rem}}label{{display:inline-flex;gap:.45rem;align-items:center;margin:.3rem .8rem .3rem 0}}
select,input{{padding:.35rem;color:#f4eef9;background:#282033;border:1px solid #756383}}[hidden]{{display:none}}
</style><h1>Cobertura de inventarios · 01C.3B.2A C1</h1>
<p>El estado completo mide el núcleo observado de la ficha. Las publicaciones, los contextos y la cobertura total se conservan en el informe JSON.</p>
<p><a href="COBERTURA_POR_FILA.csv">CSV por fila</a> · <a href="COBERTURA_C1.json">Evidencia JSON</a> ·
<a href="AUDITORIA_FUENTES.json">Fuentes registradas</a> · <a href="OPORTUNIDADES_ESTRUCTURADAS.json">Oportunidades estructuradas</a></p>
<div class="table"><table><thead><tr><th>Categoría</th><th>Entradas</th>{''.join('<th>'+STATUS[key]+'</th>' for key in headers)}</tr>
</thead><tbody>{summary}</tbody></table></div>
<h2>Comparación por fila</h2>
<label>Categoría <select id="category"><option value="">Todas</option>{options(categories)}</select></label>
<label>Estado <select id="status"><option value="">Todos</option>{options(STATUS)}</select></label>
<label>Nombre o manual <input id="query" type="search"></label><p id="count" aria-live="polite"></p>
<div class="table"><table id="evidence"><thead><tr><th>Categoría</th><th>Nombre ES</th><th>Nombre EN</th>
<th>Manual</th><th>Hoja y fila</th><th>Estado</th><th>Evidencia</th><th>Ficha</th></tr></thead>
<tbody>{''.join(table)}</tbody></table></div>
<script>
const category=document.getElementById("category"), status=document.getElementById("status"), query=document.getElementById("query");
const normalize=value=>value.toLocaleLowerCase("es").normalize("NFD").replace(/\p{{M}}/gu,"");
const rows=[...document.querySelectorAll("#evidence tbody tr")].map(row=>[row,normalize(row.textContent)]);
function update(){{
  const search=normalize(query.value.trim()); let shown=0;
  for(const [row,text] of rows){{
    row.hidden=Boolean((category.value&&row.dataset.category!==category.value)||(status.value&&row.dataset.status!==status.value)||!text.includes(search));
    if(!row.hidden)shown++;
  }}
  document.getElementById("count").textContent=shown+" filas";
}}
for(const control of [category,status,query])control.addEventListener("input",update);
update();
</script></html>"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DATABASE)
    parser.add_argument("--revision",default=REVISION)
    parser.add_argument("--input",type=Path,default=INPUT)
    parser.add_argument("--mapping",type=Path,default=MAPPING)
    parser.add_argument("--output",type=Path,default=OUT)
    args = parser.parse_args(argv)
    mapping = json.loads(args.mapping.read_text(encoding="utf-8-sig"))
    references = [snapshot(args.input/file,spec,args.output/"inventarios") for file,spec in mapping["files"].items()]
    coverage = report(Catalog(args.db),args.revision,references)
    write_rows(args.output,coverage)
    print(json.dumps({"by_category":coverage["by_category"],"unique_inventory":coverage["unique_inventory"],
                      "unique_matched":coverage["unique_matched"]},ensure_ascii=False))


if __name__=="__main__":
    main()
