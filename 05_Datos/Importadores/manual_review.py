"""Local, edition-specific PDF inventories and field extractors."""
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher

import pymupdf

from common import DATA, NORMALIZED, ROOT, decode, normalized, sha, slug
from documents import SIZE, columns, heading, lines, spell_headers
from external_review import Batch, linked

MANUALS = ("phb","dmg","mm","mpmm","xge","tce")
PHASES = {"acciones":"actions","acciones adicionales":"bonus_actions","reacciones":"reactions",
          "acciones legendarias":"legendary_actions","acciones de guarida":"lair_actions","acciones en guarida":"lair_actions",
          "efectos regionales":"regional_effects"}
ABILITIES = ("strength","dexterity","constitution","intelligence","wisdom","charisma")
STAT_KEYS = {"velocidad":"speed_text","idiomas":"languages","sentidos":"senses_text",
             "habilidades":"skills_text","tiradas de salvacion":"saving_throws_text",
             "vulnerabilidada dano":"damage_vulnerabilities_text","resistenciaa dano":"damage_resistances_text",
             "inmunidada dano":"damage_immunities_text","inmunidada estados":"condition_immunities_text",
             "bonificador por competencia":"proficiency_bonus"}
STAT_HEADER = re.compile(r"^clase de armadura\s*[:.]?\s*(\d+)",re.I)
HEALTH = re.compile(r"^puntos de golpe\s*[:.]?\s*(\d+)(?:\s*[(\[{]\s*(\d+\s*d\s*\d+(?:\s*[+-]\s*\d+)?)\s*[)\]}])?",re.I)
CHALLENGE = re.compile(r"^desaf[ií]o\s*[:.]?\s*(\d+(?:\s*/\s*\d+)?)(?:\s*\(([\d .]+)\s*PX)?",re.I)
CHECK_SCORE = re.compile(r"(?<!\d)([1-9]\d?)\s*[(\[{]\s*([+−–-]\s*\d+)\s*[)\]}]")
DICE = re.compile(r"(?<!\w)\d+\s*d\s*\d+(?:\s*[+−-]\s*\d+)?",re.I)
MAGIC_SUBTITLE = re.compile(r"^(arma|armadura|poci[oó]n|pergamino|anillo|cetro|bast[oó]n|varita|objeto maravilloso|tatuaje|artefacto)\b.{0,110}",re.I)
RARITY = re.compile(r"(?:,\s*|^)(infrecuente|poco com[uú]n|com[uú]n|muy rar[oa]|rar[oa]|legendari[oa]|artefacto|rareza variable)\b",re.I)
CLASS_NAMES = {"barbaro":"barbarian","bardo":"bard","brujo":"warlock","clerigo":"cleric","druida":"druid",
               "explorador":"ranger","guerrero":"fighter","hechicero":"sorcerer","mago":"wizard","monje":"monk",
               "paladin":"paladin","picaro":"rogue","artifice":"artificer"}
CLASS_PAGES = {"barbarian":49,"bard":55,"warlock":60,"cleric":67,"druid":75,"ranger":80,"fighter":85,
               "sorcerer":91,"wizard":97,"monk":105,"paladin":112,"rogue":119}
BG = {"acolito":"acolyte","artesano gremial":"guild-artisan","artesano del gremio":"guild-artisan",
      "artesano de gremio":"guild-artisan","artista":"entertainer","animador":"entertainer","charlatan":"charlatan","criminal":"criminal",
      "ermitano":"hermit","forastero":"outlander","salvaje":"outlander","heroe del pueblo":"folk-hero","heroe popular":"folk-hero",
      "huerfano":"urchin","marinero":"sailor","noble":"noble","sabio":"sage","erudito":"sage","soldado":"soldier"}
RACE_CHAPTER = [(20,22,"dwarf"),(23,27,"elf"),(28,30,"halfling"),(31,33,"human"),(34,36,"dragonborn"),
                (37,39,"gnome"),(40,41,"half-elf"),(42,43,"half-orc"),(44,46,"tiefling")]
SUBRACES = {"enano de las colinas":"dwarf:hill-dwarf","enano de las montanas":"dwarf:mountain-dwarf",
            "alto elfo":"elf:high-elf","elfo de los bosques":"elf:wood-elf","elfo oscuro drow":"elf:drow",
            "piesligeros":"halfling:lightfoot-halfling","fornido":"halfling:stout-halfling",
            "gnomo de los bosques":"gnome:forest-gnome","gnomo de las rocas":"gnome:rock-gnome"}
DISEASE_NAMES = {"fiebre carcajeante":"cackle-fever","plaga de las aguas":"sewer-plague",
                 "podredumbre ocular":"sight-rot","podredumbre de la vista":"sight-rot"}


