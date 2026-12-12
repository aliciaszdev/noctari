"""Published progression rows and page-bound supplemental observations."""
import json
import re
from collections import defaultdict

from .reconcile_fields import bounded_integer, measure, name_key


def decode(value, fallback):
    return json.loads(value) or fallback if value else fallback


def progression(db, ids):
    result = defaultdict(list)
    if not ids:
        return result
    placeholders = ",".join("?" for _ in ids)
    rows = db.execute(f"""SELECT p.*,v.source_id,v.digest,v.page,v.page_printed,v.payload,r.canonical_id
        FROM progression p JOIN entity_version v ON v.id=p.version_id AND v.active
        JOIN source s ON s.id=v.source_id AND s.edition='2014'
        JOIN canonical_record r ON r.version_id=p.version_id
        WHERE coalesce(p.subclass_id,p.class_id) IN ({placeholders})
        ORDER BY p.level,p.version_id""",tuple(ids))
    for row in rows:
        data = dict(row)
        owner = data["subclass_id"] or data["class_id"]
        data["features"] = decode(row["features"],[])
        data["spellcasting"] = decode(row["spellcasting"],{})
        data["resources"] = decode(row["resources"],{})
        data["original"] = decode(row["payload"],{})
        result[owner].append(data)
    return result


def documentary_progressions(db,revision):
    results = defaultdict(list)
    if not revision:
        return results
    for row in db.execute("""SELECT id,name,source_id,physical,printed,digest,status,fields
        FROM pdf_review_candidate_page WHERE revision_id=? AND category='table' AND kind='component'
        AND json_extract(fields,'$.table_type')='progression' AND status<>'blocked'""",(revision,)):
        fields = json.loads(row["fields"])
        owner = name_key(fields.get("documentary_owner")).replace(" ","")
        columns = fields.get("column_keys") or []
        if not owner or "level" not in columns or "feature" not in columns:
            continue
        cells = defaultdict(dict)
        for cell in db.execute("""SELECT row_no,column_no,value,status FROM pdf_review_cell
            WHERE revision_id=? AND candidate_id=? ORDER BY row_no,column_no""",(revision,row["id"])):
            if cell["column_no"]<len(columns) and cell["status"] in ("observed","reconstructed","not_applicable"):
                value = json.loads(cell["value"]) if cell["value"] is not None else None
                if cell["status"]=="not_applicable":
                    value = {"mode":"not_applicable"}
                cells[cell["row_no"]][columns[cell["column_no"]]] = value
        values = {entry["level"]:entry for entry in cells.values() if type(entry.get("level")) is int and
                  1<=entry["level"]<=20 and isinstance(entry.get("feature"),str)}
        if values:
            mark = {"candidate_id":row["id"],"revision":revision,"source_id":row["source_id"],"page":row["physical"],
                    "printed":row["printed"],"digest":row["digest"],"status":row["status"]}
            results[owner].append((values,mark))
    return results


def printed_class_features(db,revision,pages,progression_rows):
    observed = {row["level"]:row["proficiency"] for row in progression_rows
                if row["proficiency_state"]=="observed"}
    if len(observed)!=20:
        return []
    for physical in sorted(pages):
        blocks = page_blocks(db,revision,"phb",physical)
        pairs = [(bonus,feature) for bonus in blocks if name_key(bonus["text"])=="competencia"
                 for feature in blocks if name_key(feature["text"])=="rasgos"
                 and abs(bonus["bbox"][1]-feature["bbox"][1])<=3
                 and 0<feature["bbox"][0]-bonus["bbox"][2]<45]
        if len(pairs)!=1:
            continue
        bonus,feature = pairs[0]
        x0,_,x1,_ = bonus["bbox"]
        rows = sorted((b for b in blocks if x0-6<=b["bbox"][0]<=x1+6 and
                       1<b["bbox"][1]-bonus["bbox"][1]<360 and re.fullmatch(r"\+[2-6]",b["text"])),
                      key=lambda b:b["bbox"][1])
        if len(rows)!=20 or any(int(row["text"])!=observed[i] for i,row in enumerate(rows,1)):
            continue
        matches = []
        for i,row in enumerate(rows):
            y = row["bbox"][1]
            lower = (rows[i-1]["bbox"][1]+y)/2 if i else y-9
            upper = (rows[i+1]["bbox"][1]+y)/2 if i<19 else y+9
            labels = [r for r in blocks if abs(r["bbox"][1]-y)<=3 and
                      x0-44<=r["bbox"][0]<x0-12 and r["text"].isdigit()]
            if labels and (len(labels)!=1 or int(labels[0]["text"])!=i+1):
                break
            cells = sorted((r for r in blocks if lower<=r["bbox"][1]<upper and
                            abs(r["bbox"][0]-feature["bbox"][0])<9),key=lambda r:r["bbox"][1])
            if not cells:
                break
            mark = {"source_id":"phb","page":physical,"printed":row["printed"],"digest":row["digest"],
                    "revision":revision,"status":"review_pending","method":"edition_geometry",
                    "locators":[{"bbox":cell["bbox"]} for cell in cells]}
            matches.append((" ".join(cell["text"] for cell in cells),mark))
        if len(matches)==20:
            return matches
    return []


