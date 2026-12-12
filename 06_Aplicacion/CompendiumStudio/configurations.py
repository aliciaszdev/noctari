"""Read official configurations from their recorded families and stable base-item keys."""
import json
import re
from collections import defaultdict
from functools import lru_cache

from .inheritance import display_changes
from .model import REVISION, Invalid, Missing
from .reconcile_fields import name_key, text_lines, value_key


BONUS_RULES = {
    "weapon":{"family":"magic_item:weapon","eligible":None,"modifiers":("attack_bonus","damage_bonus")},
    "armor":{"family":"magic_item:armor","eligible":{"light","medium","heavy"},"modifiers":("magic_ac_bonus",)},
    "shield":{"eligible":None,"modifiers":("magic_ac_bonus",)},
}


def _marks(row):
    return {key:row[key] for key in ("source_id","version_id","digest","page")}


def _bonus(rule, value):
    return dict.fromkeys(rule["modifiers"],value)


class Configurations:
    def __init__(self,catalog):
        self.catalog = catalog

    @lru_cache(maxsize=4)
    def index(self, revision, fingerprint):
        families = defaultdict(list)
        explicit = defaultdict(list)
        by_source_key = {}
        with self.catalog.connection() as db:
            for row in db.execute("""SELECT r.canonical_id,v.external_id,v.payload,c.category FROM canonical_record r
                JOIN entity_version v ON v.id=r.version_id AND v.active JOIN source s ON s.id=v.source_id AND s.edition='2014'
                JOIN entity c ON c.id=v.entity_id WHERE v.source_id='open5e' AND c.category IN ('weapon','armor','shield')"""):
                data = json.loads(row["payload"])
                if key := data.get("key"):
                    by_source_key.setdefault((row["category"],key),set()).add(row["canonical_id"])
            for row in db.execute("""SELECT a.*,r.canonical_id,v.source_id,v.digest,v.page,v.payload,s.language
                FROM identity_configuration a JOIN canonical_record r USING(version_id)
                JOIN entity_version v ON v.id=r.version_id AND v.active JOIN source s ON s.id=v.source_id AND s.edition='2014'
                ORDER BY a.family_id,a.parameter_key,v.source_id,a.version_id"""):
                parameters = json.loads(row["parameters"])
                data = json.loads(row["payload"])
                if not isinstance(parameters,dict):
                    continue
                option = {"id":"config:"+row["base_item_id"]+"/"+row["family_id"]+"/"+row["parameter_key"],
                          "family":row["family_id"],"base":row["base_item_id"],"kind":"published_configuration",
                          "parameters":parameters,"published_identity":row["canonical_id"],"modifiers":{},
                          "description":text_lines(data.get("desc")),"lang":row["language"],
                          "rarity":value_key(data.get("rarity")),"attunement":data.get("requires_attunement")}
                explicit[row["base_item_id"]].append((option,_marks(row)))
            for row in db.execute("""SELECT r.canonical_id,v.source_id,r.version_id,v.digest,v.page,v.payload
                FROM canonical_record r JOIN entity_version v ON v.id=r.version_id AND v.active
                JOIN source s ON s.id=v.source_id AND s.edition='2014'
                WHERE v.source_id='open5e' AND v.entity_id LIKE 'magic_item:%'"""):
                data = json.loads(row["payload"])
                for category in ("weapon","armor"):
                    nested = data.get(category)
                    if not isinstance(nested,dict) or not (key:=nested.get("key")):
                        continue
                    match = re.fullmatch(re.escape(key)+r"-([123])",str(data.get("key") or ""))
                    bases = by_source_key.get((category,key),set())
                    if not match or len(bases)!=1:
                        continue
                    base = next(iter(bases))
                    value = int(match[1])
                    rule = BONUS_RULES[category]
                    option = {"id":f"config:{base}/bonus/{value}","family":rule["family"],"base":base,
                              "kind":"published_configuration","parameters":{"bonus":value},
                              "published_identity":row["canonical_id"],"modifiers":_bonus(rule,value),
                              "description":text_lines(data.get("desc")),"lang":"en",
                              "rarity":value_key(data.get("rarity")), "attunement":data.get("requires_attunement")}
                    explicit[base].append((option,_marks(row)))
            for category,rule in BONUS_RULES.items():
                family = rule.get("family")
                if not family:
                    continue
                parent = db.execute("""SELECT v.payload FROM canonical_record r
                    JOIN entity_version v ON v.id=r.version_id AND v.active JOIN source s ON s.id=v.source_id
                    WHERE r.canonical_id=? AND v.source_id='bits' AND s.edition='2014'""",(family,)).fetchone()
                if parent is None:
                    continue
                available = {entry.get("index") for entry in json.loads(parent[0]).get("variants",[]) if isinstance(entry,dict)}
                for row in db.execute("""SELECT v.source_id,v.id AS version_id,v.digest,v.page,
                    v.payload,r.canonical_id FROM entity_version v JOIN canonical_record r ON r.version_id=v.id
                    JOIN source s ON s.id=v.source_id AND s.edition='2014'
                    WHERE v.active AND v.source_id='bits' AND v.entity_id IN (?,?,?)""",
                                      tuple(f"magic_item:{category}-{bonus}" for bonus in (1,2,3))):
                    data = json.loads(row["payload"])
                    match = re.fullmatch(rf"{category}-([123])",str(data.get("index") or ""))
                    if not match or data["index"] not in available or data.get("variant") is not True:
                        continue
                    bonus = int(match[1])
                    families[category].append({"family":family,"kind":"derived_rule","parameters":{"bonus":bonus},
                        "published_identity":row["canonical_id"],"rarity":value_key(data.get("rarity")),
                        "description":text_lines(data.get("desc")),"lang":"en",
                        "modifiers":_bonus(rule,bonus),"sources":[_marks(row)]})
            # The shield family is indexed as documentary evidence and remains a proposal.
            if revision==REVISION:
                for row in db.execute("""SELECT id,source_id,physical,printed,digest,status,canonical_id,fields
                    FROM pdf_review_candidate_page WHERE revision_id=? AND category='magic_item' AND source_id='dmg'
                    AND kind='entity' AND status<>'blocked'""",(revision,)):
                    fields = json.loads(row["fields"])
                    if (not re.fullmatch(r"escudo\s+\+1\s*,?\s*\+2\s+o\s+\+3",name_key(fields.get("name"))) or
                            not any("bonificador a la ca" in name_key(text) for text in fields.get("paragraphs",[]))):
                        continue
                    mark = {"candidate_id":row["id"],"source_id":row["source_id"],"page":row["physical"],
                            "printed":row["printed"],"revision":revision,"digest":row["digest"],"status":row["status"]}
                    for bonus in (1,2,3):
                        families["shield"].append({"family":row["canonical_id"],"kind":"documentary_configuration",
                            "parameters":{"bonus":bonus},"attunement":fields.get("attunement"),
                            "description":text_lines(fields.get("paragraphs")),"lang":"es",
                            "modifiers":_bonus(BONUS_RULES["shield"],bonus),"sources":[mark]})
        return families,explicit

    def options(self, revision, profile, data):
        identifier,category = profile["id"],profile["category"]
        stat = self.catalog.path.stat()
        families,explicit = self.index(revision,(stat.st_mtime_ns,stat.st_size))
        value = lambda key:profile["fields"].get(key,{}).get("value")
        base_name = data["name_es"] or data["name_en"]
        rule = BONUS_RULES.get(category)
        result = {}
        # A family parameter can only be applied to a base with its supported ordinary profile.
        eligible = rule and (
            category=="weapon" and value("weapon_category") in ("simple","martial") and value("weapon_kind") in ("melee","ranged")
            or category=="armor" and value("armor_category") in {"light","medium","heavy"} and value("base_ac") is not None
            or category=="shield" and value("ac_bonus") is not None
        )
        if eligible and base_name:
            for family in families.get(category,[]):
                bonus = family["parameters"]["bonus"]
                key = f"config:{identifier}/bonus/{bonus}"
                result[key] = dict(family,id=key,base=identifier,name=f"{base_name} +{bonus}")
        for option,mark in explicit.get(identifier,[]):
            key = option["id"]
            if bonus := option["parameters"].get("bonus"):
                if not eligible:
                    continue
                current = result.get(key,{})
                option = dict(option,name=f"{base_name} +{bonus}",sources=[*current.get("sources",[]),mark])
                result[key] = option
            elif key in result:
                previous = result[key]
                previous["sources"].append(mark)
                if option.get("description") and not previous.get("description"):
                    previous.update({field:option[field] for field in ("description","lang","rarity","attunement")})
            else:
                result[key] = dict(option,sources=[mark],name=None)
        if any(option["name"] is None for option in result.values()):
            with self.catalog.connection() as db:
                for option in result.values():
                    if option["name"] is not None:
                        continue
                    row = db.execute("SELECT coalesce(name_es,name_en) FROM canonical_entity WHERE id=?",
                                     (option["family"],)).fetchone()
                    option["name"] = f"{base_name} · {row[0]}" if row and row[0] else base_name
        for option in result.values():
            if bonus := option["parameters"].get("bonus"):
                option["name_en"] = f"{data['name_en']} +{bonus}" if data["name_en"] else None
        return sorted(result.values(),key=lambda item:(item["parameters"].get("bonus",9),item["name"],item["id"]))

    @staticmethod
    def apply(base, option):
        fields = dict(base["fields"])
        profile = dict(fields.get("studio_profile",{}))
        if profile.keys() & option["modifiers"].keys():
            raise Invalid("La ficha base ya tiene un modificador de la misma clase.")
        if option.get("rarity"):
            fields["rarity"] = option["rarity"]
        if isinstance(option.get("attunement"),bool):
            profile["attuned"] = option["attunement"]
        # The price of the mundane object does not establish a price for a magic item.
        profile.pop("cost",None)
        profile.update(option["modifiers"])
        fields["studio_profile"] = profile
        result = dict(base,name_es=option["name"],name_en=option.get("name_en"),fields=fields)
        return result,display_changes(base["fields"],fields)

    def select(self, revision, reference, profiles):
        key = reference.removeprefix("config:")
        base,delimiter,_ = key.partition("/")
        if not delimiter:
            raise Missing("Selecciona una configuración de la ficha base.")
        profile,data = profiles(revision,base)
        option = next((row for row in self.options(revision,profile,data) if row["id"]==reference),None)
        if option is None:
            raise Missing("La base seleccionada carece de esa configuración compatible.")
        effective,changes = self.apply(data,option)
        return profile,effective,option,changes
