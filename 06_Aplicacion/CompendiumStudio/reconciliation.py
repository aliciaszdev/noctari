"""Read-only, field-level resolution of Noctari's local 2014 compendium."""
import json
import re
from collections import defaultdict

from .catalog import unpack
from .creature_sections import ability_row
from .model import REVISION, Missing, compact
from .reconcile_fields import CORE, CREATURE, EDITOR_KEYS, SOURCES_SRD, STRUCTURED_SOURCES, joined_initial, name_key, project
from .subclass_sections import observations as subclass_observations
from .reconcile_links import for_entities
from .reconcile_tables import (class_header, class_mechanics, documentary_progressions, page_blocks, progression,
                               printed_class_features, progression_value, race_traits)


CORE_SHARED = {"phb","srd-en","srd-es","5thsrd",*STRUCTURED_SOURCES}
SEPARATE_PUBLICATIONS = {"race","subrace","lineage",*CREATURE}
NARRATIVE_KEYS = {"description_es","description_en","trait_text","features_or_text"}
SPANISH_FIELDS = {"casting_time","range","duration","proficiencies","saving_throws","material_text","components"}
TIME_LABELS = {
    "action":"1 acción","1 action":"1 acción","accion":"1 acción","1 accion":"1 acción",
    "bonus action":"1 acción adicional","1 bonus action":"1 acción adicional",
    "accion adicional":"1 acción adicional","1 accion adicional":"1 acción adicional",
    "reaction":"1 reacción","1 reaction":"1 reacción","reaccion":"1 reacción","1 reaccion":"1 reacción",
    "instantaneous":"Instantáneo","instantaneo":"Instantáneo","instantanea":"Instantáneo",
    "until dispelled":"Hasta que se disipe","hasta que se disipe":"Hasta que se disipe",
}


def variant_key(category, source):
    if category in SEPARATE_PUBLICATIONS:
        return "srd2014" if source in SOURCES_SRD else source
    return "2014-core" if source in CORE_SHARED else source


def publishable(data):
    document = data.get("document")
    if isinstance(document,dict):
        game = document.get("gamesystem")
        key = document.get("key")
        if isinstance(game,dict) and game.get("key") and game["key"]!="5e-2014":
            return False
        if isinstance(key,str) and "2024" in key:
            return False
    return not any(isinstance(data.get(key),str) and "/2024/" in data[key] for key in ("url","class_levels"))


def indexed(db, sql, ids, *prefix):
    if not ids:
        return []
    placeholder = ",".join("?" for _ in ids)
    return list(db.execute(sql.replace("{ids}",placeholder),(*prefix,*ids)))


def historical_records(db, ids):
    results = defaultdict(list)
    for row in indexed(db,"""SELECT r.*,v.payload,v.review,v.automation,s.language,s.title,s.authority,s.edition
        FROM canonical_record r JOIN entity_version v ON v.id=r.version_id
        JOIN source s ON s.id=r.source_id
        WHERE r.canonical_id IN ({ids}) ORDER BY r.active DESC,r.version_id DESC""",ids):
        results[row["canonical_id"]].append(unpack(row,"payload"))
    return results


def historical_labels(db, ids):
    groups = defaultdict(list)
    for row in indexed(db,"""SELECT l.canonical_id,l.lang,l.name,l.role,l.provenance,l.version_id,l.source_id,l.page,
        s.edition FROM canonical_label l JOIN source s ON s.id=l.source_id AND s.edition='2014'
        WHERE l.canonical_id IN ({ids}) ORDER BY l.lang,l.provenance,l.name,l.version_id""",ids):
        groups[row["canonical_id"]].append(dict(row))
    return groups


def documentary_records(db, ids, revision):
    groups = defaultdict(list)
    for row in indexed(db,"""SELECT c.*,s.title,s.language,s.edition,
        (SELECT group_concat(i.severity||':'||i.code) FROM pdf_review_issue i
        WHERE i.revision_id=c.revision_id AND i.candidate_id=c.id AND i.status='open') AS open_issues
        FROM pdf_review_candidate_page c JOIN source s ON s.id=c.source_id AND s.edition='2014'
        WHERE c.revision_id=? AND c.canonical_id IN ({ids})
        ORDER BY c.source_id,c.physical,c.id""",ids,revision):
        groups[row["canonical_id"]].append(unpack(row,"fields","provenance"))
    return groups