@dataclass(slots=True)
class Entry:
    category: str
    title: str
    page: int
    index_page: int
    chapter: str
    method: str


def title_key(value):
    return normalized(value).replace(" ","")


def title_references(sid):
    source = decode(DATA/"Esquemas/official_title_crosswalk.json").get(sid,{})
    return {title_key(row[0]):row for row in source.get("titles",[])}


def classify_title(title):
    value = normalized(title)
    if "tabla" in value or value.startswith(("propiedades beneficiosas","propiedades perjudiciales")):
        return "table"
    for words,category in [
        (("trampa","derrumbamiento","pozo oculto","foso oculto","red que cae"),"trap"),
        (("veneno",),"poison"),(("enfermedad","fiebre carcajeante","plaga de las aguas","podredumbre ocular"),"disease"),
        (("plano","multiverso"),"plane"),(("persecuci","combate","cobertura","asedio"),"combat"),
        (("explora","entorno","viaje","visibilidad"),"exploration"),(("descanso",),"rest"),
        (("dado","formula"),"formula"),(("metamagia","maniobras","infusiones","rasgos de clase"),"class_feature"),
        (("invocaciones sobrenaturales",),"class_feature"),(("invocar","conjurar"),"summon"),
        (("dote",),"feat"),(("subclase","juramento","colegio de","circulo de","senda del","senda de","dominio","arquetipo"),"subclass"),
        (("cambiar de forma","forma salvaje","polimorf"),"transformation"),
        (("peligro","locura","fenomen","region sobrenatural"),"hazard"),
        (("herramienta",),"tool"),(("artefacto","objeto magico","tatuaje"),"magic_item"),
        (("patron de grupo","patrones de grupo"),"rule_section"),
    ]:
        if any(word in value for word in words):
            return category
    return "rule_section"


def inventory(sid,doc,pdf):
    if sid=="mm":
        for i in range(len(pdf)-4,len(pdf)):
            text = pdf[i].get_text()
            if "ÍNDICE DE PERFILES" not in text and i not in (351,352):
                continue
            for line in text.splitlines():
                match = re.fullmatch(r"\s*(.{2,85}?),\s*(\d{1,3})\s*",line)
                if match and 12<=int(match[2])<=350 and heading(match[1]):
                    yield Entry("creature",match[1].strip(),int(match[2])+1,i+1,"Índice de perfiles","profile-index")
        # The profile index and introductory rules are different inventories.
        for level,title,page in doc["outline"]:
            if level>=2 and 5<=page<=12:
                yield Entry(classify_title(title),title,page,4,"Introducción","pdf-outline")
        return
    if sid in {"phb","dmg"}:
        chapter = "Introducción"
        for level,title,page in doc["outline"]:
            value = normalized(title)
            if value.startswith(("capitulo","apendice")):
                chapter = title
                continue
            if level<3 or page<13:
                continue
            cat = classify_title(title)
            if sid=="phb" and normalized(chapter).startswith("capitulo 2") and level==3 and value!="elegir una raza":
                cat = "race"
            if sid=="phb" and normalized(chapter).startswith("capitulo 3") and level==3 and value in CLASS_NAMES:
                cat = "class"
            if sid=="phb" and normalized(chapter).startswith("capitulo 4") and level==5:
                for part in title.split(","):
                    yield Entry("background",part.strip(),page,5,chapter,"pdf-outline")
                continue
            yield Entry(cat,title,page,5,chapter,"pdf-outline")
        if sid=="phb":
            yield from spell_inventory(pdf)
        return
    if sid=="xge":
        for cid,name in xanathar_subclasses(pdf[7]):
            yield Entry("subclass",name,8,8,"Tabla de subclases","printed-subclass-table")
    offset = {"mpmm":1,"tce":2,"xge":1}.get(sid,0)
    for item in doc["metadata"]["contents"]:
        title = item["title"].strip(" .")
        p = item.get("printed_page")
        if not p or not 1<=p+offset<=len(pdf) or len(title)<3:
            continue
        if sid=="mpmm":
            cat = "creature" if p>=38 and p<=286 else "race" if 6<=p<=36 else "rule_section"
            chapter = "Bestiario" if p>=38 else "Razas fantásticas"
        elif sid=="tce":
            chapter = next(n for upper,n in [(82,"Opciones de personaje"),(103,"Patrones de grupo"),
                                              (146,"Miscelánea mágica"),(999,"Herramientas del DM")] if p<=upper)
            cat = classify_title(title)
        else:
            chapter = next(n for upper,n in [(58,"Opciones de personaje"),(145,"Herramientas del DM"),
                                              (171,"Conjuros"),(999,"Apéndices")] if p<=upper)
            cat = classify_title(title)
        yield Entry(cat,title,p+offset,item["index_pdf_page"],chapter,"printed-contents")


