"""Recover levelled headings inside identified Spanish subclass sections."""
import re
from collections import defaultdict

from .reconcile_fields import name_key
from .reconcile_tables import page_blocks


FEATURE = re.compile(r"Rasgo de (.+?) de nive[l1/]\s*(\d{1,2})",re.I)
RUNE_OPTION = re.compile(r"^(Runa de(?:l| la| las| los)? [\wáéíóúñ]+)(?: \(nivel (\d+) o superior\))?\.\s*(.*)",re.I)


def locator(row,revision):
    return {"source_id":row["source_id"],"page":row["physical"],"printed":row["printed"],"digest":row["digest"],
            "revision":revision,"method":"edition_geometry","status":"review_pending","locators":[{"bbox":row["bbox"]}]}


def heading(text):
    letters = [char for char in text if char.isalpha()]
    # Small capitals in the PDF sometimes become a mixture of capitals and lower-case glyphs.
    return bool(letters and len(text)<=72 and sum(char.isupper() for char in letters)>=.55*len(letters))


def prose(rows):
    clean = [row["text"].strip() for row in rows if row["kind"] not in ("decoration","footer","header")
             and not any(ord(char)<32 and not char.isspace() for char in row["text"])]
    return " ".join(clean).replace("\u00ad ","").replace("\u00ad","")


def section_rows(db,revision,source,page,title):
    titles = {name_key(row[0]) for row in db.execute("""SELECT DISTINCT c.name_es
        FROM canonical_entity c JOIN canonical_record r ON r.canonical_id=c.id AND r.active
        WHERE c.category IN ('class','subclass') AND r.source_id=? AND r.page BETWEEN ? AND ?""",(source,page,page+6))}
    found = False
    result = []
    for physical in range(page,page+7):
        for row in page_blocks(db,revision,source,physical):
            key = name_key(row["text"])
            if not found:
                if key==title and heading(row["text"]):
                    found = True
                    result.append(row)
            elif key in titles and key!=title and heading(row["text"]):
                return result
            else:
                result.append(row)
    return []  # An unbounded section could include the next publication entry.


def choice_schedule(rows):
    for offset,row in enumerate(rows):
        if name_key(row["text"])!="runas conocidas":
            continue
        header = rows[offset+1:offset+3]
        if {name_key(cell["text"]) for cell in header}!={"numero de runas","nivel de guerrero"}:
            continue
        columns = sorted(cell["bbox"][0] for cell in header)
        midpoint = sum(columns)/2
        pairs = []
        cells = rows[offset+3:]
        for left,right in zip(cells[::2],cells[1::2]):
            ordered = sorted((left,right),key=lambda cell:cell["bbox"][0])
            if (not all(cell["text"].isdigit() for cell in ordered) or
                abs(left["bbox"][1]-right["bbox"][1])>3 or
                not ordered[0]["bbox"][0]<midpoint<ordered[1]["bbox"][0]):
                break
            level,count = (int(cell["text"]) for cell in ordered)
            if not (1<=level<=20 and 1<=count<=20) or pairs and level<=pairs[-1]["level"]:
                break
            pairs.append({"level":level,"count":count})
        if pairs:
            return pairs,row
    return [],None


def observations(db,revision,identity,records):
    title = name_key(identity["name_es"])
    starts = {(row["source_id"],row["page"]) for row in records
              if row["active"] and row["page"] and row["source_id"] in ("phb","dmg","xge","tce")}
    for source,page in sorted(starts):
        rows = section_rows(db,revision,source,page,title)
        features = []
        for i,row in enumerate(rows[1:],1):
            if (match := FEATURE.fullmatch(row["text"].strip())) and 1<=int(match[2])<=20:
                if name_key(re.sub(r"(?<=\w)/(?=\w)","l",match[1]))==title and heading(rows[i-1]["text"]):
                    features.append((i-1,int(match[2])))
        if not features:
            continue
        levels = defaultdict(list)
        for (start,level),end in zip(features,[offset for offset,_ in features[1:]]+[len(rows)]):
            name = rows[start]["text"].strip().capitalize()
            body = rows[start+2:end]
            entry = {"name":name,"text":prose(body),"sources":[locator(rows[start],revision)],"level":level}
            found = [(offset,match) for offset,block in enumerate(body) if (match:=RUNE_OPTION.match(block["text"]))]
            if found:
                options = []
                for (offset,match),stop in zip(found,[offset for offset,_ in found[1:]]+[len(body)]):
                    options.append({"name":match[1],"minimum_level":int(match[2]) if match[2] else None,
                                    "text":" ".join(filter(None,[match[3],prose(body[offset+1:stop])])),
                                    "sources":[locator(body[offset],revision)]})
                entry["text"] = prose(body[:found[0][0]])
                entry["options"] = options
                schedule,mark = choice_schedule(body)
                if schedule:
                    entry["choices"] = schedule
                    entry["sources"].append(locator(mark,revision))
            levels[level].append(entry)
        intro = rows[1:features[0][0]]
        first_prose = next((i for i,row in enumerate(intro) if row["bbox"][3]-row["bbox"][1]<13.5
                            and len(row["text"])>16 and not heading(row["text"])
                            and all(char.isprintable() for char in row["text"])),len(intro))
        shared = locator(rows[0],revision)
        fields = {"level":min(levels),"subclass_levels":[{"level":level,"features":items}
                                                        for level,items in sorted(levels.items())]}
        if description := prose(intro[first_prose:]):
            fields["description_es"] = [description]
        yield source,fields,shared