def source_mark(record, revision=None):
    if revision:
        issues = sorted(set((record.get("open_issues") or "").split(","))-{""})
        return {"source_id":record["source_id"],"title":record["title"],"candidate_id":record["id"],
                "version_id":record["origin_version_id"],"revision":revision,"page":record["physical"],
                "printed":record["printed"],"digest":record["digest"],"kind":record["kind"],
                "status":record["status"],"issues":issues,"language":record.get("language"),"method":"documentary_match"}
    return {"source_id":record["source_id"],"title":record["title"],"version_id":record["version_id"],
            "page":record["page"],"printed":record["page_printed"],"digest":record["digest"],
            "kind":record["kind"],"status":record["review"],"active":bool(record["active"]),
            "language":record["language"],"method":"historical_record" if not record["active"] else "structured_record"}


def _offer(fields, values, citation, rank):
    evidence = dict(citation)
    excerpt = values.get("_excerpt")
    for field,value in values.items():
        if field.startswith("_"):
            continue
        source = evidence | {"field":field}
        if excerpt==field:
            source["method"] = "local_excerpt"
        weight = rank
        if field in NARRATIVE_KEYS and evidence["method"]=="documentary_match":
            weight += 45
        if excerpt==field:
            weight -= 20
        if field=="properties" and isinstance(value,list):
            weight += min(5,len(value))
        if field=="effects" and isinstance(value,list):
            weight += min(4,len(value))
        if field in SPANISH_FIELDS and evidence.get("language")=="es":
            weight += 6
        fields[field].append((weight,value,source))


def _fingerprint(field,value):
    if field in ("casting_time","duration") and isinstance(value,str):
        key = name_key(value)
        if key in TIME_LABELS:
            return "standard-time:"+TIME_LABELS[key]
    if field=="range" and isinstance(value,str):
        match = re.fullmatch(r"\s*(\d+)\s*(feet|foot|ft\.?|pies?|m)\s*",value,re.I)
        if match:
            # Use the 2014 rules' grid equivalents. Retain the source's original measure.
            amount = int(match[1])
            return "grid:"+str(amount*10 if match[2].lower()=="m" else amount*3)
    if field=="components":
        if isinstance(value,str) and (token:=re.match(r"^\s*([VSM](?:\s*,\s*[VSM])*)\b",value,re.I)):
            value = re.findall(r"[VSM]",token[1].upper())
        if isinstance(value,list) and all(isinstance(item,str) and item in "VSM" for item in value):
            return "component-types:"+",".join(sorted(value))
    if field=="properties" and isinstance(value,list):
        return "properties:"+",".join(sorted(value))
    if isinstance(value,str):
        return "text:" + " ".join(value.casefold().split())
    return compact(value)


def _resolve(field,options):
    ordered = sorted(options,key=lambda item:(-item[0],item[2]["source_id"],item[2].get("version_id") or 0))
    initial,winner,_ = ordered[0]
    matches = defaultdict(list)
    for _,value,mark in ordered:
        matches[_fingerprint(field,value)].append(mark | {"documented_value":value} if
            field in SPANISH_FIELDS and isinstance(value,str) and value!=winner else mark)
    chosen = matches.pop(_fingerprint(field,winner))
    distinct = [{"value":value,"sources":matches.pop(key),"rank":score}
                for score,value,_ in ordered if (key:=_fingerprint(field,value)) in matches]
    method = chosen[0]["method"]
    status = "blocked" if chosen[0]["status"]=="blocked" else (
        "proposal" if method in ("documentary_match","edition_geometry") else
        "recovered" if method=="historical_record" else "available"
    )
    conflicts = [item for item in distinct if item["rank"]>=initial-12]
    literals = {}
    if isinstance(winner,str) and field in ("casting_time","duration","range","material_text"):
        for _,value,mark in ordered:
            if mark.get("language") in ("es","en") and _fingerprint(field,value)==_fingerprint(field,winner):
                literals.setdefault(mark["language"],value)
    return {"value":winner,"sources":chosen,"status":status,
            "method":method,"alternatives":[{k:v for k,v in item.items() if k!="rank"} for item in distinct],
            "conflict":bool(conflicts) and field not in NARRATIVE_KEYS,
            **({"literals":literals} if literals else {}),
            "decision":"prefer_structured_2014" if method=="structured_record" else method}


