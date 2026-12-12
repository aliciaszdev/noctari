"""Editable rule profiles and conservative projections of documentary fields."""
import math
import re
import uuid

from .model import REVISION, Invalid, folded, number, required


ABILITIES = dict(zip(("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"),
                     ("Fuerza", "Destreza", "Constitución", "Inteligencia", "Sabiduría", "Carisma")))
DAMAGE = dict(zip(
    ("acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing",
     "poison", "psychic", "radiant", "slashing", "thunder"),
    ("Ácido", "Contundente", "Frío", "Fuego", "Fuerza", "Relámpago", "Necrótico", "Perforante",
     "Veneno", "Psíquico", "Radiante", "Cortante", "Trueno"),
))
PROPERTIES = {
    "finesse": "Sutil", "heavy": "Pesada", "light": "Ligera", "versatile": "Versátil",
    "two_handed": "A dos manos", "reach": "Gran alcance", "ammunition": "Munición",
    "thrown": "Arrojadiza", "loading": "Recarga", "special": "Especial",
}
MODES = {
    "base": "Base", "alternative": "Alternativo", "extra": "Adicional",
    "conditional": "Condicional", "persistent": "Persistente", "charged": "Mediante cargas",
    "critical_only": "Solo crítico", "replacement": "Sustitución de tipo",
}
EFFECTS = {
    "damage": "Daño", "healing": "Curación", "temporary_hp": "PG temporales", "move": "Desplazamiento",
    "condition": "Estado", "summon": "Invocación", "transform": "Transformación",
    "stat": "Modificación de estadística", "resource": "Cambio de recurso",
}
SCHOOLS = dict(zip(("abjuration", "conjuration", "divination", "enchantment", "evocation",
                    "illusion", "necromancy", "transmutation"),
                   ("Abjuración", "Conjuración", "Adivinación", "Encantamiento", "Evocación",
                    "Ilusión", "Nigromancia", "Transmutación")))
CURRENCIES = {"pc": "Piezas de cobre", "pp": "Piezas de plata", "pe": "Piezas de electro",
              "po": "Piezas de oro", "ppt": "Piezas de platino"}
UNITS = {"lb": "Libras", "kg": "Kilogramos", "ft": "Pies", "m": "Metros",
         "round": "Asaltos", "minute": "Minutos", "hour": "Horas", "day": "Días"}
TRANSLATION_STATES = {
    "personal": "Personal", "machine": "Automática", "pending": "Pendiente de revisión",
    "reviewed": "Revisada", "official": "Oficial contrastada",
}
REQUIREMENT_TYPES = ("class","subclass","class_level","total_level","ability","race","creature_type",
                     "proficiency","trait","feat","pact","resource","item","condition","optional","documented")
REQUIREMENT_TARGETS = {"class":("class",),"subclass":("subclass",),"race":("race","subrace"),
                       "creature_type":("creature_type",),"proficiency":("proficiency",),
                       "trait":("class_feature","racial_trait","trait"),"feat":("feat",),"resource":("resource",),
                       "item":("equipment","weapon","armor","shield","magic_item"),"condition":("condition",),
                       "optional":("rule","rule_section")}
