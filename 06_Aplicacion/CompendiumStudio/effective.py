"""Published identities with private, versioned working changes."""
import copy

from .catalog import unpack
from .model import Conflict, Invalid, Missing, compact, now, number
from .profiles import formula, items, measure, validate_effects


WORK_FIELDS = {
    "starting_gear":"starting_equipment",
    "work_description":"description_es",
    "proficiency":"proficiency_bonus",
}
MOVEMENT_MODES = {"walk","fly","swim","climb","burrow"}
ABSENT = object()


def recover(original, historical, current, selected=None):
    """Keep edits from both sides. A divergent edit of one field requires review."""
    changes,conflicts,details = [],[],[]

    def merge(before, proposed, value, path):
        if before==proposed:
            return value
        if all(isinstance(item,dict) or item is ABSENT for item in (before,proposed,value)) and proposed is not ABSENT:
            start,draft,latest = (item if item is not ABSENT else {} for item in (before,proposed,value))
            result = {}
            for key in sorted(start.keys() | draft.keys() | latest.keys()):
                item = merge(start.get(key,ABSENT),draft.get(key,ABSENT),latest.get(key,ABSENT),[*path,key])
                if item is not ABSENT:
                    result[key] = item
            return result
        if proposed==value:
            return value
        conflict = before!=value
        details.append({"path":path,"current":None if value is ABSENT else value,
                        "historical":None if proposed is ABSENT else proposed,"conflict":conflict})
        if conflict:
            conflicts.append(path)
            return value
        changes.append(path)
        return proposed if selected is None or tuple(path) in selected else value

    return copy.deepcopy(merge(original,historical,current,[])),changes,conflicts,details


def validate_work(data, category):
    fields = data["fields"].get("studio_profile",{})
    for key in ("starting_hp","later_hp"):
        if isinstance(fields.get(key),list):
            formula(fields[key])
    if category in ("creature","npc","summon"):
        speed = fields.get("speed")
        if isinstance(speed,dict):
            for mode,value in speed.items():
                if mode not in MOVEMENT_MODES or not isinstance(value,dict):
                    raise Invalid("Indica el tipo y la distancia de cada movimiento.")
                measure(value,("ft","m"),"movimiento")
        for key in ("actions","bonus_actions","reactions","legendary_actions"):
            for row in items(fields.get(key,[]),"las acciones"):
                if row.get("attack_bonus") is not None:
                    row["attack_bonus"] = number(row["attack_bonus"],-30,30,"El bonificador de ataque")
                validate_effects(row.get("effects",[]),[])
    if category=="subclass" and "subclass_levels" in fields:
        pairs = items(fields["subclass_levels"],"los niveles de subclase",20)
        levels = [number(row.get("level"),1,20,"El nivel de subclase") for row in pairs]
        if len(set(levels))!=len(levels):
            raise Invalid("Cada nivel de subclase debe aparecer una sola vez.")
        for row,level in zip(pairs,levels):
            row["level"] = level
            items(row.get("features",[]),"los rasgos de subclase")
        pairs.sort(key=lambda row:row["level"])


def current(db, revision, reference, edition=None, number=None):
    source = "effective_version" if number is not None else "current_effective"
    conditions = ["revision=?", "reference=?"]
    values = [revision, reference]
    if edition is not None:
        conditions.append("edition=?")
        values.append(edition)
    else:
        conditions.append("catalogue=1")
    if number is not None:
        conditions.append("version=?")
        values.append(number)
    row = db.execute(f"SELECT * FROM {source} WHERE {' AND '.join(conditions)}",values).fetchone()
    return unpack(row,"data") if row else None


def revisions(db, revision, reference, edition):
    return [dict(row) for row in db.execute("""SELECT version,previous,created FROM effective_version
        WHERE (revision,reference,edition)=(?,?,?) ORDER BY version DESC""",(revision,reference,edition))]


