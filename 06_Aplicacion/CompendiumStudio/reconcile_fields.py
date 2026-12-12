"""Adapters for the local 2014 source formats. All conversions are reversible through provenance."""
import math
import re
import unicodedata

from .model import folded
from .profiles import ABILITIES, DAMAGE, PROPERTIES, SCHOOLS, equipment_normalizations


STRUCTURED_SOURCES = frozenset({"bits","open5e","open5e-data","magical20","foundry-331","bits-archive"})
SOURCES_SRD = STRUCTURED_SOURCES | {"srd-en","srd-es","5thsrd"}
PUNCTUATION = str.maketrans({c:" " for c in "‐‑‒–—―-.,:;()’'‘\"«»"})
COINS = dict(zip(("cp","sp","ep","gp","pp"),("pc","pp","pe","po","ppt")))
WEAPON_PROPS = {folded(text):key for key,text in PROPERTIES.items()}
WEAPON_PROPS.update({"two handed":"two_handed","two-handed":"two_handed","special":"special",
                     **{name:name for name in PROPERTIES}})
DAMAGE_NAMES = {folded(text):key for key,text in DAMAGE.items()} | {key:key for key in DAMAGE}
PLAYABLE = {"class","subclass","race","subrace","lineage","feat","background"}
GEAR = {"weapon","armor","shield","equipment","tool","vehicle","poison","magic_item"}
CREATURE = {"creature","npc","summon"}
MOVEMENTS = dict(walk="walk",caminar="walk",fly="fly",volar="fly",climb="climb",trepar="climb",
                 swim="swim",nadar="swim",burrow="burrow",excavar="burrow")
MOVEMENT_UNITS = {"feet":"ft","ft":"ft","pie":"ft","pies":"ft","m":"m","metro":"m","metros":"m"}
ROLL_GLYPHS = str.maketrans({"l":"1","I":"1","O":"0","o":"0"})
SPANISH_ATTACK = re.compile(
    r"^Ataque con (arma|conjuro) (cuerpo a cuerpo|a distancia):\s*([+\-−]\d+) a impactar,\s*"
    r"(?:alcance|distancia)\s+(\d+)\s+(pies?|m),\s*([^\.]+)\.\s*",re.I,
)
SPANISH_HIT = re.compile(r"^Impacto:\s*\d+\s*\(([^)]+)\)\s+de daño\s+([\wáéíóú]+)\b",re.I)
REFERENCE_KINDS = {"heading","fragment","reference","alias","localizer"}
ABILITY_NAMES = {folded(text):key for key,text in ABILITIES.items()} | {key:key for key in ABILITIES}
FORMULA_ADD = re.compile(r"(\d{1,4}|\d{1,3}d\d{1,4})\s*\+\s*(?:(?:your )?(\w+) modifier|"
                         r"(?:tu )?modificador de (\w+))",re.I)
CORE = {
    "class":("hit_die","proficiencies","progression","features","starting_equipment","starting_hp","later_hp"),
    "subclass":("parent","features"), "race":("size","speed","traits"),"subrace":("parent","traits"),
    "lineage":("size","speed","traits"),"background":("proficiencies","features"),"feat":("benefits",),
    "weapon":("effects","weapon_category","weapon_kind","cost","weight"),
    "armor":("base_ac","armor_category","cost","weight"),
    "shield":("ac_bonus","cost","weight"),
    "spell":("level","school","casting_time","range","components","duration","features_or_text"),
    "creature":("size","creature_type","armor_class","hit_points","abilities","speed","challenge","actions"),
    "npc":("armor_class","hit_points","abilities"),"magic_item":("rarity","attunement","features_or_text"),
    "class_feature":("features_or_text","level","parent"),"racial_trait":("features_or_text","parent"),
    "tool":("cost",),"equipment":("cost",),"vehicle":("speed",),"poison":("effects",),
    "progression":("level","parent","proficiency_bonus"),"table":("table_rows",),
}
EDITOR_KEYS = {
    "hit_die","weapon_category","weapon_kind","effects","properties","cost","weight","range_normal","range_max",
    "base_ac","ac_bonus","dexterity","dexterity_limit","strength","stealth_disadvantage","school","ritual",
    "concentration","casting_time","range_text","duration_text","verbal","somatic","material","material_text",
    "material_cost","consumed","higher_levels","save","attack","abilities","hit_dice","armor_class","hit_points",
    "challenge","xp","proficiency","legendaries","resistance_text","immunity_text","speed_text","senses",
    "speed","size","creature_type","alignment","subtype","traits","actions","reactions","bonus_actions","legendary_actions",
    "subclass_levels",
    "saving_throws","skills","languages","attuned","attack_bonus","damage_bonus","magic_ac_bonus",
    "starting_hp","later_hp","capacity","crew","passengers","cargo_capacity","application","gear_category",
    "proficiency_bonus","ability_bonuses","benefits","personality","ideals","bonds","flaws","variant_names",
    "variant_features","condition","table_fields","printed_columns","feature_specific","unit","effect",
}