VERIFIED_EQUIPMENT = {
    "47d780eaf22aa78be7e0c92d74fe056d8b5a16407eaf7104a78f74f02e6cbdd3":
        {"weapon_category":"martial","weapon_kind":"melee"},
    "db12ee97049bc54164cea45a6ab9d2909fd2aa9c9893a89e71160a7317ccf806":
        {"armor_category":"medium","base_ac":14,"dexterity":"limited","dexterity_limit":2,
         "weight":{"amount":20,"unit":"lb"},"stealth_disadvantage":False},
}
VERIFIED_NAMES = {
    "02bcdb43d147476f98b879dbabc998ae9783f7926511418831aad6257dd0006d":"Anillo de escudo mental",
    "7dc1d3c659964d6a8f4006220e3c5ef5352edb4f6e28589784353fc23de88de1":"Aasimar",
    "4192c349531f775230a705e0afcf72b7b305c1f6d606537184fe7a56b6616ecf":"Ariete",
    "f8b84c53539d5325bb652fa296df2c3616df62732ef1b263c9791d4dac7fdc2b":"Ataque adicional",
    "26ffc46f9f5309fdbf93c14aada1f838f41c19bb87565046e7459627aedf54fb":"Monje",
}
VOCABULARY = {"abilities": ABILITIES, "damage": DAMAGE, "properties": PROPERTIES, "modes": MODES,
              "effects": EFFECTS, "schools": SCHOOLS, "currencies": CURRENCIES, "units": UNITS,
              "translations": TRANSLATION_STATES}

_VALUE = r"[0-9lIOo]+"
_DAMAGE = re.compile(rf"({_VALUE})[dD]({_VALUE})(?:\s*([+-])\s*({_VALUE}))?\s+([\wáéíóú]+)")
_WEIGHT = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*(lb|1b|lbs|kg)", re.I)
_GLYPHS = str.maketrans({"l": "1", "I": "1", "o": "0", "O": "0"})
_TYPE = {folded(name): key for key, name in DAMAGE.items()}
_PROPERTY = {folded(name): key for key, name in PROPERTIES.items()}


def ability_modifier(score):
    return (number(score, 1, 30, "La puntuación de característica") - 10) // 2


def choice(value, options, label):
    if not isinstance(value, str) or value not in options:
        raise Invalid(f"Selecciona {label}.")
    return value


def items(value, label, maximum=100):
    if not isinstance(value, list) or len(value) > maximum or any(not isinstance(x, dict) for x in value):
        raise Invalid(f"Revisa {label}.")
    return value


def formula(terms):
    for term in items(terms, "los términos de la fórmula", 20):
        kind = choice(term.get("kind"), ("dice", "fixed", "ability"), "el tipo de término")
        if kind == "dice":
            term["count"] = number(term.get("count"), 1, 1000, "La cantidad de dados")
            term["sides"] = number(term.get("sides"), 2, 10000, "Las caras del dado")
        elif kind == "fixed":
            term["value"] = number(term.get("value"), -10000, 10000, "El modificador fijo")
        else:
            choice(term.get("ability"), ABILITIES, "la característica del modificador")
    return terms


def measure(value, options, label):
    if not isinstance(value, dict):
        raise Invalid(f"Indica la cantidad y la unidad de {label}.")
    try:
        amount = float(value.get("amount"))
    except (ValueError, TypeError, OverflowError) as error:
        raise Invalid(f"Indica la cantidad de {label}.") from error
    if isinstance(value.get("amount"), bool) or not math.isfinite(amount) or not 0 <= amount <= 1e9:
        raise Invalid(f"La cantidad de {label} está fuera de rango.")
    value["amount"] = amount
    choice(value.get("unit"), options, f"la unidad de {label}")


def validate_effects(effects, findings):
    ids = set()
    for effect in items(effects,"los efectos"):
        identifier = effect.get("id") or uuid.uuid4().hex
        required(identifier, "el identificador del efecto", 80)
        if identifier in ids:
            raise Invalid("Hay dos componentes con el mismo identificador.")
        effect["id"] = identifier
        ids.add(identifier)
        kind = choice(effect.get("kind"), EFFECTS, "el tipo de efecto")
        mode = choice(effect.get("mode"), MODES, "cómo se aplica el efecto")
        terms = formula(effect.get("terms", []))
        if kind == "damage":
            if not effect.get("damage_type"):
                findings.append("Elige el tipo de cada componente de daño.")
            else:
                choice(effect["damage_type"], DAMAGE, "el tipo de daño")
        if kind in ("damage", "healing", "temporary_hp") and not terms:
            findings.append("Completa la fórmula de cada componente.")
        if mode in ("alternative", "replacement") and not str(effect.get("group", "")).strip():
            findings.append("Identifica el grupo de cada alternativa o sustitución.")
        if mode in ("conditional", "persistent", "charged") and not str(effect.get("condition", "")).strip():
            findings.append("Describe la condición, duración o carga que limita el componente.")
        if effect.get("critical"):
            choice(effect["critical"], ("roll_dice_twice", "unchanged", "documented"), "el tratamiento de críticos")