def progression_field(value, *, reported=False, evidence=None, inherited_from=None, conflict=False):
    if conflict:
        return "conflict"
    if evidence=={"mode":"not_applicable"}:
        return "not_applicable"
    if value is not None:
        return "observed"
    if inherited_from:
        return "inherited"
    return "unknown" if reported else "absent"


def progression_value(rows, variant, printed=()):
    by_level = defaultdict(list)
    for row in rows:
        if 1<=row["level"]<=20 and (variant=="2014-core" or row["source_id"]==variant):
            by_level[row["level"]].append(row)
    result = []
    for level, options in sorted(by_level.items()):
        primary = max(options,key=lambda r:(bool(r["resources"] or r["features"] or r["spellcasting"]),
                                            r["source_id"]=="bits",r["version_id"]))
        sources = [{key:row[key] for key in ("source_id","version_id","digest","page","page_printed")}
                   for row in options]
        resources = dict(primary["resources"].get("class_specific") or primary["resources"].get("subclass_specific") or {})
        printed_entry = next(((values[level],mark) for values,mark in printed if level in values),None)
        if printed_entry:
            observed,mark = printed_entry
            sources.append(mark)
        else:
            observed = {}
        if resources.get("rage_count")==9999:
            # The imported numeric sentinel becomes unlimited only with matching printed evidence.
            explicit = any(name_key(cell.get("text")) in ("ilimitada","ilimitadas","ilimitado","ilimitados")
                           for row in options for cell in row["original"].get("printed_columns",[]))
            if explicit or observed.get("rages")=={"mode":"unlimited"}:
                resources["rage_count"] = {"unlimited":True}
            else:
                resources.pop("rage_count")
        spellcasting = primary["spellcasting"]
        slots = spellcasting.get("spell_slots")
        if not isinstance(slots,list):
            slots = [spellcasting.get(f"spell_slots_level_{n}") for n in range(1,10)]
        parsed_slots = [{"tier":i,"count":count} for i,value in enumerate(slots,1)
                        if (count:=bounded_integer(value,0,100)) is not None]
        proficiency = primary["proficiency_bonus"]
        bonuses = {row["proficiency_bonus"] for row in options if row["proficiency_bonus"] is not None}
        if proficiency is None:
            proficiency = next(iter(bonuses)) if len(bonuses)==1 else None
        # A subclass row does not establish a numeric character-wide proficiency bonus.
        owner = primary.get("class_id") if primary.get("subclass_id") else None
        reported = any("prof_bonus" in row["original"] or
                       "proficiency_bonus" in row["original"].get("missing_printed_cells",[]) for row in options)
        proficiency_state = progression_field(proficiency,reported=reported,evidence=observed.get("proficiency"),
                                              inherited_from=owner,conflict=len(bonuses)>1)
        slot_states = {str(tier):progression_field(
            bounded_integer(slots[tier-1],0,100) if tier<=len(slots) else None,
            reported=tier<=len(slots) and (
                isinstance(spellcasting.get("spell_slots"),list) or f"spell_slots_level_{tier}" in spellcasting
            ),
            evidence=observed.get(f"slot_{tier}"),
        ) for tier in range(1,10)}
        result.append({"level":level,"proficiency":proficiency,"feature_entries":primary["features"],
                       "proficiency_state":proficiency_state,
                       "proficiency_dependency":{"class_id":owner,"scope":"character_level"}
                       if proficiency_state=="inherited" else None,
                       "printed_features":observed.get("feature"),
                       "resources_detail":resources,
                       "cantrips":spellcasting.get("cantrips_known"),"spells":spellcasting.get("spells_known"),
                       "slots":parsed_slots,"slot_states":slot_states,
                       "improvements":primary["resources"].get("ability_score_bonuses"),
                       "sources":sources,"selected_version":primary["version_id"]})
    return result


def page_blocks(db,revision,source,page):
    if not page:
        return []
    return [dict(row,bbox=json.loads(row["bbox"])) for row in db.execute("""SELECT b.ordinal,b.kind,b.bbox,
        b.reconstructed AS text,p.source_id,p.physical,p.printed,p.digest
        FROM pdf_review_page p JOIN pdf_review_block b USING(revision_id,page_id)
        WHERE p.revision_id=? AND p.source_id=? AND p.physical=? AND b.kind<>'footer'
        ORDER BY b.ordinal""",(revision,source,page))]