def xanathar_subclasses(page):
    rows = list(lines(page))
    for a,title,_,font in rows:
        key = normalized(title).replace("g uerrero","guerrero")
        if 38<=a[0]<=43 and a[1]>=245 and font=="Fd853022" and key in CLASS_NAMES:
            options = [name for b,name,_,f in rows if 72<=b[0]<=77 and abs(a[1]-b[1])<1.5 and f=="Fd853022"]
            if len(options)==1:
                yield CLASS_NAMES[key],options[0]


def spell_inventory(pdf):
    """Read the printed PHB list before looking at individual spell blocks."""
    for index_page in range(209,213):
        page = pdf[index_page-1]
        rows = [r for r in lines(page) if r[3]=="Helvetica" and 7.2<=r[2]<=8.0 and
                any(abs(r[0][0]-x)<=4 for x in (50,174,300,422)) and 36<=r[0][1]<=715]
        seen = set()
        for box,title,_,_ in rows:
            key = title_key(title)
            if key in seen or len(title)>63 or len(title.split())>9 or len(key)<3:
                continue
            seen.add(key)
            # The list has no page references. The stored page is the index locator itself.
            yield Entry("spell",title,index_page,index_page,"Listas de conjuros","printed-spell-list-token")


def phase_title(text):
    value = normalized(text)
    if value in PHASES:
        return PHASES[value]
    return None


def stat_field(text):
    head,colon,value = text.partition(":")
    key = normalized(head)
    if not colon:
        return None,None
    key = re.sub(r"(inmunidades|resistencias|vulnerabilidades) (?:a|al) ",lambda m:
                 {"inmunidades":"inmunidad","resistencias":"resistencia","vulnerabilidades":"vulnerabilidad"}[m[1]]+"a ",key)
    key = re.sub(r"(inmunidad|resistencia|vulnerabilidad) (?:a|al) ",r"\1a ",key)
    return STAT_KEYS.get(key),value.strip()


def stat_starts(rows):
    for i,(_,text,_,_) in enumerate(rows):
        armor = STAT_HEADER.match(text)
        if not armor or i<2:
            continue
        previous = rows[i-1][1]
        size = SIZE.search(previous)
        name = heading(rows[i-2][1])
        hp = next((match for row in rows[i+1:i+6] if (match:=HEALTH.match(row[1]))),None)
        if size and hp and name and ":" not in name and len(name.split())<=11:
            yield i,name,previous,size[0].lower(),armor,hp


def creature_actions(rows,sid,*,left,initial="special_abilities"):
    phase = initial
    current = None
    results = defaultdict(list)
    for box,line,points,font in rows:
        if section:=phase_title(line):
            phase,current = section,None
            continue
        if normalized(line).startswith(("capitulo","apendice","indice de")):
            current = None
            continue
        x,y = box[:2]
        if abs(x-left)>9 and current is None:
            continue
        label,sep,desc = line.partition(".")
        words = label.split()
        typographic = ("Italic" in font or "Oblique" in font or "Bold" in font
                       or (sid=="mpmm" and font in {"Fd1405789","Fd1517941","Fd1549096","Fd1619818","Fd885424"}))
        starts = sep and typographic and 1<=len(words)<=8 and len(label)<=65 and abs(x-left)<=12
        starts = starts and len(desc.strip())>=2 and label[0].isupper() and not label.endswith(("?",":"))
        if starts and not re.search(r"^\d|^(?:Mientras|Si el|Si la|La criatura|Los objetivos|Cuando|En un)\b",label):
            if label.strip().isdigit():
                continue
            current = {"name":label.strip(),"local_text":desc.strip(),"y":round(y,1)}
            results[phase].append(current)
        elif current and points<=12 and not stat_field(line)[0]:
            current["local_text"] += " "+line
    for action_set in results.values():
        for action in action_set:
            text = action["local_text"]
            action["dice"] = DICE.findall(text)
            if match:=re.search(r"([+-]\d+)\s+a impactar",text,re.I):
                action["to_hit"] = int(match[1])
            if match:=re.search(r"\bCD\s*(\d+)\b",text,re.I):
                action["save_dc"] = int(match[1])
    return dict(results)


