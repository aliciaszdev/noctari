"""Group equivalent edges without discarding versions, context or provenance."""
import re
from collections import defaultdict

from .reconcile_fields import GEAR


DISPLAYS = {
    "equipment_category":"Categorías", "property":"Propiedades", "proficiency":"Competencias",
    "saving_throw":"Tiradas de salvación", "equipment":"Equipo", "subclass":"Subclases",
    "class":"Clase", "class_feature":"Rasgos", "racial_trait":"Rasgos raciales",
    "racial_option":"Opciones raciales", "subrace":"Subrazas", "spell_access":"Acceso a conjuros",
    "progression":"Progresión", "requires":"Requisitos", "language":"Idiomas", "variant":"Variantes oficiales",
    "other":"Referencias", "school":"Escuela de magia", "damage_type":"Tipos de daño",
}


def kind_context(row):
    kind, path = row["kind"],row["field_path"]
    origin,target = row["origin"],row["target"]
    origin_category,target_category = origin.split(":",1)[0],target.split(":",1)[0]
    context = ""
    if "multi_classing" in path:
        context = "multiclass"
    elif "proficiency_choices" in path or "starting_equipment_options" in path:
        match = re.search(r"(proficiency_choices|starting_equipment_options)(?:\[(\d+)\])?",path)
        context = match[1]+(":"+match[2] if match[2] else "")
    elif "prerequisite" in path:
        context = path
    elif "spellcasting" in path or "always_prepared" in path or "expanded" in path:
        context = re.sub(r"\[\d+\]","[]",path)
    if (
        (origin_category in GEAR and target_category=="equipment_category" and
         kind in ("equipment_category","equipment_categories")) or
        (origin_category=="equipment_category" and target_category in GEAR and kind in ("equipment","items"))
    ):
        if origin_category=="equipment_category":
            origin,target = target,origin
        return "equipment_category",origin,target,context
    if origin_category=="weapon" and target_category=="weapon_property" and kind in ("properties","weapon_property"):
        return "property",origin,target,context
    if {origin_category,target_category}=={"class","subclass"} and kind in ("class","subclasses","subclass_of","parent"):
        if origin_category=="subclass":
            origin,target = target,origin
        return "subclass",origin,target,context
    if origin_category=="class_feature" and target_category in ("class","subclass") and kind in ("class","subclass","parent"):
        return "class_feature",target,origin,context
    if origin_category in ("race","subrace") and target_category=="racial_trait" and kind in ("trait","traits"):
        return "racial_trait",origin,target,context
    if origin_category=="racial_trait" and target_category in ("race","subrace") and kind in ("parent","races","subraces","variant_of"):
        return ("racial_option" if kind=="variant_of" else "racial_trait"),target,origin,context
    if origin_category=="subrace" and target_category=="race" and kind in ("race","parent","subspecies_of"):
        return "subrace",target,origin,context
    if origin_category=="race" and target_category=="subrace" and kind in ("subraces","subspecies"):
        return "subrace",origin,target,context
    if kind in ("variant_of","variants") and origin_category==target_category:
        if kind=="variant_of":
            origin,target = target,origin
        return "variant",origin,target,context
    if (origin_category=="spell" and kind in ("classes","subclasses") and target_category in ("class","subclass")):
        return "spell_access",target,origin,context or "list"
    if target_category=="spell" and kind in ("spell","spells","spell_access"):
        return "spell_access",origin,target,context or "documented_access"
    if kind in ("proficiencies","proficiency") or target_category=="proficiency" and context.startswith("proficiency_choices"):
        return "proficiency",origin,target,context
    if kind=="saving_throws":
        return "saving_throw",origin,target,context
    if kind in ("starting_equipment","equipment") or context.startswith("starting_equipment_options"):
        return "equipment",origin,target,context
    if kind=="languages":
        return "language",origin,target,context
    if origin_category=="progression":
        return "progression",target,origin,context
    if kind in ("school","damage_type","requires"):
        return kind,origin,target,context
    return "other",origin,target,path


def raw_links(db, ids, include_spell_access=True):
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    access = "" if include_spell_access else """
        AND NOT ((x.origin_id LIKE 'spell:%' AND x.kind IN ('classes','subclasses'))
          OR (x.target_id LIKE 'spell:%' AND x.kind IN ('spell','spells','spell_access')))"""
    return [dict(row) for row in db.execute(f"""SELECT x.origin_id AS origin,x.target_id AS target,x.kind,x.field_path,
        x.target_needs_context,v.source_id,v.digest,v.page,v.page_printed,x.version_id,
        json_extract(v.payload,'$.level') AS level,json_extract(v.payload,'$.subclass.index') AS subclass
        FROM canonical_relation x JOIN entity_version v ON v.id=x.version_id AND v.active
        JOIN source s ON s.id=v.source_id AND s.edition='2014'
        WHERE (x.origin_id IN ({placeholders}) OR x.target_id IN ({placeholders})){access}""",(*ids,*ids))]


def consolidate(rows):
    groups = {}
    for row in rows:
        kind,origin,target,context = kind_context(row)
        level = row["level"] if kind in ("class_feature","racial_trait","spell_access","requires") else None
        if kind=="class_feature" and row["subclass"] and origin.startswith("class:"):
            # A class locator on a subclass feature is context and gives no class-wide acquisition.
            continue
        key = (kind,origin,target,context,level,bool(row["target_needs_context"]))
        group = groups.setdefault(key,{"kind":kind,"origin":origin,"target":target,"context":context,
                                      "level":level,"ambiguous":key[-1],"sources":[]})
        mark = {field:row[field] for field in ("version_id","source_id","digest","page","page_printed","field_path")}
        if mark not in group["sources"]:
            group["sources"].append(mark)
    return sorted(groups.values(),key=lambda g:(g["kind"],g["level"] or 0,g["origin"],g["target"],g["context"]))


def labels_for(db, ids):
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    return {row["id"]:dict(row) for row in db.execute(
        f"SELECT id,name_es,name_en,category FROM canonical_entity WHERE id IN ({marks})",tuple(sorted(ids)))}


def for_entities(db, ids, rows=None, include_spell_access=True):
    original = raw_links(db,ids,include_spell_access) if rows is None else rows
    groups = consolidate(original)
    labels = labels_for(db,{identifier for g in groups for identifier in (g["origin"],g["target"])})
    result = defaultdict(list)
    for group in groups:
        if group["origin"]==group["target"]:
            continue
        for root,other in ((group["origin"],group["target"]),(group["target"],group["origin"])):
            if root not in ids:
                continue
            name = labels.get(other,{})
            row = {**group,"other":other,"name":name.get("name_es") or name.get("name_en"),
                   "name_es":name.get("name_es"),"name_en":name.get("name_en"),
                   "language":"es" if name.get("name_es") else "en" if name.get("name_en") else None,
                   "category":name.get("category") or other.partition(":")[0]}
            result[root].append(row)
    return result