def typed_formula(value):
    if not isinstance(value,str) or not (match := FORMULA_ADD.fullmatch(value.strip().rstrip("."))):
        return value
    ability = ABILITY_NAMES.get(folded(match[2] or match[3]))
    if not ability:
        return value
    first = match[1].lower().split("d")
    base = ({"kind":"fixed","value":int(first[0])} if len(first)==1 else
            {"kind":"dice","count":int(first[0]),"sides":int(first[1])})
    return [base,{"kind":"ability","ability":ability}]


def name_key(value):
    """Alias key for lookup. Keep plus signs so numbered magic configurations stay distinct."""
    normalized = unicodedata.normalize("NFKC",str(value or "")).translate(PUNCTUATION)
    return " ".join(folded(normalized).split())


def joined_initial(value):
    match = re.fullmatch(r"([ÁÉÍÓÚÜÑ]) ([A-ZÁÉÍÓÚÜÑ])([a-záéíóúüñ]+(?: .+)?)",value or "")
    return match[1]+match[2].lower()+match[3] if match else None


def value_key(value):
    if isinstance(value,dict):
        return str(value.get("index") or value.get("key") or value.get("name") or "").removeprefix("srd_")
    return str(value or "")


def label(value):
    if isinstance(value,dict):
        return value.get("name") or value.get("display_name") or value.get("text") or ""
    return value if isinstance(value,str) else ""


def numeric(value):
    if isinstance(value,bool) or not isinstance(value,(int,float,str)):
        return None
    try:
        num = float(str(value).replace(",","."))
    except (ValueError,OverflowError):
        return None
    return num if math.isfinite(num) else None


def bounded_integer(value, lo, hi):
    n = numeric(value)
    return int(n) if n is not None and n.is_integer() and lo<=n<=hi else None


def measure(value, unit):
    n = numeric(value)
    return {"amount":n,"unit":unit} if n is not None and n>=0 and unit else None


def dice(value):
    if not isinstance(value,str):
        return None
    parts = re.fullmatch(r"\s*(\d{0,3})[dD](\d{1,5})(?:\s*([+-])\s*(\d{1,4}))?\s*",value)
    if not parts:
        return None
    count,sides = int(parts[1] or "1"),int(parts[2])
    if count<1 or not 2<=sides<=10000:
        return None
    terms = [{"kind":"dice","count":count,"sides":sides}]
    if parts[3]:
        terms.append({"kind":"fixed","value":int(parts[3]+parts[4])})
    return terms


def documented_roll(value):
    if not isinstance(value,str):
        return None
    return dice(value.translate(ROLL_GLYPHS))


def text_lines(value):
    if isinstance(value,str):
        return [line.strip() for line in value.split("\n") if line.strip()]
    if isinstance(value,list) and all(isinstance(item,str) for item in value):
        return [item.strip() for item in value if item.strip()]
    return []


def names(value):
    if isinstance(value,list):
        return [label(item) for item in value if label(item)]
    return text_lines(value)


def damage_effect(roll, damage_type, mode="base"):
    terms = dice(roll)
    kind = DAMAGE_NAMES.get(folded(value_key(damage_type)))
    if not terms or not kind:
        return None
    effect = {"id":f"{mode}-damage","kind":"damage","mode":mode,"terms":terms,"damage_type":kind}
    if mode=="alternative":
        effect["group"] = "grip"
    return effect


def table_measure(value, units):
    if not isinstance(value,str):
        return None
    parts = re.fullmatch(r"\s*(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s+([a-z]+)\.?\s*",value)
    if parts:
        return measure(parts[1].replace(",",""),units.get(parts[2]))
    return None