def _chapter_fields(db,revision,identity,records,documents,steps):
    category,title = identity["category"],identity["name_es"]
    if not title or category not in ("class","race","subrace"):
        return []
    spans = {}
    for record in records:
        if record["active"] and record["source_id"] in ("phb","tce","mpmm") and record["page"]:
            spans[(record["source_id"],record["page"])] = {"head":True,"version":record["version_id"]}
    if category=="class":
        for step in steps:
            if step["source_id"] in ("phb","tce") and step["page"] and step["level"]==1:
                scope = spans.setdefault((step["source_id"],step["page"]),{"head":False,"version":step["version_id"]})
                scope["mechanics"] = True
    for document in documents:
        spans.setdefault((document["source_id"],document["physical"]),{"head":True,"version":document["origin_version_id"]})
    out = []
    for (source,page),scope in sorted(spans.items()):
        blocks = page_blocks(db,revision,source,page)
        if not blocks:
            continue
        if category=="class":
            observations = class_header(blocks,title) if scope["head"] else {}
            if scope.get("mechanics"):
                observations.update(class_mechanics(blocks))
        else:
            observations = race_traits(blocks,title)
        for field,(value,evidence) in observations.items():
            out.append((source,field,value,{"source_id":source,"version_id":scope["version"],"revision":revision,
                "page":page,"printed":blocks[0]["printed"],"digest":blocks[0]["digest"],"status":"proposed",
                "method":"edition_geometry","kind":"recovered_block","locators":evidence}))
    return out


def _table_fields(db, revision, documents):
    for doc in documents:
        if doc["category"]!="table" or doc["kind"] not in ("component","entity"):
            continue
        width = doc["fields"].get("column_count")
        if not isinstance(width,int) or not 1<=width<=80:
            continue
        rows = {}
        for cell in db.execute("""SELECT row_no,column_no,value FROM pdf_review_cell
            WHERE revision_id=? AND candidate_id=? ORDER BY row_no,column_no""",(revision,doc["id"])):
            if cell["column_no"]<width:
                rows.setdefault(cell["row_no"],[None]*width)[cell["column_no"]] = json.loads(cell["value"])
        if rows:
            yield doc["source_id"],{"table_rows":list(rows.values()),"table_columns":doc["fields"].get("column_keys") or []},doc