def validate(fields):
    """Validate edited typed values. Return workflow findings without rejecting incomplete drafts."""
    data = fields.get("studio_profile")
    if data is None:
        return []
    if not isinstance(data, dict):
        raise Invalid("Revisa el formulario de la ficha.")
    findings = []
    validate_effects(data.get("effects",[]),findings)
    for key, library, label in (("cost", CURRENCIES, "precio"), ("weight", UNITS, "peso"),
                                ("range_normal", UNITS, "alcance normal"), ("range_max", UNITS, "alcance máximo"),
                                ("duration", UNITS, "duración")):
        if key in data:
            measure(data[key], library, label)
    if data.get("weight") and data["weight"]["unit"] not in ("lb", "kg"):
        raise Invalid("Selecciona una unidad de peso.")
    for name in ("range_normal", "range_max"):
        if data.get(name) and data[name]["unit"] not in ("ft", "m"):
            raise Invalid("Selecciona una unidad de distancia.")
    if data.get("duration") and data["duration"]["unit"] not in ("round", "minute", "hour", "day"):
        raise Invalid("Selecciona una unidad de duración.")
    near, far = data.get("range_normal"), data.get("range_max")
    if near and far and near["unit"] == far["unit"] and near["amount"] > far["amount"]:
        findings.append("El alcance máximo debe ser al menos igual al alcance normal.")
    if "properties" in data:
        if not isinstance(data["properties"], list):
            raise Invalid("Selecciona las propiedades del arma.")
        data["properties"] = list(dict.fromkeys(choice(p, PROPERTIES, "una propiedad de arma")
                                                for p in data["properties"]))
        if "versatile" in data["properties"] and not any(
            e["kind"] == "damage" and e["mode"] == "alternative" for e in data.get("effects", [])
        ):
            findings.append("La propiedad versátil requiere una fórmula alternativa.")
    ability_values = data.get("abilities", {})
    if not isinstance(ability_values, dict):
        raise Invalid("Revisa las puntuaciones de característica.")
    for key, ability in ability_values.items():
        choice(key, ABILITIES, "la característica")
        if not isinstance(ability, dict):
            raise Invalid("Revisa la característica indicada.")
        score = number(ability.get("score"), 1, 30, ABILITIES[key])
        expected = ability_modifier(score)
        modifier = number(ability.get("modifier", expected), -30, 30, "El modificador")
        ability.update(score=score, modifier=modifier)
        if modifier != expected:
            findings.append(f"{ABILITIES[key]} {score} corresponde a {expected:+d}. Revisa la diferencia con {modifier:+d}.")
    levels = set()
    for row in items(data.get("progression", []), "la progresión", 20):
        level = number(row.get("level"), 1, 20, "El nivel de progresión")
        if level in levels:
            raise Invalid("Hay filas de progresión para el mismo nivel.")
        row["level"] = level
        levels.add(level)
        for key in ("proficiency", "uses", "cantrips", "spells", "pact_slots"):
            if key in row and (key != "uses" or row[key] != "unlimited"):
                row[key] = number(row[key], 0, 100, "El valor de progresión")
        for slots in items(row.get("slots", []), "los espacios de conjuro", 9):
            slots["tier"] = number(slots.get("tier"), 1, 9, "El nivel del espacio")
            slots["count"] = number(slots.get("count"), 0, 100, "La cantidad de espacios")
    for key in ("requirements", "actions", "reactions", "traits", "resistances"):
        items(data.get(key, []), f"el apartado {key}")
    for requirement in data.get("requirements",[]):
        kind = choice(requirement.get("kind"),REQUIREMENT_TYPES,"el tipo de requisito")
        choice(requirement.get("operator"),("all","any","exclude"),"la combinación de requisitos")
        if kind in ("ability","class_level","total_level"):
            maximum = 30 if kind=="ability" else 20
            if requirement.get("minimum") is None:
                findings.append("Indica el mínimo de cada requisito numérico.")
            else:
                requirement["minimum"] = number(requirement["minimum"],1,maximum,"El mínimo del requisito")
            if kind=="ability":
                if requirement.get("ability"):
                    choice(requirement["ability"],ABILITIES,"la característica del requisito")
                else:
                    findings.append("Elige la característica del requisito.")
        if kind in REQUIREMENT_TARGETS and not requirement.get("ref") and not requirement.get("value"):
            findings.append("Completa la entidad o describe el requisito que queda pendiente.")
    if "hit_dice" in data:
        formula(data["hit_dice"])
    translations = data.get("translations", {})
    if not isinstance(translations,dict):
        raise Invalid("Revisa los apartados de traducción.")
    for language, translation in translations.items():
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", language) or not isinstance(translation, dict):
            raise Invalid("Revisa el idioma de la traducción.")
        state = choice(translation.get("state"), TRANSLATION_STATES, "el estado de traducción")
        if state == "official":
            required(translation.get("source"), "la referencia de la traducción")
        aliases = translation.get("aliases", [])
        if not isinstance(aliases, list) or len(aliases) > 40 or any(
            not isinstance(alias, str) or len(alias) > 250 for alias in aliases
        ):
            raise Invalid("Revisa los nombres alternativos.")
    return list(dict.fromkeys(findings))