def block_mark(block):
    return {key:block[key] for key in ("ordinal","bbox","source_id","physical","printed","digest")}


def class_header(blocks, title):
    wanted = name_key(title).replace(" ","")
    headings = [row for row in blocks if name_key(row["text"]).replace(" ","") in (wanted,wanted+"s")
                and len(row["text"].strip())<=len(title)+5]
    if len(headings)!=1:
        return {}
    start = headings[0]
    column = [row for row in blocks if row["ordinal"]>start["ordinal"] and
              abs(row["bbox"][0]-start["bbox"][0])<25 and row["bbox"][1]>start["bbox"][3]]
    prose = []
    for row in column:
        if row["text"].strip().isupper() and len(row["text"].strip().split())<=10:
            break
        if len(row["text"].strip())>=30:
            prose.append(row)
        if len(prose)==14:
            break
    if len(prose)<3:
        return {}
    return {"description_es": ([" ".join(row["text"].strip() for row in prose)], [block_mark(row) for row in prose])}


CLASS_PREFIX = {
    "armadura":"armor_training","armaduras":"armor_training","armas":"weapon_training",
    "herramientas":"tool_training","tiradas de salvacion":"saving_throw_training",
    "habilidades":"skill_training",
    "puntos de golpe a nivel 1":"starting_hp",
    "puntos de golpe a niveles superiores":"later_hp",
}


def class_mechanics(blocks):
    results = {}
    die_lines = []
    for row in blocks:
        text = row["text"].strip()
        match = re.match(r"dados? de golpe\s*:\s*([1lI]?)[dD](\d{1,2})\b",text,re.I)
        if match and 2<=int(match[2])<=30:
            die_lines.append((int(match[2]),row))
        prefix,separator,remainder = text.partition(":")
        if separator and remainder.strip() and (key:=CLASS_PREFIX.get(name_key(prefix))):
            # Column continuation lines belong to this field until the next named field or an outdent.
            continuation = [row]
            for other in blocks[blocks.index(row)+1:]:
                if (other["bbox"][1]-continuation[-1]["bbox"][3]>15 or
                        other["bbox"][0]<row["bbox"][0]+2 or ":" in other["text"]):
                    break
                continuation.append(other)
            value = " ".join([remainder.strip(),*(item["text"].strip() for item in continuation[1:])])
            if key not in results:
                results[key] = (value,[block_mark(item) for item in continuation])
    if len(die_lines)==1:
        value,row = die_lines[0]
        results["hit_die"] = (value,[block_mark(row)])
    gear_headers = [row for row in blocks if name_key(row["text"])=="equipo inicial"]
    if len(gear_headers)==1:
        heading = gear_headers[0]
        lines = []
        for row in blocks[blocks.index(heading)+1:]:
            if abs(row["bbox"][0]-heading["bbox"][0])>30 or row["bbox"][1]-heading["bbox"][3]>150:
                break
            if row["text"].strip().isupper():
                break
            if row["kind"]=="list" or lines:
                lines.append(row)
        if lines:
            results["starting_equipment"] = ([row["text"].strip() for row in lines],[block_mark(row) for row in lines])
    if training := [value[0] for key,value in results.items() if key.endswith("_training")]:
        annotations = [entry for key,value in results.items() if key.endswith("_training") for entry in value[1]]
        results["proficiencies"] = (training,annotations)
    return results


def race_traits(blocks, title):
    wanted = name_key(title)
    headings = [row for row in blocks if name_key(row["text"]).startswith("atributos de ")
                and set(name_key(row["text"]).split()[2:]) & {wanted,wanted+"s",wanted+"es"}]
    if len(headings)!=1:
        return {}
    heading = headings[0]
    section = [row for row in blocks if row["ordinal"]>heading["ordinal"] and
               abs(row["bbox"][0]-heading["bbox"][0])<25 and row["bbox"][1]>heading["bbox"][3]]
    if not section:
        return {}
    record = {}
    for index,row in enumerate(section):
        prefix,separator,body = row["text"].strip().partition(".")
        if not separator:
            continue
        prefix = name_key(prefix)
        if prefix=="tipo de criatura":
            record["creature_type"] = (body.strip().rstrip("."),[block_mark(row)])
        elif prefix=="tamano":
            record["size"] = (body.strip().rstrip("."),[block_mark(row)])
        elif prefix=="velocidad":
            if match := re.search(r"\b(\d+(?:[,.]\d+)?)\s*(m|pies)\b",body,re.I):
                record["speed"] = (measure(match[1],"m" if match[2]=="m" else "ft"),[block_mark(row)])
            tail = section[index+1:]
            if tail:
                record["trait_text"] = ([" ".join(item["text"].strip() for item in tail)],
                                        [block_mark(item) for item in tail])
            break
    return record