def assemble(db, revision, identity, records, documents, steps, relations, names, edition=None, printed=()):
    category = identity["category"]
    profiles = defaultdict(lambda:defaultdict(list))
    sources = []
    for record in records:
        mark = source_mark(record)
        if record["edition"]!="2014" or not publishable(record["payload"]):
            sources.append(mark|{"excluded":"incompatible_edition"})
            continue
        sources.append(mark)
        if record["kind"]=="configuration" or record["payload"].get("record_type")=="bibliographic-title":
            continue
        variant = variant_key(category,record["source_id"])
        fields = project(category,record["payload"],record["source_id"],record["language"],record["kind"])
        # A retired version may explain a gap, but its values stay in its own historical profile.
        if not record["active"]:
            variant += ":history:"+str(record["version_id"])
        rank = {"bits":110,"magical20":105,"open5e":102,"open5e-data":99,"foundry-331":94}.get(record["source_id"],90)
        if not record["active"]:
            rank = 60
        _offer(profiles[variant],fields,mark,rank)
    anchored = {record["version_id"] for record in records if record["active"] and record["edition"]=="2014"}
    compatible_docs = []
    for doc in documents:
        mark = source_mark(doc,revision)
        sources.append(mark)
        if doc["origin_version_id"] not in anchored or doc["category"]!=category or doc["resolution"] not in ("proposed","confirmed"):
            continue
        compatible_docs.append(doc)
        # Revisions and variants receive a separate profile rather than donating individual mechanics.
        variant = variant_key(category,doc["source_id"])
        if doc["kind"]=="revision":
            variant += ":document:"+doc["id"]
        fields = project(category,doc["fields"],"document",doc["language"],doc["kind"])
        rank = 83 if doc["status"]=="blocked" else 86
        if category in CREATURE:
            rank = 111
        _offer(profiles[variant],fields,mark,rank)
    for source,field,value,mark in _chapter_fields(db,revision,identity,records,compatible_docs,steps):
        _offer(profiles[variant_key(category,source)],{field:value},mark,87)
    if category=="subclass":
        for source,values,mark in subclass_observations(db,revision,identity,records):
            _offer(profiles[variant_key(category,source)],values,mark,87)
            sources.append(mark)
    if category in CREATURE:
        for doc in compatible_docs:
            variant = variant_key(category,doc["source_id"])
            if "abilities" not in profiles[variant] and (
                result := ability_row(db,revision,doc["source_id"],doc["physical"],doc["name"])
            ):
                abilities,mark = result
                _offer(profiles[variant],{"abilities":abilities},mark,87)
                sources.append(mark)
    for source,values,doc in _table_fields(db,revision,compatible_docs):
        _offer(profiles[variant_key(category,source)],values,source_mark(doc,revision),87)
    if steps:
        for variant in {variant_key(category,row["source_id"]) for row in steps}:
            compatible = [(values,mark) for values,mark in printed
                          if any(step["source_id"]==mark["source_id"] and step["page"]==mark["page"] for step in steps)]
            rows = progression_value(steps,variant,compatible)
            if rows:
                if category=="class" and variant=="2014-core" and not any(row["printed_features"] for row in rows):
                    anchors = {r["page"] for r in records if r["active"] and r["source_id"]=="phb" and r["page"]}
                    pages = anchors | {page+1 for page in anchors}
                    labels = printed_class_features(db,revision,pages,rows)
                    for row,(label,citation) in zip(rows,labels):
                        row["printed_features"] = label
                        row["sources"].append(citation)
                first = next(mark for item in rows for mark in item["sources"])
                mark = first | {"kind":"progression","status":"available","method":"progression_projection"}
                _offer(profiles[variant],{"progression":rows},mark,109)
    active = {key:values for key,values in profiles.items() if values and ":history:" not in key}
    rule_fields = set(CORE.get(category,()))
    preferred = max(active,default=None,key=lambda k:(
        len(rule_fields & active[k].keys()), len(active[k]),k=="2014-core",k=="srd2014", k,
    ))
    selected = edition or preferred
    if edition and edition not in profiles:
        raise Missing("No existe esa versión reglamentaria de la ficha.")
    resolved = {key:_resolve(key,values) for key,values in profiles.get(selected,{}).items()}
    for language in ("es","en"):
        if value := identity.get("name_"+language):
            annotations = [row for row in names if row["lang"]==language and row["name"]==value]
            resolved["name_"+language] = {
                "value":value,"sources":annotations,"method":"canonical_label","status":"available",
                "alternatives":[],"conflict":False,"decision":"canonical_label",
            }
    if category in CREATURE and (name := resolved.get("name_es")):
        # A detached accented initial is only joined when another registered label corroborates it.
        if joined := joined_initial(name["value"]):
            row = db.execute("""SELECT l.name,l.source_id,l.version_id FROM canonical_label l
                JOIN canonical_entity c ON l.canonical_id=c.id AND c.category=?
                WHERE l.lang='es' AND fold(l.name)=fold(?) AND l.canonical_id<>?
                ORDER BY l.version_id LIMIT 1""",(category,joined,identity["id"])).fetchone()
            if row:
                resolved["name_es"] = {**name,"value":row["name"],"sources":[*name["sources"],dict(row)],
                    "alternatives":[{"value":name["value"],"sources":name["sources"]}],"decision":"corroborated_spacing"}
    relevant = [row for row in relations if not row["ambiguous"] and (
        category not in SEPARATE_PUBLICATIONS or selected is None or any(
            variant_key(category,mark["source_id"])==selected for mark in row["sources"]
        )
    )]
    official = [row for row in relevant if row["kind"]!="progression"]
    profile_fields = {key:item["value"] for key,item in resolved.items()}
    present = set(profile_fields)
    if any(row["kind"] in ("racial_trait","racial_option") for row in official) or "trait_text" in present:
        present.add("traits")
    if any(row["kind"]=="class_feature" for row in official) or present & {"trait_text","subclass_levels"}:
        present.add("features")
    if any(row.get("feature_entries") or row.get("printed_features") for row in profile_fields.get("progression",[])):
        present.add("features")
    if any(row["kind"] in ("class","subclass","subrace") and row["target"]==identity["id"] for row in official):
        present.add("parent")
    if any(row["kind"]=="proficiency" for row in official):
        present.add("proficiencies")
    if "equipment_choices" in present:
        present.add("starting_equipment")
    if present & NARRATIVE_KEYS:
        present.add("features_or_text")
    mechanical = present-{"name_es","name_en","description_es","description_en","features_or_text"}
    # A class progression is complete only with twenty observed rows and a usable proficiency field.
    if category=="class" and "progression" in present:
        rows = profile_fields["progression"]
        if len(rows)!=20 or any(row["proficiency_state"]!="observed" for row in rows):
            present.remove("progression")
    versions = [{"id":key,"fields":len(value),"historical":":history:" in key,
                 "sources":sorted({cit["source_id"] for options in value.values() for _,_,cit in options})}
                for key,value in sorted(profiles.items()) if value]
    return {"id":identity["id"],"category":category,"scope":identity["scope"],"edition":selected,
            "preferred":preferred,"versions":versions,"fields":resolved,"sources":sources,
            "documents":[{key:doc[key] for key in ("id","source_id","physical","printed","resolution","status","name","kind")}
                         for doc in documents],"relations":official,"aliases":names,
            "relations_unresolved":sum(row["ambiguous"] for row in relations),
            "completion":{"required":sorted(rule_fields),"present":sorted(rule_fields & present),
                          "missing":sorted(rule_fields-present),"state":
                              "complete" if rule_fields and rule_fields<=present else "partial" if mechanical else
                              "description" if present & NARRATIVE_KEYS else "name_or_reference"},
            "original":compatible_docs[0]["fields"] if compatible_docs else {},
            "provenance":source_mark(compatible_docs[0],revision) if compatible_docs else None}