def adapt_gear(data, source, category):
    native_weapon = data.get("weapon")
    native_armor = data.get("armor")
    weapon = native_weapon if isinstance(native_weapon,dict) else data
    armor = native_armor if isinstance(native_armor,dict) else data
    result,_ = equipment_normalizations(data) if source=="document" else ({},[])
    cost = data.get("cost")
    if isinstance(cost,dict):
        result["cost"] = measure(cost.get("quantity"),COINS.get(cost.get("unit")))
    elif source in {"open5e","open5e-data"} and data.get("cost_currency") in COINS:
        result["cost"] = measure(cost,COINS[data["cost_currency"]])
    weight = data.get("weight")
    if source in {"bits","magical20"} and not isinstance(weight,str):
        result["weight"] = measure(weight,"lb")
    if data.get("weight_unit") in ("kg","lb"):
        result["weight"] = measure(weight,data["weight_unit"])
    if source=="5thsrd" and isinstance(table := data.get("table_fields"),dict):
        for column,field,units in (
            ("Cost","cost",COINS),("Weight","weight",{"lb":"lb"}),
            ("Speed","speed",{"ft":"ft","mph":"mph"}),("Carrying Capacity","capacity",{"lb":"lb"}),
        ):
            if not result.get(field) and (value := table_measure(table.get(column),units)):
                result[field] = value
    if category=="weapon":
        kind = folded(data.get("weapon_range"))
        tier = folded(data.get("weapon_category"))
        if tier in ("martial","simple"):
            result["weapon_category"] = tier
        elif weapon.get("is_martial") is True or weapon.get("is_simple") is True:
            result["weapon_category"] = "martial" if weapon.get("is_martial") is True else "simple"
        if kind in ("melee","ranged"):
            result["weapon_kind"] = kind
        props = []
        for prop in weapon.get("properties") or []:
            if isinstance(prop,dict) and isinstance(prop.get("property"),dict):
                prop = prop["property"]
            if key := WEAPON_PROPS.get(folded(value_key(prop))):
                props.append(key)
        if props:
            result["properties"] = sorted(set(props))
        raw = data.get("damage")
        raw = raw if isinstance(raw,dict) else weapon
        if effect := damage_effect(raw.get("damage_dice"),raw.get("damage_type")):
            result["effects"] = [effect]
            alt = data.get("two_handed_damage")
            if isinstance(alt,dict) and (alternate := damage_effect(alt.get("damage_dice"),alt.get("damage_type"),"alternative")):
                result["effects"].append(alternate)
        distance = data.get("range")
        thrown = data.get("throw_range")
        if isinstance(distance,dict) and kind=="ranged":
            result.update(range_normal=measure(distance.get("normal"),"ft"),range_max=measure(distance.get("long"),"ft"))
        elif isinstance(thrown,dict):
            result.update(range_normal=measure(thrown.get("normal"),"ft"),range_max=measure(thrown.get("long"),"ft"))
        elif weapon.get("distance_unit") in ("feet","ft","meters","m") and numeric(weapon.get("range")):
            unit = "m" if weapon["distance_unit"] in ("meters","m") else "ft"
            result.update(range_normal=measure(weapon.get("range"),unit),range_max=measure(weapon.get("long_range"),unit))
    if category in ("armor","shield"):
        armor_category = folded(value_key(data.get("armor_category") or armor.get("category")))
        if armor_category in ("light","medium","heavy"):
            result["armor_category"] = armor_category
        ac = armor.get("armor_class")
        ac = ac if isinstance(ac,dict) else {}
        base = bounded_integer(ac.get("base",armor.get("ac_base")),0,100)
        if source=="document":
            observed = data.get("armor_class")
            if category=="shield":
                base = bounded_integer(observed,0,100)
            elif isinstance(observed,str):
                match = re.fullmatch(r"\s*(\d+)(?:\s*\+\s*modificador\s+por\s+Des(?:\s*\(máx\.\s*(\d+)\))?)?\s*",observed)
                if match:
                    base = int(match[1])
                    result["dexterity"] = "limited" if match[2] else "full" if "+" in observed else "none"
                    if match[2]:
                        result["dexterity_limit"] = int(match[2])
        if category=="shield":
            result["ac_bonus"] = base
        else:
            result["base_ac"] = base
            dex = ac.get("dex_bonus",armor.get("ac_add_dexmod"))
            cap = bounded_integer(ac.get("max_bonus",armor.get("ac_cap_dexmod")),-10,30)
            minimum = bounded_integer(data.get("str_minimum",armor.get("strength_score_required")),1,30)
            disadvantage = data.get("stealth_disadvantage",armor.get("grants_stealth_disadvantage"))
            if isinstance(dex,bool):
                result["dexterity"] = "limited" if dex and cap is not None else "full" if dex else "none"
            if cap is not None:
                result["dexterity_limit"] = cap
            if minimum is not None:
                result["strength"] = minimum
            if isinstance(disadvantage,bool):
                result["stealth_disadvantage"] = disadvantage
    if category=="magic_item":
        rarity = data.get("rarity_es") or data.get("rarity")
        result["rarity"] = label(rarity)
        attuned = data.get("requires_attunement")
        if isinstance(attuned,bool):
            result["attunement"] = attuned
            result["attuned"] = attuned
        result["attunement_detail"] = label(data.get("attunement_detail") or data.get("attunement"))
    return result


