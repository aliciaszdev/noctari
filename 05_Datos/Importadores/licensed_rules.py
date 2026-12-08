"""Adapters for the pinned, licensed 5.1 Markdown and historical Foundry sample."""
import re
from pathlib import Path

from common import ORIGINALS, decode, normalized, slug
from external_review import Batch

TOPICS = {
    "diseases":"disease","traps":"trap","poisons":"poison","madness":"hazard",
    "movement":"movement","movement_and_position":"movement","planes_of_existence":"plane","resting":"rest",
    "the_environment":"exploration","time":"unit","cover":"combat","actions_in_combat":"combat",
    "order_of_combat":"combat","legendary_creatures":"combat","monster_rules":"rule_section",
    "sentient_magical_items":"rule_section","halfdragon_template":"transformation",
    "saving_throws":"saving_throw","ability_scores":"formula","proficiency_bonus":"formula",
    "conditions":"condition","multiclassing":"progression","tools":"tool","mounts_and_vehicles":"vehicle",
    "coins":"unit"
}
def headings(text):
    """Split at Markdown ATX headings, keeping every heading's scope and line."""
    titles = list(re.finditer(r"^\s*(#{1,6})[ \t]+(.+?)\s*$",text,re.M))
    for i,match in enumerate(titles):
        end = titles[i+1].start() if i+1<len(titles) else len(text)
        name = match[2].strip("# \t")
        yield len(match[1]),name,text[match.end():end].strip(),text.count("\n",0,match.start())+1


def table_rows(body):
    previous,header = None,None
    for line in body.splitlines():
        if "|" not in line or line.lstrip().startswith(">"):
            previous,header = None,None
            continue
        columns = [cell.strip() for cell in line.strip("| ").split("|")]
        if len(columns)<2:
            continue
        if previous and len(columns)==len(previous) and all(re.fullmatch(r":?-{2,}:?",c) for c in columns):
            header = previous
            continue
        if header is not None and len(header)==len(columns):
            yield dict(zip(header,columns))
        previous = columns