def editor_data(profile):
    values = {key:row["value"] for key,row in profile["fields"].items()}
    typed = {key:values[key] for key in EDITOR_KEYS if key in values}
    # The editor's controls consume translated strings, typed values and known dimensions.
    for key in ("casting_time","senses","skills","saving_throws","languages","higher_levels","speed_text"):
        if key in typed and not isinstance(typed[key],str):
            typed.pop(key)
    for key in ("ritual","concentration","verbal","somatic","material","attuned","consumed"):
        if key in typed and not isinstance(typed[key],bool):
            typed.pop(key)
    if profile["category"] in CREATURE and "challenge" in typed:
        typed["challenge"] = str(typed["challenge"])
    if "progression" in values:
        typed["progression"] = []
        for row in values["progression"]:
            structured = {key:value for key,value in row.items() if value is not None}
            structured["features"] = ", ".join(feature if isinstance(feature,str) else feature.get("name","")
                                                for feature in row.get("feature_entries",[]))
            typed["progression"].append(structured)
    fields = dict(profile["original"])
    for key in ("level","armor_class","hit_points","school","rarity","range","components","duration","casting_time"):
        if key in values:
            fields[key] = values[key]
    descriptions = {language:{"description":"\n\n".join(values["description_"+language]),"state":"pending",
                             "source":profile["fields"]["description_"+language]["sources"][0]["source_id"]}
                    for language in ("es","en") if "description_"+language in values}
    if descriptions:
        typed["translations"] = descriptions
        fields["paragraphs"] = values.get("description_es") or values.get("description_en")
    fields["studio_profile"] = typed
    return {"name_es":values.get("name_es",""),"name_en":values.get("name_en",""),"fields":fields}


class Reconciliation:
    def __init__(self,catalog):
        self.catalog = catalog

    def profiles(self, revision, identities, with_relations=True, edition=None, include_spell_access=True):
        if not identities:
            return {}
        identities = [dict(row) for row in identities]
        ids = tuple(row["id"] for row in identities)
        with self.catalog.connection() as db:
            self.catalog.revision(db,revision)
            records = historical_records(db,ids)
            letters = historical_labels(db,ids)
            candidates = documentary_records(db,ids,revision)
            steps = progression(db,ids)
            printed = documentary_progressions(db,revision) if any(steps.values()) else {}
            edges = for_entities(db,set(ids),include_spell_access=include_spell_access) if with_relations else {}
            return {row["id"]:assemble(db,revision,row,records[row["id"]],candidates[row["id"]],steps[row["id"]],
                                       edges.get(row["id"],[]),letters[row["id"]],edition,
                                       printed.get(name_key(row["name_es"] or row["name_en"]).replace(" ",""),()))
                    for row in identities}

    def sheet(self, revision, identifier, edition=None, include_spell_access=True):
        with self.catalog.connection() as db:
            identity = db.execute("SELECT * FROM canonical_entity WHERE id=?",(identifier,)).fetchone()
            if not identity:
                raise Missing("No existe la identidad solicitada.")
        return self.profiles(revision,[identity],edition=edition,include_spell_access=include_spell_access)[identifier]