def approval_findings(category, fields):
    findings = validate(fields)
    profile = fields.get("studio_profile") or {}
    required_fields = {
        "weapon": ("weapon_category", "weapon_kind", "effects"),
        "armor": ("armor_category", "base_ac"), "shield": ("ac_bonus",),
        "spell": ("school",), "creature": ("abilities",),
        "class": ("hit_die", "progression"), "subclass": ("progression",),
    }
    labels = {"weapon_category": "la categoría de arma", "weapon_kind": "el tipo de arma",
              "effects": "los componentes del arma", "armor_category": "la categoría de armadura",
              "base_ac": "la CA base", "ac_bonus": "el bonificador de CA", "school": "la escuela",
              "abilities": "las seis características", "hit_die": "el dado de golpe",
              "progression": "la progresión"}
    for key in required_fields.get(category, ()):
        if profile.get(key) in (None, "", [], {}):
            findings.append(f"Completa {labels[key]} antes de aprobar.")
    if category == "spell" and fields.get("level") is None:
        findings.append("Indica el nivel del conjuro antes de aprobar.")
    if category == "creature" and profile.get("abilities") and set(profile["abilities"]) != set(ABILITIES):
        findings.append("Completa las seis características antes de aprobar.")
    if category in ("class", "subclass") and profile.get("progression") and len(profile["progression"]) != 20:
        findings.append("Revisa la progresión de los niveles 1 a 20 antes de aprobar.")
    return findings


