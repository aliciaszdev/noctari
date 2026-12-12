"""Read a complete ability row within one located creature profile."""
import re

from .reconcile_fields import name_key
from .reconcile_tables import page_blocks
from .subclass_sections import locator


LABELS = dict(zip(("fue","des","con","int","sab","car"),
                  ("strength","dexterity","constitution","intelligence","wisdom","charisma")))
SCORE = re.compile(r"(\d{1,2})\s*\(\s*([+\-−])\s*([0-9lIOo]+)\s*\)")
GLYPHS = str.maketrans({"l":"1","I":"1","O":"0","o":"0"})


def ability_row(db, revision, source, physical, title):
    rows = page_blocks(db,revision,source,physical)
    starts = [i for i,row in enumerate(rows) if name_key(row["text"])==name_key(title)]
    if len(starts)!=1:
        return None
    title_box = rows[starts[0]]["bbox"]
    window = [row for row in rows[starts[0]+1:] if title_box[0]-15<=row["bbox"][0]<=title_box[0]+260
              and 0<row["bbox"][1]-title_box[1]<180]
    labels = {}
    for row in window:
        abbreviation = row["text"].strip().lower()
        if abbreviation=="lnt":
            abbreviation = "int"
        if key := LABELS.get(abbreviation):
            if key in labels:
                return None
            labels[key] = row
    if len(labels)!=6 or max(row["bbox"][1] for row in labels.values())-min(row["bbox"][1] for row in labels.values())>4:
        return None
    values, offsets = {}, set()
    marks = []
    for key,label in labels.items():
        left,top,right,_ = label["bbox"]
        matches = [(row,match) for row in window if 5<=row["bbox"][1]-top<=18
                   and abs(sum(row["bbox"][::2])-left-right)<=18
                   and (match:=SCORE.fullmatch(row["text"].strip()))]
        if len(matches)!=1:
            return None
        row,match = matches[0]
        if row["ordinal"] in offsets:
            return None
        offsets.add(row["ordinal"])
        score = int(match[1])
        modifier = int(match[3].translate(GLYPHS))*(-1 if match[2] in ("-","−") else 1)
        if not (1<=score<=30 and -10<=modifier<=20):
            return None
        values[key] = {"score":score,"modifier":modifier}
        marks.append({"bbox":row["bbox"],"ability":key})
    mark = locator(rows[starts[0]],revision) | {"locators":marks}
    if any(field["modifier"]!=(field["score"]-10)//2 for field in values.values()):
        mark["status"] = "blocked"
    return values,mark