def licensed_markdown(index):
    batch = Batch("5thsrd")
    root = ORIGINALS / batch.source
    manifest_path = root / "acquisition.json"
    if not manifest_path.exists():
        return batch
    files = decode(manifest_path)
    if "docs/license.md" not in files:
        raise ValueError("El conjunto Markdown no tiene atribución registrada")
    for file in sorted(files):
        topic = Path(file).stem
        if topic not in TOPICS:
            continue
        category = TOPICS[topic]
        text = (root/file).read_text(encoding="utf-8-sig")
        for depth,name,body,line in headings(text):
            if not body:
                continue
            if category in {"poison","tool","vehicle","unit"}:
                rows = list(table_rows(body))
                for n,data in enumerate(rows):
                    label = next((v.replace("*","") for k,v in data.items()
                                  if normalized(k) in {"item","coin","vehicle","mount","tool","name"}),None)
                    if not label or len(label)<2 or "---" in label:
                        continue
                    sid = slug(label)
                    eid = index.lookup("en",category,label) or f"{category}:{sid}"
                    key = f"{topic}:{line}:row{n+1}"
                    batch.add(eid,key,file,{"name":label,"table_fields":data,"source_line":line},label,
                              method="srd-markdown-table")
                    batch.note(file,key,category,data,"entity","Fila de tabla con campos originales",entity=eid)
                if category in {"tool","vehicle"}:
                    continue
            if topic=="poisons":
                for n,match in enumerate(re.finditer(r"(?:^|\n)\s*\*\*(.+?) \(([^)]+)\)\.\*\*\s*(.+?)(?=\n\s*\n|\Z)",body,re.S)):
                    label,kind,desc = (part.strip() for part in match.groups())
                    if "\n" in label or len(label)>70:
                        continue
                    eid = f"poison:{slug(label)}"
                    key = f"{topic}:{line}:sample{n+1}"
                    batch.add(eid,key,file,{"name":label,"application":kind,"desc":" ".join(desc.split()),
                                          "source_line":line},label,method="srd-markdown-example")
                    batch.note(file,key,"poison",match.groups(),"entity","Ejemplo de efecto de juego con fuente abierta",entity=eid)
                continue
            # Titles from ability/class tables are rules, not synthetic progression levels.
            actual = category if category!="progression" else "rule_section"
            if topic=="monster_rules":
                if name in {"Blindsight","Darkvision","Tremorsense","Truesight","Telepathy"}:
                    actual = "sense"
                elif name in {"Burrow","Climb","Fly","Swim"}:
                    actual = "movement"
                elif name in {"Limited Usage","Ammunition"}:
                    actual = "resource"
                elif name=="Saving Throws":
                    actual = "saving_throw"
                elif name=="Size Categories":
                    for n,sized in enumerate(table_rows(body)):
                        size = sized.get("Size","").strip("* ")
                        if not size:
                            continue
                        key = f"{topic}:{line}:size{n+1}"
                        eid = index.lookup("en","size",size) or f"size:{slug(size)}"
                        batch.add(eid,key,file,{"name":size,"table_fields":sized,"source_line":line},size,
                                  method="srd-size-table")
                        batch.note(file,key,"size",sized,"entity","Tamaño y espacio de la tabla SRD",entity=eid)
                elif name=="Hit Dice by Size":
                    for n,dice in enumerate(table_rows(body)):
                        die = next((v for v in dice.values() if re.fullmatch(r"d\d+",v)),None)
                        if die:
                            key = f"{topic}:{line}:die{n+1}"
                            eid = f"dice:{die}"
                            batch.add(eid,key,file,{"name":die,"faces":int(die[1:]),"table_fields":dice,
                                                  "source_line":line},die,method="srd-dice-table")
                            batch.note(file,key,"dice",dice,"entity","Dado de golpe en tabla SRD",entity=eid)
            is_sample = depth>=3 and topic in {"diseases","traps"}
            if topic in {"diseases","traps"} and not is_sample:
                actual = "rule_section"
            if topic=="traps" and name in {"Triggering a Trap","Detecting and Disabling a Trap","Trap Effects",
                                            "Complex Traps","Simple Traps"}:
                actual = "rule_section"
            if not slug(name):
                continue
            eid = index.lookup("en",actual,name)
            if not eid and actual in {"rule_section","combat","exploration"}:
                eid = index.lookup("en","rule_section",name) or index.lookup("en","rule",name)
            eid = eid or f"{actual}:{slug(name)}"
            key = f"{topic}:{line}"
            batch.add(eid,key,file,{"name":name,"desc":body,"source_line":line,"heading_depth":depth},name,
                      method="srd-markdown-heading")
            batch.note(file,key,actual,body,"entity","Sección licenciada con localizador de línea",entity=eid)
    return batch


def foundry(index):
    batch = Batch("foundry-331")
    root = ORIGINALS / batch.source
    path = root / "acquisition.json"
    if not path.exists():
        return batch
    manifest = decode(path)
    for file in manifest:
        if not file.startswith("packs/_source/"):
            continue
        row = decode(root/file)
        name,kind = row.get("name"),row.get("type")
        category = {"npc":"creature","spell":"spell","class":"class","feat":"feat"}.get(kind)
        identity = index.lookup("en",category,name) if name and category else None
        if not identity and file.endswith("/wild-shape.json"):
            identity = index.lookup("en","class_feature","Wild Shape")
        if not identity:
            batch.note(file,row.get("_id",file),kind or "pack",row,"unresolved",
                       "Muestra sin vínculo inequívoco con una identidad activa")
            continue
        data = row.get("system",{})
        extras = {key:data[key] for key in ("activation","uses","consume","recharge","target","range",
                                           "formula","damage","save","resources","attributes","advancement")
                  if key in data}
        effect_keys = [sorted(effect) for effect in row.get("effects",[]) if isinstance(effect,dict)]
        items = [item.get("name") for item in row.get("items",[]) if item.get("name")]
        key = str(row["_id"])
        batch.add(identity,key,file,{"foundry_system_fields":extras,"effect_field_names":effect_keys,
                                     "embedded_items":items,"foundry_type":kind},method="foundry-legacy-pack")
        batch.note(file,key,kind,row,"component","Muestra SRD 5.1 con activación, consumo o componentes históricos",
                   entity=identity)
    return batch