def equipment_normalizations(fields):
    """Propose token-level normalizations only in fields with a known grammar."""
    result, changes = {}, []
    raw = fields.get("damage")
    damage = _DAMAGE.fullmatch(raw.strip()) if isinstance(raw, str) else None
    if damage and folded(damage[5]) in _TYPE:
        count, sides = (int(damage[i].translate(_GLYPHS)) for i in (1, 2))
        if 1 <= count <= 1000 and 2 <= sides <= 10000:
            terms = [{"kind": "dice", "count": count, "sides": sides}]
            if damage[4]:
                terms.append({"kind": "fixed", "value": int(damage[3]+damage[4].translate(_GLYPHS))})
            normalized = f"{count}d{sides}" + (
                f'{terms[-1]["value"]:+d}' if damage[4] else ""
            ) + f" {damage[5].lower()}"
            result["effects"] = [{"id": "documentary-damage", "kind": "damage", "mode": "base",
                                  "damage_type": _TYPE[folded(damage[5])], "terms": terms,
                                  "critical": "roll_dice_twice"}]
            if normalized != raw.strip().lower():
                changes.append({"field": "damage", "original": raw, "proposal": normalized, "confidence": "syntax"})
    raw = fields.get("weight")
    weight = _WEIGHT.fullmatch(raw.strip()) if isinstance(raw, str) else None
    if weight:
        unit = "kg" if weight[2].lower() == "kg" else "lb"
        result["weight"] = {"amount": float(weight[1].replace(",", ".")), "unit": unit}
        if weight[2] == "1b":
            changes.append({"field": "weight", "original": raw, "proposal": f"{weight[1]} lb", "confidence": "syntax"})
    price = fields.get("price")
    if isinstance(price, dict) and price.get("currency") in CURRENCIES and isinstance(price.get("amount"), (int, float)):
        result["cost"] = {"amount": price["amount"], "unit": price["currency"]}
    properties = fields.get("properties")
    if isinstance(properties, str):
        result["properties"] = [key for text in properties.split(",")
                                if (key := _PROPERTY.get(folded(text.strip())))]
    return result, changes


def from_document(document):
    fields = document["fields"]
    profile, changes = equipment_normalizations(fields) if document["category"] in (
        "equipment", "weapon", "armor", "shield", "tool"
    ) else ({}, [])
    for key in ABILITIES:
        value = fields.get(f"abilities.{key}")
        if isinstance(value, dict) and type(value.get("score")) is int and 1 <= value["score"] <= 30:
            profile.setdefault("abilities", {})[key] = value.copy()
    if document["category"] == "spell" and isinstance(fields.get("school"), str):
        school = next((key for key, name in SCHOOLS.items() if folded(name) == folded(fields["school"])), None)
        if school:
            profile["school"] = school
    if document["category"] == "spell":
        for key in ("ritual","concentration"):
            if isinstance(fields.get(key),bool):
                profile[key] = fields[key]
    if document["category"] == "creature":
        profile.update({key:fields[key] for key in ("armor_class","hit_points") if key in fields})
        if fields.get("challenge_rating") is not None:
            profile["challenge"] = str(fields["challenge_rating"])
    if document["revision_id"] == REVISION and (verified := VERIFIED_EQUIPMENT.get(document["id"])):
        profile.update(verified)
        if "weight" in verified and fields.get("weight") != "20 lb":
            changes.append({"field":"weight","original":fields["weight"],"proposal":"20 lb"})
        for item in changes:
            item["confidence"] = "page_checked"
    if document["revision_id"] == REVISION and (name := VERIFIED_NAMES.get(document["id"])):
        changes.append({"field":"name","original":document["name"],"proposal":name,"confidence":"page_checked"})
    return profile, changes


def from_catalogue(category, fields):
    profile = {}
    if category == "spell":
        school = fields.get("school")
        if isinstance(school,dict) and school.get("index") in SCHOOLS:
            profile["school"] = school["index"]
        for key in ("ritual","concentration"):
            if fields.get(key) in (0,1):
                profile[key] = bool(fields[key])
    if category == "creature":
        for key in ("armor_class","hit_points","challenge_rating"):
            if isinstance(fields.get(key),(int,float)):
                profile["challenge" if key=="challenge_rating" else key] = fields[key]
        for key in ABILITIES:
            score = fields.get(key)
            if type(score) is int and 1<=score<=30:
                # The derived modifier is saved only when a working copy is edited.
                profile.setdefault("abilities",{})[key] = {"score":score}
    return profile