def adapt_spell(data):
    school = folded(value_key(data.get("school")))
    result = {
        "level":bounded_integer(data.get("level"),0,9),
        "school": next((key for key,name in SCHOOLS.items() if school in (key,folded(name))),None),
        "casting_time":data.get("casting_time"),"range":data.get("range_text") or data.get("range"),
        "components":data.get("components"),"duration":data.get("duration"),
        "ritual":data.get("ritual"),"concentration":data.get("concentration"),
        "material_text":label(data.get("material") or data.get("material_specified")),
        "consumed":data.get("material_consumed"),"higher_levels":text_lines(data.get("higher_level") or data.get("higher_levels")),
        "area":data.get("area_of_effect"),"classes":names(data.get("classes")),
        "target_count":data.get("target_count"),"area_shape":data.get("shape_type"),"area_size":data.get("shape_size"),
        "attack":data.get("attack_type"),"spell_saves":data.get("dc") or data.get("saving_throw_ability"),
    }
    for key in ("verbal","somatic","material"):
        if isinstance(data.get(key),bool):
            result[key] = data[key]
        elif isinstance(result["components"],list) and result["components"]:
            result[key] = key[0].upper() in result["components"]
    damage = data.get("damage")
    if isinstance(damage,dict):
        scaling = damage.get("damage_at_slot_level") or damage.get("damage_at_character_level")
        raw = scaling.get(str(result["level"])) if isinstance(scaling,dict) else None
        effect = damage_effect(raw,damage.get("damage_type"))
        if effect:
            result["effects"] = [effect]
        if isinstance(scaling,dict):
            result["damage_scaling"] = {level:terms for level,roll in scaling.items() if (terms:=dice(roll))}
    elif data.get("damage_roll") and isinstance(data.get("damage_types"),list) and len(data["damage_types"])==1:
        if effect := damage_effect(data.get("damage_roll"),data["damage_types"][0]):
            result["effects"] = [effect]
    healing = data.get("heal_at_slot_level")
    if isinstance(healing,dict):
        result["healing_scaling"] = {level:terms for level,roll in healing.items() if (terms:=dice(roll))}
        if terms := result["healing_scaling"].get(str(result["level"])):
            result["effects"] = [{"id":"base-healing","kind":"healing","mode":"base","terms":terms}]
    return result


def movement(value):
    if isinstance(value,dict):
        source = [(MOVEMENTS.get(key),part) for key,part in value.items()]
    elif isinstance(value,str):
        source = [(None,part.strip()) for part in value.split(",")]
    else:
        return None
    result = {}
    hover = False
    for mode,part in source:
        if part is True:
            hover = True
            continue
        if isinstance(part,(int,float)) and mode:
            amount = measure(part,"ft")
        else:
            match = re.fullmatch(r"(?:(\w+)\s+)?(\d+(?:[.,]\d+)?|\d+\s+O)\s+(\w+)\.?(?:\s*\(([^)]+)\))?",
                                 str(part).strip(),re.I)
            if not match:
                # The qualifier of a flying mode is sometimes given after a comma.
                if part in ("planeo","hover","(planeo)","(hover)"):
                    hover = True
                    continue
                return None
            word = MOVEMENTS.get(match[1].casefold()) if match[1] else None
            if match[1] and not word:
                return None
            mode = mode or word or "walk"
            quantity = re.sub(r"\s+O$","0",match[2])
            amount = measure(quantity,MOVEMENT_UNITS.get(match[3].casefold()))
            if amount and match[4]:
                amount["condition"] = match[4]
        if not amount or mode in result:
            return None
        result[mode] = amount
    if hover and "fly" in result:
        result["fly"].setdefault("condition","planeo")
    elif hover:
        return None
    return result or None