def statistics(rows,sid):
    starts = list(stat_starts(rows))
    for j,(i,name,previous,size,armor,hp) in enumerate(starts):
        end = starts[j+1][0]-2 if j+1<len(starts) else len(rows)
        stat = {"name":name if any(c.islower() for c in name) else name.title(),
                "armor_class":int(armor[1]),"armor_detail":armor.string[armor.end():].strip(" (){}"),
                "hit_points":int(hp[1]),"hit_dice":hp[2],"size":size,
                "type":previous.split(",",1)[0],"alignment":previous.partition(",")[2].strip() or None}
        score_parts = []
        found_cr = False
        for k,(_,line,_,_) in enumerate(rows[i+1:end],i+1):
            field,value = stat_field(line)
            if field and value:
                if field=="proficiency_bonus":
                    val = re.match(r"\+?(\d+)",value)
                    if val:
                        stat[field] = int(val[1])
                else:
                    stat[field] = value
            if not found_cr:
                score_parts.extend(CHECK_SCORE.findall(line))
            cr = CHALLENGE.match(line)
            if cr:
                found_cr = True
                numerator,_,denominator = cr[1].replace(" ","").partition("/")
                if not denominator or int(denominator)>0:
                    stat["challenge_rating"] = int(numerator)/int(denominator or "1")
                xp = re.sub(r"\D","",cr[2] or "")
                if xp:
                    stat["xp"] = int(xp)
                action_start = k+1
                break
        if len(score_parts)==6 and all(1<=int(s)<=30 and (int(s)-10)//2==int(re.sub(r"\s","",m.translate(str.maketrans("−–","--"))))
                                       for s,m in score_parts):
            stat.update({key:int(value[0]) for key,value in zip(ABILITIES,score_parts)})
        if found_cr:
            stat.update(creature_actions(rows[action_start:end],sid,left=rows[i][0][0]))
        stat["extraction_limits"] = ["actions_layout_unreviewed","optional_fields_unknown"]
        yield stat,i


def magic_geometry(rows):
    for pos,(box,text,_,_) in enumerate(rows):
        if not MAGIC_SUBTITLE.match(text) or not (rarity:=RARITY.search(text)):
            continue
        near = [(b,t) for b,t,_,_ in rows[max(0,pos-5):pos] if box[1]-b[1]<29 and abs(box[0]-b[0])<14
                and len(t)<=95 and len(t.split())<=11 and heading(t) and t[-1] not in ".,:;"]
        if not near:
            continue
        name = near[-1][1]
        if not any(c.isupper() for c in name) or re.match(r"^(?:Cuando|Al |Mientras|Una |Si )",name):
            continue
        subtype = text[:rarity.start()].strip(", ")
        yield {"name":name.title() if name.isupper() else name,"item_group":subtype,"rarity_es":rarity[1],
               "requires_attunement":"sintonizaci" in normalized(text)}


def grouped_words(page,tolerance=3.0):
    bands = []
    for word in sorted(page.get_text("words"),key=lambda w:(w[1],w[0])):
        y = word[1]
        if not bands or y-bands[-1][0]>tolerance:
            bands.append((y,[]))
        bands[-1][1].append(word)
    return [(y,sorted(words,key=lambda w:w[0])) for y,words in bands]


