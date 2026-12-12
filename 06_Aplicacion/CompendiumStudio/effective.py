"""Published identities with private, versioned working changes."""
from .catalog import unpack
from .model import Conflict, Invalid, Missing, compact, now, number
from .profiles import items, measure, validate_effects


EDITABLE_CATEGORIES = {"creature", "class", "subclass", "weapon"}
WORK_FIELDS = {
    "starting_gear":"starting_equipment",
    "work_description":"description_es",
    "proficiency":"proficiency_bonus",
}
MOVEMENT_MODES = {"walk","fly","swim","climb","burrow"}


def validate_work(data, category):
    fields = data["fields"].get("studio_profile",{})
    if category=="creature":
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


def catalogue_names(db, revision):
    return {row["reference"].partition(":")[2]:(row["name_es"],row["name_en"]) for row in db.execute("""
        SELECT reference,json_extract(data,'$.name_es') AS name_es,json_extract(data,'$.name_en') AS name_en
        FROM current_effective WHERE revision=? AND catalogue=1 AND json_type(data,'$.fields')='object'""",(revision,))}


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
                       "conflict":old.get("conflict",False),"status":"blocked" if old.get("status")=="blocked" else "local"}
    return {**profile,"fields":fields}