def creature_actions(rows):
    if not isinstance(rows,list):
        return rows
    result = []
    for row in rows:
        if not isinstance(row,dict):
            continue
        text = row.get("text") or row.get("desc")
        observed = {}
        if isinstance(text,str) and (attack := SPANISH_ATTACK.match(text)):
            observed = {"attack_type":"melee" if attack[2].casefold()=="cuerpo a cuerpo" else "ranged",
                        "attack_bonus":int(attack[3].replace("−","-")),"reach":attack[4]+" "+attack[5],
                        "range_limit":measure(attack[4],MOVEMENT_UNITS[attack[5].casefold()]),"targets":attack[6]}
            hit = SPANISH_HIT.match(text[attack.end():])
            if hit and (effect := damage_effect(hit[1].translate(ROLL_GLYPHS),hit[2])):
                observed["effects"] = [effect]
                start = attack.end()+hit.start(1)
                end = attack.end()+hit.end(1)
                observed["text"] = text[:start]+hit[1].translate(ROLL_GLYPHS)+text[end:]
        result.append(row | observed)
    return result


def creature_traits(rows, has_actions):
    if not isinstance(rows,list) or not has_actions:
        return rows
    result = []
    for row in rows:
        if isinstance(row,dict) and isinstance(text := row.get("text"),str):
            ending = re.search(r"[.!?]\s+([\w\s]+)$",text)
            if ending and re.sub(r"\s+","",ending[1]).casefold() in ("acciones","acclones"):
                row = row | {"text":text[:ending.start(1)].rstrip()}
        result.append(row)
    return result


def adapt_creature(data):
    abilities = {}
    for key in ABILITIES:
        observed = data.get("abilities."+key,data.get(key,data.get("ability_score_"+key)))
        score = observed.get("score") if isinstance(observed,dict) else observed
        if (number:=bounded_integer(score,1,30)) is not None:
            abilities[key] = {"score":number}
            if isinstance(observed,dict) and bounded_integer(observed.get("modifier"),-30,30) is not None:
                abilities[key]["modifier"] = observed["modifier"]
    armor = data.get("armor_class")
    if isinstance(armor,list) and armor and isinstance(armor[0],dict):
        armor = armor[0].get("value")
    size = label(data.get("size"))
    creature_type = label(data.get("type"))
    speed = data.get("speed") or data.get("speed_text") or {
        key:data[key] for key in ("walk","fly","climb","swim","burrow") if key in data}
    structured = movement(speed)
    subtype = label(data.get("subtype"))
    if size and (match := re.fullmatch(r"(.+?)\s+"+re.escape(size)+r"(?:\s+\(([^)]+)\))?",creature_type,re.I)):
        creature_type,subtype = match[1],subtype or match[2]
    result = {
        "size":size,"creature_type":creature_type,"subtype":subtype,"alignment":label(data.get("alignment")),
        "armor_class":bounded_integer(armor,0,1000),"hit_points":bounded_integer(data.get("hit_points"),0,10000),
        "hit_dice":documented_roll(data.get("hit_points_roll") or data.get("hit_dice")),"abilities":abilities,
        "challenge":numeric(data.get("challenge_rating")),"xp":data.get("xp"),"proficiency":data.get("proficiency_bonus"),
        "speed":structured or speed,
        "senses":data.get("senses_text") or data.get("senses"),"languages":data.get("languages"),
        "skills":data.get("skills_text") or data.get("proficiencies"),"saving_throws":data.get("saving_throws_text"),
        "resistances":data.get("damage_resistances") or data.get("damage_resistances_text"),
        "immunities":data.get("damage_immunities") or data.get("damage_immunities_text"),
        "vulnerabilities":data.get("damage_vulnerabilities") or data.get("damage_vulnerabilities_text"),
        "conditions":data.get("condition_immunities") or data.get("condition_immunities_text"),
        "traits":creature_traits(data.get("special_abilities") or data.get("traits"),bool(data.get("actions"))),
        "actions":creature_actions(data.get("actions")),
        "reactions":creature_actions(data.get("reactions")),"bonus_actions":creature_actions(data.get("bonus_actions")),
        "legendary_actions":creature_actions(data.get("legendary_actions")),
        "spellcasting":data.get("spellcasting"),
        "lair":data.get("lair_actions"),"regional_effects":data.get("regional_effects"),
    }
    return result