def catalogue_names(db, revision, scope="canonical"):
    return {row["reference"].partition(":")[2]:(row["name_es"],row["name_en"]) for row in db.execute("""
        SELECT reference,json_extract(data,'$.name_es') AS name_es,json_extract(data,'$.name_en') AS name_en
        FROM current_effective WHERE revision=? AND catalogue=1 AND reference GLOB ?
        AND json_type(data,'$.fields')='object'""",(revision,scope+":*"))}


def selection(db, revision, reference, edition, selected):
    row = current(db,revision,reference,edition)
    latest = row["version"] if row else 0
    work = {"version":latest,"history":revisions(db,revision,reference,edition) if row else [],"selected":None}
    if selected is not None:
        work["selected"] = number(selected,0,latest,"La versión guardada")
        row = current(db,revision,reference,edition,work["selected"])
    return work,row["data"] if row else None


def append(db, revision, reference, edition, catalogue, expected, data=None, restore=None):
    row = current(db,revision,reference,edition)
    actual = row["version"] if row else 0
    if type(expected) is not int or expected!=actual:
        raise Conflict("La ficha cambió desde que la abriste. Vuelve a abrirla para editar la última versión.")
    if restore is not None:
        if restore==0:
            data = {}
        elif previous := current(db,revision,reference,edition,restore):
            data = previous["data"]
        else:
            raise Missing("No existe la versión que quieres restaurar.")
    if row and row["data"]==data:
        return
    db.execute("""INSERT INTO effective_version VALUES (?,?,?,?,?,?,?,?)""",
        (revision,reference,edition,actual+1,actual or None,int(catalogue),compact(data),now()))


def overlay(profile, original, changes):
    if not changes:
        return profile
    fields = dict(profile["fields"])
    before = original["fields"]
    after = changes["fields"]
    structured = after.get("studio_profile",{})
    old_structure = before.get("studio_profile",{})
    edits = {}
    for key in old_structure.keys() | structured.keys():
        if old_structure.get(key)==structured.get(key) or key in ("translations","editorial"):
            continue
        value = structured.get(key)
        if key=="work_description":
            value = value.splitlines() if value else None
        if key=="progression" and value:
            old_rows = {row["level"]:row for row in old_structure.get("progression",[])}
            rows = []
            for row in value:
                previous = old_rows.get(row["level"],{})
                entry = dict(row)
                if entry.get("features")==previous.get("features") and entry.get("printed_features"):
                    entry.pop("features",None)
                if entry.get("proficiency")!=previous.get("proficiency"):
                    entry["proficiency_state"] = "observed" if entry.get("proficiency") is not None else "absent"
                rows.append(entry)
            value = rows
        edits[WORK_FIELDS.get(key,key)] = value
    for key in ("name_es","name_en"):
        if changes[key]!=original[key]:
            edits[key] = changes[key]
    if after.get("paragraphs")!=before.get("paragraphs") and "description_es" not in edits:
        printed = "description_es" if "description_es" in fields or "description_en" not in fields else "description_en"
        edits[printed] = after.get("paragraphs")
    for language in ("es","en"):
        previous = old_structure.get("translations",{}).get(language,{})
        translation = structured.get("translations",{}).get(language,{})
        if translation.get("description")!=previous.get("description"):
            text = translation.get("description")
            edits["description_"+language] = text.splitlines() if text else None
    if after.get("level")!=before.get("level"):
        edits["level"] = after.get("level")
    if "speed" in edits and edits["speed"]:
        fields.pop("speed_text",None)
    for key,value in edits.items():
        old = fields.get(key,{})
        if value in ("",None,[],{}):
            # Keep critical conflicts visible even if a private value is cleared.
            if old.get("status")!="blocked":
                fields.pop(key,None)
            continue
        sources = old.get("sources",[])
        alternatives = old.get("alternatives",[])
        if "value" in old:
            alternatives = [{"value":old["value"],"sources":sources},*alternatives]
        fields[key] = {"value":value,"sources":[],"alternatives":alternatives,"method":"studio_effective",
                       "original_language":next((mark["language"] for mark in sources if mark.get("language")),None),
                       "conflict":old.get("conflict",False),"status":"blocked" if old.get("status")=="blocked" else "local"}
    return {**profile,"fields":fields}