def progression(pdf,class_id,nominal):
    for p in (nominal,nominal-1,nominal+1,nominal-2,nominal+2):
        page = pdf[p-1]
        words = page.get_text("words")
        anchors = [w for w in words if .11*page.rect.width<=w[0]<=.24*page.rect.width and re.fullmatch(r"\+[2-6]",w[4])]
        exact = sorted(max(([b for b in anchors if abs(a[0]-b[0])<=6] for a in anchors),key=len,default=[]),key=lambda w:w[1])
        expected = [2+(level-1)//4 for level in range(1,21)]
        observed = [int(w[4][1]) for w in exact]
        damaged_last_row = class_id=="warlock" and p==60 and observed==expected[:-1]
        if observed!=expected and not damaged_last_row:
            continue
        left = min(w[0] for w in exact)
        for level,word in enumerate(exact,1):
            row = sorted((w for w in words if abs(w[1]-word[1])<=3 and w[0]>left+13),key=lambda w:w[0])
            yield p,{"level":level,"prof_bonus":int(word[4][1]),"class":{"index":class_id},
                     "printed_columns":[{"x":round(w[0],1),"text":w[4]} for w in row],"table_row":level}
        if damaged_last_row:
            tail_y = exact[-1][1]+(exact[-1][1]-exact[-2][1])
            cells = sorted((w for w in words if abs(w[1]-tail_y)<=2 and w[0]>left+170),key=lambda w:w[0])
            if len(cells)==5 and all(w[4].isdigit() for w in cells):
                yield p,{"level":20,"prof_bonus":None,"class":{"index":class_id},"table_row":20,
                         "missing_printed_cells":["level_label","proficiency_bonus","class_feature"],
                         "printed_columns":[{"x":round(w[0],1),"text":w[4]} for w in cells]}
        return


def category_headings(sid,p,items):
    results = []
    for box,raw,points,font in items:
        name = raw.strip(" .-")
        key = normalized(name)
        if len(name)<4 or len(name)>85 or len(name.split())>11 or not any(c.isalpha() for c in name):
            continue
        if sid=="phb":
            if 128<=p<=144 and key in BG and not name.islower():
                results.append(("background",name,{"canonical":f"background:{BG[key]}"}))
            elif 167<=p<=172 and "Times-Bold"==font and 9.5<=points<=13 and key not in {"dotes","capitulo 6 opciones de personalizacion"}:
                if name.isupper():
                    results.append(("feat",name.title(),{}))
            elif 292<=p<=294 and 6.5<=points<=11 and "Bold" in font and name.isupper() and len(name.split())<=3:
                if key in {"agarrado","apresado","asustado","aturdido","caido","cegado","derribado","ensordecido","envenenado",
                           "hechizado","incapacitado","inconsciente","invisible","paralizado","petrificado","agotamiento"}:
                    results.append(("condition",name.title(),{}))
            elif 20<=p<=46 and key in SUBRACES:
                race,subrace = SUBRACES[key].split(":")
                results.append(("subrace",name.title(),{"canonical":f"subrace:{subrace}","parent_entity":f"race:{race}"}))
        elif sid=="tce" and 80<=p<=83 and font=="Fd370729" and points>=11 and name.isupper() and key!="dotes":
            results.append(("feat",name.title(),{}))
        elif sid=="dmg" and p==259 and name.isupper() and 9<=points<=13 and "Bold" in font and "enfermedad" not in key:
            code = DISEASE_NAMES.get(key)
            results.append(("disease",name.title(),{"canonical":f"disease:{code}"} if code else {}))
        elif sid=="xge" and 75<=p<=76 and font=="Fd113673" and name.isupper():
            results.append(("feat",name.title(),{}))
    return results


def bounded_headings(col,sid,page,expected):
    """Attach text only where the typography or an independent locator identifies a heading."""
    lookup = {title_key(entry.title):entry for entry in expected if entry.page==page and
              entry.method in {"pdf-outline","printed-contents"} and entry.category not in {"creature","race","class","spell","magic_item"}}
    for i,(box,title,points,font) in enumerate(col):
        key = title_key(title)
        if len(key)<4 or len(title)>92 or len(title.split())>12 or normalized(title).startswith(("capitulo","apendice")):
            continue
        nearby = col[i+1:i+5]
        if not nearby:
            continue
        companion_text = " ".join(line[1] for line in nearby)
        if len(companion_text)<30 or not any(c.isalpha() for c in companion_text):
            continue
        if entry:=lookup.get(key):
            yield entry.category,entry.title,{"local_excerpt":companion_text,"chapter":entry.chapter}
        y = box[1]
        if not title.isupper() or "  " in title or ":" in title:
            continue
        if sid=="xge" and 9<=page<=62 and font=="Fd113673" and 7.1<=points<=8.2:
            level = re.search(r"\bnivel\s+(\d{1,2})\b",companion_text,re.I)
            yield "class_feature",title.title(),{"local_excerpt":companion_text,"level":int(level[1]) if level else None}
        if sid=="tce" and 12<=page<=79 and font in {"Fd530075","Fd56185","Fd35136"}:
            level = re.search(r"\bnivel\s+(\d{1,2})\b",companion_text,re.I)
            if level or 21<=page<=25:
                yield "class_feature",title.title(),{"local_excerpt":companion_text,
                                                       "level":int(level[1]) if level else None,
                                                       "subtype":"infusion" if 21<=page<=25 else "feature"}
        if sid=="dmg" and (122<=page<=126 or 258<=page<=261) and 8.5<=points<=12.0 and "Bold" in font:
            cat = "trap" if page<=126 else classify_title(title)
            if cat in {"trap","disease","hazard"}:
                yield cat,title.title(),{"local_excerpt":companion_text}


def racial_traits(sid,p,cols,race_name):
    p_race = next((name for lo,hi,name in RACE_CHAPTER if lo<=p<=hi),None) if sid=="phb" else None
    parent = f"race:{p_race}" if p_race else race_name
    if not parent:
        return
    started = False
    for col in cols:
        for i,(_,line,_,font) in enumerate(col):
            k = normalized(line)
            if k.startswith("atributos") and line.isupper():
                started = True
            if k in SUBRACES and p_race:
                parent = "subrace:"+SUBRACES[k].split(":")[1]
                started = True
            if sid=="phb" and not started and p not in {22,25,26,30,33,36,39,41,43,45,46}:
                continue
            expected_font = ("BoldItalic" in font if sid=="phb" else font=="Fd64271")
            name,sep,desc = line.partition(".")
            if not expected_font or not sep or not 1<=len(name.split())<=6 or len(name)>48 or not name[0].isupper():
                continue
            if any(w in k for w in ("nombres femeninos","nombres masculinos","apellidos")):
                continue
            if len(desc.strip())<4:
                continue
            yield {"name":name.strip(),"local_excerpt":desc.strip(),"parent_entity":parent,
                   "canonical":f"racial_trait:{sid}-{slug(parent)}-{slug(name)}"}


def spell_blocks(col):
    headers = list(spell_headers(col))
    positions = {}
    for i,(_,text,_,_) in enumerate(col):
        positions.setdefault(title_key(text),i)
    starts = [(positions[title_key(data["name"])],data) for data in headers
              if title_key(data["name"]) in positions]
    starts.sort(key=lambda t:t[0])
    for i,(start,data) in enumerate(starts):
        next_heading = starts[i+1][0] if i+1<len(starts) else len(col)
        segment = col[start+2:next_heading]
        duration_at = next((j for j,(_,text,_,_) in enumerate(segment) if normalized(text).startswith("duracion ")),None)
        if duration_at is not None:
            body = [text for _,text,points,_ in segment[duration_at+1:] if points<13 and
                    not normalized(text).startswith(("capitulo","apendice")) and len(text)>2]
            if body:
                data["local_excerpt"] = " ".join(body[:40])
                data["bounded_by_next_spell"] = i+1<len(starts) and len(body)<=40
        yield data


def lair_sections(pdf,sid,edition_names,old):
    """Keep overview and regional text linked only when a nearby profile establishes ownership."""
    for page in pdf:
        p = page.number+1
        if p<13 or sid=="mpmm" and p<38:
            continue
        for col in columns(page,list(lines(page))):
            owner = None
            for i,(box,title,_,_) in enumerate(col):
                if title.isupper() and (match:=re.match(r"^la guarida de (?:un|una) (.+)$",normalized(title))):
                    key = title_key(match[1])
                    ids = edition_names["creature",key]
                    nearby = {(name,eid) for n in range(p-3,p+4) for name,eid in old["creature",n]
                              if title_key(name)==key and eid in ids}
                    matches = {eid:name for name,eid in nearby}
                    if len(matches)==1:
                        owner = next(iter(matches.items()))
                phase = phase_title(title)
                if not owner or phase not in {"lair_actions","regional_effects"}:
                    continue
                nearby = []
                for continued in col[i+1:]:
                    t = continued[1]
                    if phase_title(t) or STAT_HEADER.match(t) or normalized(t).startswith(("capitulo","apendice")):
                        break
                    if abs(continued[0][0]-box[0])>22:
                        break
                    nearby.append(continued)
                if not nearby:
                    continue
                eid,name = owner
                specific = creature_actions([col[i],*nearby],sid,left=box[0],initial=phase).get(phase,[])
                fragments = specific or [{"name":title.title(),"local_text":" ".join(row[1] for row in nearby),
                                          "record_type":"section"}]
                yield p,eid,name,phase,fragments


def equipment_rows(sid,p,page):
    specs = {"phb": {147:("armor",50),151:("weapon",52),152:("weapon",52),153:("equipment",50),
                      157:("tool",49),158:("vehicle",49),159:("vehicle",49)},
             "dmg":{260:("poison",50)}}
    spec = specs.get(sid,{}).get(p)
    if not spec:
        return
    category,left = spec
    for y,words in grouped_words(page):
        if not words or abs(words[0][0]-left)>26:
            continue
        price = next((i for i in range(1,len(words)-1)
                      if re.fullmatch(r"[\d.,]+",words[i][4]) and words[i+1][4] in {"po","pp","pc","pe","ppt"}),None)
        if price is None:
            continue
        name = " ".join(w[4] for w in words[:price])
        if not (clean:=heading(name)) or len(clean.split())>10:
            continue
        yield category,clean,{"price_text":words[price][4]+" "+words[price+1][4],
                              "row_text":" ".join(w[4] for w in words[price+2:]),"coordinate_y":round(y,1)}


def candidates(sid,pdf,expected):
    race_names = {e.page:f"race:mpmm-{slug(e.title)}" for e in expected
                  if e.category=="race" and not normalized(e.title).startswith("atributos")}
    titles = title_references(sid)
    for page in pdf:
        p = page.number+1
        items = list(lines(page))
        cols = list(columns(page,items))
        relevant_creature = ((sid=="mm" and 13<=p<=351) or (sid=="mpmm" and p>=38)
                             or (sid=="phb" and 306<=p<=313) or (sid=="tce" and 14<=p<=119))
        if relevant_creature:
            profiles = [(col,stat,i) for col in cols for stat,i in statistics(col,sid)]
            for col,data,i in profiles:
                if len(profiles)==1 and col is cols[0] and sid in {"mm","mpmm"}:
                    other = cols[1]
                    start = next((j for j,(_,line,_,_) in enumerate(other) if phase_title(line)),None)
                    if start is not None and other[start][0][1]>col[i][0][1]-100:
                        for k,actions in creature_actions(other[start:],sid,left=other[start][0][0]).items():
                            data[k] = data.get(k,[])+actions
                yield p,"creature",data,"pdf-profile-layout"
        if ((sid=="dmg" and 152<=p<=235) or (sid=="xge" and 136<=p<=146) or
                (sid=="tce" and 119<=p<=149)):
            for col in cols:
                for data in magic_geometry(col):
                    yield p,"magic_item",data,"pdf-item-rarity-layout"
        if sid in {"phb","xge","tce"} and ((sid=="phb" and 213<=p<=291) or
                (sid=="xge" and 150<=p<=174) or (sid=="tce" and 105<=p<=120)):
            for col in cols:
                for data in spell_blocks(col):
                    if data.get("components") and data.get("range") and data.get("casting_time"):
                        yield p,"spell",data,"pdf-spell-layout"
        for category,name,fields in category_headings(sid,p,items):
            yield p,category,{"name":name,**fields},"pdf-font-heading"
        if sid=="tce" and 14<=p<=79:
            for _,text,points,font in items:
                official = titles.get(title_key(text))
                if official and official[-1] and font in {"Fd370729","Fd35136","Fd56185","Fd461958","Fd336558"}:
                    yield p,"subclass",{"name":official[0],"parent_entity":"class:"+official[-1]},"pdf-subclass-heading"
        race = race_names.get(p)
        if ((sid=="phb" and 20<=p<=46) or (sid=="mpmm" and 7<=p<=37 and race)):
            for data in racial_traits(sid,p,cols,race):
                yield p,"racial_trait",data,"pdf-race-trait"
        if sid in {"phb","dmg","xge","tce"}:
            for col in cols:
                for category,name,data in bounded_headings(col,sid,p,expected):
                    yield p,category,{"name":name,**data},"pdf-labelled-section"
        for category,name,fields in equipment_rows(sid,p,page):
            yield p,category,{"name":name,**fields},"pdf-price-table-layout"
        for bbox,line,points,font in items:
            if re.fullmatch(r"d(?:4|6|8|10|12|20|100)",line,re.I):
                possible = [t for b,t,s,_ in items if 2<bbox[1]-b[1]<=28 and abs(b[0]-bbox[0])<=16
                            and heading(t) and t.isupper() and 4<=len(t)<=85]
                if possible:
                    yield p,"table",{"name":possible[-1].title(),"die":line.lower(),"coordinate_y":round(bbox[1],1)},"pdf-dice-table-header"
    if sid=="phb":
        display = {"barbarian":"Bárbaro","bard":"Bardo","warlock":"Brujo","cleric":"Clérigo","druid":"Druida",
                   "ranger":"Explorador","fighter":"Guerrero","sorcerer":"Hechicero","wizard":"Mago",
                   "monk":"Monje","paladin":"Paladín","rogue":"Pícaro"}
        for cid,n in CLASS_PAGES.items():
            for page,payload in progression(pdf,cid,n):
                yield page,"progression",{"name":f"{display[cid]} · nivel {payload['level']}",**payload},"pdf-class-table"
    if sid=="xge":
        for cid,title in xanathar_subclasses(pdf[7]):
            if title=="Colegio de Jos Susurros":
                title="Colegio de los Susurros"
            title = titles.get(title_key(title),[title])[0]
            yield 8,"subclass",{"name":title,"parent_entity":f"class:{cid}","list_locator":True},"pdf-subclass-table"
    # Headings in chapter indexes contribute locators only. Profile indexes must be validated in-body.
    for entry in expected:
        if entry.category in {"creature","class","race","spell","magic_item"}:
            continue
        yield entry.page,entry.category,{"name":entry.title,"chapter":entry.chapter,
                                        "inventory_kind":"heading"},"pdf-index-heading"


def similar_on_page(name,choices):
    if not choices:
        return None
    key = title_key(name)
    exact = {eid for text,eid in choices if key==title_key(text)}
    if len(exact)==1:
        return next(iter(exact))
    if exact or len(key)<5:
        return None
    ranks = sorted((SequenceMatcher(None,key,title_key(text)).ratio(),eid) for text,eid in choices
                   if title_key(text)[:2]==key[:2])
    if ranks and ranks[-1][0]>=.88 and (len(ranks)==1 or ranks[-1][0]-ranks[-2][0]>=.10):
        return ranks[-1][1]
    return None


def review_manual(db,index,sid):
    doc = decode(NORMALIZED/"documents"/f"{sid}.json")
    file = doc["file"]
    if sha(ROOT/file)!=doc["sha256"]:
        raise ValueError(f"{sid}: cambió el PDF. Actualiza la extracción base.")
    batch = Batch(sid)
    old = defaultdict(list)
    edition_names = defaultdict(set)
    old_payloads = {}
    for row in db.execute("""SELECT v.entity_id,e.category,v.page,l.name,v.payload
          FROM entity_version v JOIN entity e ON e.id=v.entity_id
          LEFT JOIN label l ON l.version_id=v.id AND l.role='name'
          WHERE v.active AND v.source_id=? AND v.external_id NOT LIKE '01b:%'""",(sid,)):
        if row["name"]:
            old[row["category"],row["page"]].append((row["name"],row["entity_id"]))
            edition_names[row["category"],title_key(row["name"])].add(row["entity_id"])
        old_payloads[row["entity_id"],row["page"]] = json.loads(row["payload"])
    with pymupdf.open(ROOT/file) as pdf:
        expected = list(inventory(sid,doc,pdf))
        seen = set()
        for page,cat,data,method in candidates(sid,pdf,expected):
            name = data["name"].strip()
            parent = data.get("parent_entity")
            source_key = f"{cat}:{slug(name)}:p{page}" + (f":{slug(parent)}" if parent else "")
            if source_key in seen or len(slug(name))<2:
                continue
            seen.add(source_key)
            eid = similar_on_page(name,old[cat,page])
            if not eid and cat=="subclass" and sid in {"xge","tce"}:
                prior = edition_names[cat,title_key(name)]
                if len(prior)==1:
                    eid = next(iter(prior))
            if not eid and sid not in {"mpmm","tce"} and cat in {"spell","condition","race","subclass","tool","weapon","armor","magic_item"}:
                eid = index.lookup("es",cat,name)
            canonical_target = data.pop("canonical",None)
            if canonical_target and (not eid or cat in {"racial_trait","disease"}):
                eid = canonical_target
            if not eid and cat=="progression":
                eid = f"progression:{data['class']['index']}-{data['level']}"
            eid = eid or f"{cat}:{sid}-{slug(name)}"
            before = old_payloads.get((eid,page),{})
            if not before and all(key in {"name","chapter","inventory_kind"} for key in data):
                continue
            useful = {k:v for k,v in data.items() if k not in {"name","chapter","inventory_kind"} and v!=before.get(k)}
            if not useful and before:
                continue
            links = []
            if cat=="progression":
                links.append(linked("$.class",f"class:{data['class']['index']}"))
            if parent:
                links.append(linked("$.parent",parent))
            if cat=="creature":
                for action in data.get("special_abilities",[]):
                    if "conjuro" not in normalized(action.get("name","")):
                        continue
                    for j,portion in enumerate(re.split(r"[:,;]",action.get("local_text",""))):
                        if match:=index.lookup("es","spell",portion.strip().strip(".")):
                            links.append(linked(f"$.innate_spell[{j}]",match))
            batch.add(eid,source_key,file,data,name,lang="es",links=links,page=page,
                      printed=doc["pages"][page-1][1],method=method)
        if sid=="tce":
            titles = title_references(sid)
            present = {title_key(r.name) for r in batch.records if r.category=="subclass" and r.name}
            for entry in expected:
                key = title_key(entry.title)
                if key in present or key not in titles or not titles[key][-1]:
                    continue
                title,_,parent = titles[key]
                eid = f"subclass:tce-{slug(title)}"
                batch.add(eid,f"indexed-subclass:{key}",file,{"name":title,"list_locator":True},
                          title,lang="es",links=[linked("$.parent",f"class:{parent}")],page=entry.page,
                          printed=doc["pages"][entry.page-1][1],method="pdf-verified-contents")
                present.add(key)
        if sid in {"mm","mpmm"}:
            sections = set()
            for p,eid,name,phase,fragments in lair_sections(pdf,sid,edition_names,old):
                key = f"lair:{eid}:{phase}:p{p}"
                if key in sections:
                    continue
                sections.add(key)
                batch.add(eid,key,file,{"name":name,phase:fragments,"extraction_limits":["lair_section_unreviewed"]},
                          lang="es",page=p,printed=doc["pages"][p-1][1],method="pdf-lair-section")
    return batch,expected