def adapt_playable(data, category):
    hit_points = data.get("hit_points") if isinstance(data.get("hit_points"),dict) else {}
    die = dice(data.get("hit_dice") or hit_points.get("hit_dice"))
    return {
        "hit_die":bounded_integer(data.get("hit_die"),2,10000) or (die[0]["sides"] if die else None),
        "starting_hp":typed_formula(hit_points.get("hit_points_at_1st_level")),
        "later_hp":typed_formula(hit_points.get("hit_points_at_higher_levels")),
        "proficiencies":names(data.get("proficiencies") or data.get("starting_proficiencies")),
        "proficiency_choices":data.get("proficiency_choices"),
        "saving_throws":names(data.get("saving_throws")),
        "starting_equipment":data.get("starting_equipment") or data.get("equipment") or data.get("equip"),
        "equipment_choices":data.get("starting_equipment_options"),
        "multiclass":data.get("multi_classing"),"primary_abilities":names(data.get("primary_abilities")),
        "caster":data.get("caster_type"),
        "spellcasting":data.get("spellcasting"),
        "parent":data.get("class") or data.get("race") or data.get("parent_entity") or
                  data.get("subclass_of") or data.get("subspecies_of"),
        "level":bounded_integer(data.get("level"),1,20),
        "traits":names(data.get("traits") or data.get("racial_traits")),
        "size":data.get("size") or data.get("size_description"),
        "speed":data.get("speed") or data.get("walk"),
        "creature_type":data.get("creature_type"),"ability_bonuses":data.get("ability_bonuses"),
        "languages":names(data.get("languages")) or label(data.get("languages")),
        "language_choices":data.get("language_options"),
        "skills":data.get("skills"),"tools":data.get("tools"),
        "requirements":data.get("prerequisites") or data.get("prerequisite"),
        "features":data.get("features") or data.get("feature") or data.get("feature_headings"),
        "benefits":data.get("benefits"),"personality":data.get("personality_traits"),
        "variant_names":data.get("variant_names"),"variant_features":data.get("variant_features"),
        "ideals":data.get("ideals"),"bonds":data.get("bonds"),"flaws":data.get("flaws"),
    }


def project(category, data, source, language, kind):
    if kind in REFERENCE_KINDS:
        return {}
    if isinstance(data.get("snapshot_fields"),dict):
        data = data | data["snapshot_fields"]
    description = []
    description_method = None
    for key in ("paragraphs","desc","description","local_excerpt","size_description"):
        if description := text_lines(data.get(key)):
            description_method = key
            break
    fields = {}
    if description and language in ("es","en"):
        fields["description_"+language] = description
    if category in GEAR:
        fields.update(adapt_gear(data,source,category))
        for key in ("speed","capacity","crew","passengers","cargo_capacity","application"):
            if data.get(key) is not None:
                fields[key] = data[key]
        fields["gear_category"] = label(data.get("gear_category") or data.get("vehicle_category") or data.get("tool_category"))
    elif category=="spell":
        fields.update(adapt_spell(data))
    elif category in CREATURE:
        fields.update(adapt_creature(data))
    elif category in PLAYABLE:
        fields.update(adapt_playable(data,category))
    else:
        for key in ("level","parent","parent_entity","requirements","prerequisites","feature_specific",
                    "table_fields","printed_columns","armor_class","dice","die","resources","duration",
                    "proficiency_bonus","effect","spellcasting","unit","condition","table_rows"):
            if key in data:
                fields[key] = data[key]
        if category=="progression":
            owner = data.get("subclass") or data.get("class")
            if isinstance(owner,dict) and owner.get("index"):
                fields["parent"] = owner
            if (bonus := bounded_integer(data.get("prof_bonus"),2,6)) is not None:
                fields["proficiency_bonus"] = bonus
            if isinstance(data.get("features"),list):
                fields["features"] = data["features"]
            if isinstance(data.get("class_specific"),dict):
                fields["resources"] = data["class_specific"]
    if description_method=="local_excerpt" and language in ("es","en"):
        fields["_excerpt"] = "description_"+language
    return {key:value for key,value in fields.items() if value not in (None,"",[],{})}
