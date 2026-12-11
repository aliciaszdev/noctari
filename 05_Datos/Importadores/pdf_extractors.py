"""Extractores documentales. Cada valor apunta a las líneas que lo sustentan."""
import re
from collections import defaultdict
from dataclasses import dataclass, field

from common import normalized
from documents import SIZE, SPELL_SCHOOL
from manual_review import (
    ABILITIES, BG, CLASS_NAMES, CLASS_PAGES, MAGIC_SUBTITLE, RACE_CHAPTER, RARITY, SUBRACES,
    phase_title, stat_field,
)
from pdf_layout import body_lines, paragraphs
from pdf_text_review import clean_title, distance_mentions, normalize_operands, semantic_mentions

VERSION = "1.3"
HEADER = {"tiempo de lanzamiento":"casting_time","alcance":"range","componentes":"components","duracion":"duration"}
FORMULA = re.compile(r"(?<![\w\d])(?:[1-9]\d*)\s*d\s*(?:[1-9]\d*)(?:\s*[+−-]\s*\d+)?(?![\w\d])",re.I)
BROKEN_DIE = re.compile(r"\b(?:[lI][dD]\s*\d+|\d+[dD][lI][oO]|[lI]\s*d\s*[lI][oO])\b")
SCHOOL = dict(zip(("abjuracion","adivinacion","conjuracion","encantamiento","evocacion","ilusion","nigromancia","transmutacion"),
                  ("abjuration","divination","conjuration","enchantment","evocation","illusion","necromancy","transmutation")))
ARMOR = re.compile(r"^clase de armadura\s*[:.]?\s*(\d+)(.*)",re.I)
HEALTH = re.compile(r"^puntos de golpe\s*[:.]?\s*(\d+)(.*)",re.I)
CHALLENGE = re.compile(r"^(desaf[iíl1t]o)\s*[:.]?\s*(\d[\d \tOo]*(?:/\s*\d+)?)(?=\s*(?:[(\[]|$|bonificador\b))"
                       r"(?:\s*[(\[]([\d .]+)\s*PX)?",re.I)
SCORE = re.compile(r"(?<!\d)([1-9](?:[ \t]*\d)?)\s*[(\[{]\s*([+−–-]\s*[\dOo]+)\s*[)\]}]")
ATTACK_LINE = re.compile(r"^(?:ataque (?:con|de) (?:arma|conjuro)\b|[+−-]\d+\s+a impactar\b)", re.I)
GENERAL = {
    "dotes","rasgos de clase","atributos enanos","atributos elficos","equipamiento","equipo","equipo inicial",
    "personalizar un trasfondo","trasfondos","caracteristicas recomendadas","dominios divinos","arquetipos marciales",
    "juramentos sagrados","cambiar tu subclase","herramientas","descripciones de herramientas","creacion rapida",
}
BG_LABEL = {"competencias en habilidades":"skills","competencias con herramientas":"tools","idiomas":"languages",
            "equipo":"equipment","equipo inicial":"equipment","especialidad":"specialty","especialidades":"specialty"}
RULE_TERMS = ("caracteristic","tirada","ventaja","competencia","combate","movimiento","terreno",
              "salto","escalada","natacion","caida","cobertura","vision","iluminacion","sigilo",
              "percepcion","estado","dano","curacion","descanso","concentracion","lanzamiento",
              "exploracion","trampa","veneno","enfermedad","agotamiento","muerte","multiclase")


@dataclass(slots=True)
class Candidate:
    category: str
    name: str
    anchor: object
    kind: str = "entity"
    fields: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)
    context: dict = field(default_factory=dict)
    cells: list = field(default_factory=list)

    def add(self,path,value,blocks,state="extracted"):
        if value is None or value=="" or value==[] or not blocks:
            return
        self.fields[path] = value
        self.evidence[path] = (tuple(dict.fromkeys(blocks)),state)


def heading(b):
    letters = sum(c.isalpha() for c in b.text)
    capitals = sum(c.isupper() for c in b.text)
    return (3<=letters<=86 and len(b.text.split())<=13 and capitals/letters>=.63
            and not b.text.endswith((".",",",";")) and b.kind not in ("chapter","footer"))


def same_region(a,b):
    return a.physical==b.physical and a.region==b.region


def adjoining(a,b,*,spacing=1.75):
    return same_region(a,b) and abs(a.x-b.x)<=14 and 0<=b.y-a.y<=max(a.size,b.size)*spacing


def title_before(rows,end):
    if end<1 or not heading(rows[end-1]):
        return []
    title = [rows[end-1]]
    for previous in reversed(rows[max(0,end-3):end-1]):
        if not (heading(previous) and adjoining(previous,title[0]) and (previous.font==title[0].font
                or previous.flags==title[0].flags)
                and abs(previous.size-title[0].size)<2):
            break
        title.insert(0,previous)
    return title


def make(category,title,kind="entity"):
    raw_title = " ".join(b.text for b in title)
    name = clean_title(raw_title)
    item = Candidate(category,name,title[0],kind)
    item.add("raw_name"," ".join(b.raw.strip() for b in title),title,"found")
    item.add("name",name,title,"reconstructed" if len(title)>1 or title[0].text!=title[0].raw else "extracted")
    if len(title)>1:
        item.flags.append("multiline_title")
    if name!=raw_title:
        item.add("title_reconstruction",{"original":raw_title,"value":name,"rule":"embedded_heading_punctuation",
                                          "confidence":"inferred","review":"pending"},title,"reconstructed")
    return item


def patch_value(item,path,value,reason):
    if path not in item.fields:
        return
    old = item.fields[path]
    blocks,_ = item.evidence[path]
    item.add(path,value,blocks,"reconstructed")
    fixes = item.fields.get("corrections",[])
    item.add("corrections",[*fixes,{"path":path,"original":old,"value":value,"reason":reason,
                                  "confidence":"contrasted"}],blocks,"contrasted")
    if path=="name":
        item.name = value


def numeric_candidates(item,body,*,provenance=None):
    anchors = {(b.physical,b.ordinal,b.box):b for b in (provenance or body)}
    def original(b):
        return anchors[(b.physical,b.ordinal,b.box)]
    formulae, broken, saves, attacks, damage, effects = [],[],[],[],[],[]
    for i,b in enumerate(body):
        if values := FORMULA.findall(b.text):
            formulae.append((b,[re.sub(r"\s+","",s.replace("−","-")) for s in values]))
        if BROKEN_DIE.search(b.text):
            broken.append(b)
        t = normalized(b.text)
        following = body[i+1] if i+1<len(body) else None
        nearby = t + " " + normalized(following.text) if following and adjoining(b,following) else t
        if "tirada de salvacion" in t or "tirada de" in t[-15:]:
            values = re.findall(r"salvacion de (fuerza|destreza|constitucion|inteligencia|sabiduria|carisma)\b",nearby)
            if values:
                saves.append((b,values))
                if following and nearby!=t and not all(s in t for s in values):
                    saves.append((following,values))
        if "tirada de ataque" in t or "ataque de conjuro" in t:
            attacks.append(b)
        found = re.findall(r"(?:dano de |dano (?:de tipo )?)(acido|contundente|cortante|frio|fuego|fuerza|necrotico|perforante|psiquico|radiante|relampago|trueno|veneno)\b",t)
        if found:
            damage.append((b,found))
        if any(s in t for s in ("recupera puntos","desplaz","se mueve","sea empujad","objetivo","criatura que puedas ver",
                                "alcance","radio","cono","cilindro","cubo","esfera")):
            effects.append(b)
    for name,pairs in (("dice_candidates",formulae),("saving_ability_candidates",saves),("damage_type_candidates",damage)):
        if pairs:
            item.add(name,list(dict.fromkeys(value for _,values in pairs for value in values)),
                     [original(b) for b,_ in pairs],"structured")
    if attacks:
        item.add("attack_mentions",[b.text for b in attacks],[original(b) for b in attacks],"found")
    if effects:
        item.add("target_area_effect_mentions",[b.text for b in effects],[original(b) for b in effects],"found")
    if broken:
        item.flags.append("suspect_dice")
        item.add("suspect_dice_lines",[b.text for b in broken],[original(b) for b in broken],"ambiguous")


def content(item,body):
    if not body:
        item.flags.append("body_missing")
        return
    from dataclasses import replace
    clean = []
    changes = []
    for b in body:
        value,edits = normalize_operands(b.text)
        clean.append(replace(b,text=value))
        changes.extend((b,e) for e in edits)
    rendered = paragraphs(clean)
    item.add("paragraphs",rendered,body,"reconstructed")
    if changes:
        item.add("operand_reconstructions",[e for _,e in changes],[b for b,_ in changes],"reconstructed")
    wrapped = [b for b in body if b.text.endswith(("-","­"))]
    item.add("line_break_candidates",[b.text for b in wrapped],wrapped,"found")
    numeric_candidates(item,clean,provenance=body)
    effects = [(raw,e) for raw,b in zip(body,clean) for e in distance_mentions(b.text)]
    item.add("distances",[e for _,e in effects],[b for b,_ in effects],"structured")
    mentions = [entry for text in rendered for entry in semantic_mentions(text)]
    item.add("semantic_mentions",mentions,body,"structured")
    dealt = sorted({entry["damage_type"] for entry in mentions
                    if entry["role"]=="dealt" and "damage_type" in entry})
    item.fields.pop("damage_type_candidates",None)
    item.evidence.pop("damage_type_candidates",None)
    item.add("damage_type_candidates",dealt,body,"structured")
    for path,pattern in (("reference_mentions",r"\b(?:consulta|v[ée]ase|como se describe|conjuro de|ap[ée]ndice)\b"),
                         ("exception_mentions",r"^(?:salvo|excepto|sin embargo|si |cuando )"),
                         ("example_mentions",r"^(?:por ejemplo|ejemplo)")):
        hits = [b for b in body if re.search(pattern,b.text,re.I)]
        item.add(path,[b.text for b in hits],hits,"found")


def reaches_region_edge(rows,index):
    last = rows[index]
    same = [b for b in rows if same_region(b,last)]
    return last==same[-1] and not last.text.endswith((".","?","!","»"))


def span_body(rows,start,end,limit=115,*,trusted_edges=(),nested_headings=()):
    """Cruza un límite únicamente con una señal de continuación legible."""
    picked = []
    uncertain = False
    for i in range(start,min(end,start+limit)):
        b = rows[i]
        if b.kind == "chapter":
            break
        if picked:
            last = picked[-1]
            crossed = not same_region(last,b)
            if crossed:
                editorial_edge = (last.physical,b.physical,b.region) in trusted_edges
                unfinished = last.text.endswith(("-", "­", ",", ":")) or b.text[0].islower()
                next_page_top = (b.physical==last.physical+1 and b.y<120 and last.y>410 and
                                 b.font==last.font and end<len(rows) and same_region(rows[end],b))
                connected = (b.physical-last.physical in (0,1) and not heading(b)
                             and abs(last.size-b.size)<2.1 and (unfinished or next_page_top))
                if not editorial_edge and not connected:
                    uncertain = not heading(b)
                    break
            if heading(b) and not normalized(b.text).startswith(nested_headings) and (
                    b.size>(last.size+2) or not same_region(b,last)):
                break
        picked.append(b)
    boundary_open = bool(picked) and not picked[-1].text.rstrip().endswith((".","?","!","»",")"))
    return picked,uncertain or len(picked)==limit or boundary_open


def find_spells(rows):
    for i,b in enumerate(rows):
        lead,_,_ = b.text.partition(":")
        if normalized(lead)!="tiempo de lanzamiento" or i<2:
            continue
        tier = rows[i-1]
        # A wider type gap is accepted only with the next aligned, labelled header field.
        has_range = (i+1<len(rows) and normalized(rows[i+1].text.partition(":")[0]) in ("alcance","ajcance")
                     and ":" in rows[i+1].text and adjoining(b,rows[i+1]))
        if not adjoining(tier,b,spacing=2 if has_range else 1.75):
            continue
        school = re.search(SPELL_SCHOOL,tier.text,re.I)
        tier_text = re.sub(r"\bnive[/I]\s+(?=[1-9])","nivel ",tier.text,flags=re.I)
        level = re.search(r"\bnivel\s*([1-9])\b|\b([1-9])(?:[º°o.]|\s)*\s*nivel\b",tier_text,re.I)
        if not school or not (level or "truco" in normalized(tier.text)):
            continue
        title = title_before(rows,i-1)
        if title and adjoining(title[-1],tier):
            yield i-len(title)-1,i,title,school[0],int(level[1] or level[2]) if level else 0


def spells(rows,stops=(),*,source=""):
    anchors = list(find_spells(rows))
    for pos,(first,i,title,school,level) in enumerate(anchors):
        item = make("spell",title)
        tier = rows[i-1]
        item.add("level",level,[tier],"structured")
        item.add("school",SCHOOL[normalized(school)],[tier],"structured")
        item.add("ritual","ritual" in normalized(tier.text),[tier],"structured")
        group = {}
        cursor = i
        current = None
        while cursor<min(len(rows),i+16) and same_region(rows[cursor],rows[i]):
            line = rows[cursor]
            head,colon,value = line.text.partition(":")
            label = normalized(head)
            field_name = HEADER.get(label)
            if label=="ajcance" and current=="casting_time" and colon:
                field_name = "range"
                item.add("range_label_original",head,[line],"found")
            if colon and field_name:
                current = field_name
                group[current] = [(line,value.strip())]
                cursor += 1
                if current=="duration":
                    break
            elif current and line.x>=rows[i].x+3 and 0<line.y-rows[cursor-1].y<=line.size*1.6:
                group[current].append((line,line.text))
                cursor += 1
            else:
                break
        for key,pieces in group.items():
            item.add(key," ".join(value for _,value in pieces),[b for b,_ in pieces],
                     "reconstructed" if len(pieces)>1 else "extracted")
        if "duration" in item.fields:
            duration = item.fields["duration"]
            if re.fullmatch(r"[\[l]nstantáne[oa]",duration,re.I):
                patch_value(item,"duration","I"+duration[1:],"Glifo inicial en el valor cerrado de la cabecera Duración.")
            item.add("concentration","concentracion" in normalized(item.fields["duration"]),
                     [b for b,_ in group["duration"]],"structured")
        if "components" in group:
            value = item.fields["components"]
            marks = set(re.findall(r"\b[VSM]\b",value.split("(")[0]))
            sources = [b for b,_ in group["components"]]
            for mark,key in (("V","verbal"),("S","somatic"),("M","material")):
                item.add(key,mark in marks,sources,"structured")
            if currency := re.search(r"\b(\d[\d.]*)\s*(p[ocpmen])\b",value,re.I):
                item.add("material_cost",{"amount":int(currency[1].replace(".","")),"currency":currency[2]},sources,"structured")
            if re.search(r"\bconsume\b",value,re.I):
                item.add("material_consumption_mention",value,sources,"found")
        if len(group)!=4:
            item.kind = "partial"
            item.flags.append("header_incomplete")
        if any(c in item.fields.get("duration","") for c in "[�"):
            item.flags.append("suspect_duration")
        next_heading = anchors[pos+1][0] if pos+1<len(anchors) else len(rows)
        end = min((stop for stop in stops if cursor<=stop<next_heading),default=next_heading)
        desc,uncertain = span_body(rows,cursor,end)
        overlays = []
        for earlier,later in zip(desc,desc[1:]):
            if not same_region(earlier,later):
                continue
            for block,neighbor in ((earlier,later),(later,earlier)):
                vertical = min(block.box[3],neighbor.box[3])-max(block.y,neighbor.y)
                horizontal = min(block.box[2],neighbor.box[2])-max(block.x,neighbor.x)
                neighbor_height = neighbor.box[3]-neighbor.y
                if (neighbor_height>0 and block.box[3]-block.y>neighbor_height*2.7
                        and vertical>=neighbor_height*.65 and horizontal>14):
                    overlays.append(block)
        if overlays:
            item.add("prose_geometry_conflict",True,overlays,"ambiguous")
        if len({b.physical for b in desc})>1:
            item.add("documented_continuation",True,[desc[0],next(b for b in desc if b.physical!=desc[0].physical)],
                     "reconstructed")
        if uncertain:
            item.flags.append("continuation_uncertain")
        higher = next((j for j,b in enumerate(desc) if normalized(b.text).startswith(
            ("a niveles superiores","lanzamiento a niveles superiores","cuando lanzas este conjuro usando"))),None)
        if higher is not None:
            item.add("higher_levels",paragraphs(desc[higher:]),desc[higher:],"reconstructed")
        content(item,desc)
        yield first,item


def find_creatures(rows):
    for i,b in enumerate(rows):
        if not ARMOR.match(b.text) or i<2:
            continue
        possible = [(j,rows[j]) for j in range(max(1,i-5),i)
                    if same_region(rows[j],b) and abs(rows[j].x-b.x)<=14 and 0<=b.y-rows[j].y<=rows[j].size*5.5
                    and (SIZE.search(rows[j].text) or "pequeii" in normalized(rows[j].text))]
        if not possible:
            continue
        sub_no,subtype = possible[-1]
        title = title_before(rows,sub_no)
        hp = next((row for row in rows[i+1:i+5] if same_region(row,b) and HEALTH.match(row.text)),None)
        if title and hp and adjoining(title[-1],subtype):
            yield sub_no-len(title),i,title,subtype,hp


def action_sections(item,rows,*,initial="special_abilities"):
    current = None
    grouped = defaultdict(list)
    phase = initial
    for b in rows:
        if found := phase_title(b.text):
            phase,current = found,None
            continue
        title,dot,body = b.text.partition(".")
        strong = b.flags & 18 or b.font in {"Fd1405789","Fd1517941","Fd1549096","Fd1619818","Fd885424","Fd799996"}
        start = (dot and len(title)<=80 and 1<=len(title.split())<=10 and title[0].isupper() and
                 ":" not in title and not normalized(title).startswith(("impacto","ataque con","ataque de","si ","cuando ")) and
                 (strong or re.search(r"ataque m[uú]ltiple|recarga|lanzamiento de conjuros",title,re.I)))
        if start:
            active = (ATTACK_LINE.match(body.lstrip()) or normalized(title)=="ataque multiple" and
                      re.search(r"\b(?:hace|realiza|efectúa)\b[^.]{0,40}\bataques?\b",body,re.I))
            if phase=="special_abilities" and active:
                phase = "actions"
            current = (title,[b],body.strip())
            grouped[phase].append(current)
        elif current:
            current[1].append(b)
    for key,entries in grouped.items():
        actions = []
        for title,blocks,first in entries:
            text = " ".join([first,*(b.text for b in blocks[1:])]).strip()
            text,changes = normalize_operands(text)
            repaired_title,title_changes = normalize_operands(title)
            action = {"name":repaired_title,"text":text,"dice":[re.sub(r"\s+","",dice) for dice in FORMULA.findall(text)]}
            if changes or title_changes:
                action["reconstructions"] = changes+title_changes
            action["mentions"] = semantic_mentions(text)
            for field_name,pattern in (("save_dc",r"\bCD\s*(\d+)\b"),("to_hit",r"([+-]\d+)\s+a impactar"),
                                       ("recharge",r"\brecarga\s*(\d(?:\s*[-–]\s*\d)?)"),
                                       ("per_day",r"\b(\d+)\s*(?:/\s*d[ií]a|veces? por d[ií]a)")):
                match = re.search(pattern,repaired_title+" "+text,re.I)
                if match:
                    action[field_name] = match[1]
            actions.append(action)
        item.add(key,actions,[b for _,blocks,_ in entries for b in blocks],"structured")


_ABILITY_HEADER = {"fue","des","con","int","sab","car"}


def ability_labels(text):
    parts = normalized(text).split()
    return bool(parts) and set(parts)<=_ABILITY_HEADER


def creatures(rows,stops=(),*,source=""):
    anchors = list(find_creatures(rows))
    for pos,(first,i,title,subtype,hp) in enumerate(anchors):
        armor = ARMOR.match(rows[i].text)
        raw_hp = HEALTH.match(hp.text)
        scaled = any(re.search(r"nivel del conjuro|solo tierra|solo aire",b.text,re.I) for b in (rows[i],hp))
        size_marker = SIZE.search(subtype.text)
        object_type = bool(size_marker and
                           normalized(subtype.text[:size_marker.start()]).replace(" ","") in ("objeto","maquina"))
        item = make("summon" if scaled else "equipment" if object_type else "creature",title,
                    "component" if scaled else "entity")
        subtitle_lines = [b for b in rows[first+len(title):i] if same_region(b,subtype)
                          and abs(b.size-subtype.size)<2 and abs(b.x-subtype.x)<12]
        header_type = " ".join(paragraphs(subtitle_lines))
        item.add("size_and_type",header_type,subtitle_lines)
        # A subtype can contain commas inside parentheses in MPMM.
        pair = re.split(r",\s*(?![^()]*\))",header_type,maxsplit=1)
        type_text,alignment = pair[0],pair[1] if len(pair)>1 else ""
        size = SIZE.search(type_text)
        item.add("type",type_text.strip(),subtitle_lines)
        item.add("size",size[0] if size else None,subtitle_lines)
        item.add("alignment",alignment.strip(),subtitle_lines)
        item.add("armor_class",rows[i].text.split(":",1)[-1].strip() if scaled else int(armor[1]),[rows[i]],"structured")
        item.add("armor_detail",armor[2].strip(),[rows[i]])
        item.add("hit_points",hp.text.split(":",1)[-1].strip() if scaled else int(raw_hp[1]),[hp],"structured")
        if dice := FORMULA.search(raw_hp[2]):
            item.add("hit_dice",re.sub(r"\s+","",dice[0]),[hp],"structured")
        next_heading = anchors[pos+1][0] if pos+1<len(anchors) else len(rows)
        end = min((stop for stop in stops if i<stop<next_heading),default=next_heading)
        bounded = []
        joined_actions = False
        reached_phase = False
        for index in range(i+1,min(end,i+180)):
            b = rows[index]
            reached_phase = reached_phase or bool(phase_title(b.text))
            if b.physical>hp.physical:
                break
            if b.region!=hp.region and not joined_actions:
                upcoming = rows[index:min(index+28,end)]
                phase_available = any(same_region(b,k) and phase_title(k.text) in ("actions","legendary_actions","reactions")
                                      for k in upcoming)
                if phase_available and (phase_title(b.text) or re.match(r"^[A-ZÁÉÍÓÚÑ][^.]{2,45}\.\s",b.text)):
                    joined_actions = True
                elif phase_available:
                    continue
                else:
                    break
            if reached_phase and heading(b) and not ability_labels(b.text) and b.size>subtype.size+4 and not phase_title(b.text):
                break
            bounded.append(b)
        after = []
        scores = []
        in_actions = False
        previous_field = None
        for b in bounded:
            field_name,value = stat_field(b.text)
            label,_,raw_value = b.text.partition(":")
            normal_label = normalized(label)
            if ":" in b.text and not field_name:
                for prefixes,key in (
                    (("vulnerabilidad","vulnerabilidades"),"damage_vulnerabilities"),
                    (("resistencia","resistencias"),"damage_resistances"),
                    (("inmunidad a estados","inmunidades a estados"),"condition_immunities"),
                    (("inmunidad","inmunidades"),"damage_immunities"),
                ):
                    if normal_label.startswith(prefixes):
                        field_name,value = key,raw_value.strip()
                        break
            if field_name and not in_actions:
                # The proficiency bonus sometimes shares the challenge line.
                item.add(field_name,value,[b])
                previous_field = (field_name,b)
                if field_name=="senses_text":
                    if passive := re.search(r"percepci[oó]n pasiva\s*(\d+)",value,re.I):
                        item.add("passive_perception",int(passive[1]),[b],"structured")
            found = CHALLENGE.match(b.text)
            if found:
                observed = re.sub(r"\s","",found[2])
                number = observed.translate(str.maketrans("Oo","00"))
                numerator,slash,denominator = number.partition("/")
                if not slash or int(denominator)>0:
                    item.add("challenge_rating",int(numerator)/int(denominator or "1"),[b],"structured")
                if found[3]:
                    item.add("xp",int(re.sub(r"\D","",found[3])),[b],"structured")
                if normalized(found[1])!="desafio":
                    item.add("challenge_label_original",found[1],[b],"found")
                if number!=found[2].strip():
                    item.add("challenge_operand_original",found[2].strip(),[b],"found")
                in_actions = True
                continue
            if bonus := re.search(r"bonificador por competencia\s*:\s*[+]?(\d+)\b",b.text,re.I):
                item.add("proficiency_bonus",int(bonus[1]),[b],"structured")
            if not in_actions:
                if (previous_field and b.x>previous_field[1].x+3 and 0<b.y-previous_field[1].y<b.size*1.6
                    and not field_name and not SCORE.search(b.text) and not phase_title(b.text) and not ability_labels(b.text)):
                    key,_ = previous_field
                    old_blocks,_ = item.evidence[key]
                    item.add(key,item.fields[key]+" "+b.text,[*old_blocks,b],"reconstructed")
                    previous_field = (key,b)
                for position,match in enumerate(SCORE.finditer(b.text)):
                    scores.append((b.x+position*.01,b,match[1],match[2],match[0]))
                if ability_labels(b.text):
                    previous_field = None
            if phase_title(b.text) or in_actions:
                in_actions = True
                after.append(b)
        if len(scores)==6:
            observations = []
            for key,(_,b,score_raw,modifier_raw,original) in zip(ABILITIES,sorted(scores,key=lambda value:value[0])):
                score = int("".join(score_raw.split()))
                modifier = "".join(modifier_raw.split())
                reconstructed = score_raw != str(score) or modifier[-1:] in ("o","O")
                if modifier[-1:] in ("o","O") and len(modifier)==2:
                    modifier = modifier[0]+"0"
                if not modifier[1:].isdigit() or not 1<=score<=30:
                    item.flags.append("ability_modifier_ambiguous")
                    item.add(f"abilities.{key}",{"score":score,"modifier_original":modifier_raw},[b],"ambiguous")
                else:
                    number = int(modifier.replace("−","-").replace("–","-"))
                    pair = {"score":score,"modifier":number}
                    if number!=(score-10)//2:
                        item.flags.append("ability_modifier_mismatch")
                        item.add(f"abilities.{key}",pair,[b],"ambiguous")
                    else:
                        item.add(f"abilities.{key}",pair,[b],"reconstructed" if reconstructed else "structured")
                    if reconstructed:
                        observations.append(({"path":f"abilities.{key}","original":original,"value":pair,
                                              "rule":"stat_grid_numeric_glyph"},b))
            if observations:
                item.add("ability_reconstructions",[record for record,_ in observations],
                         [b for _,b in observations],"reconstructed")
        else:
            item.flags.append("ability_grid_incomplete")
        if "challenge_rating" not in item.fields and not scaled and not object_type:
            item.flags.append("challenge_not_found")
        if object_type:
            item.flags.append("object_stat_block")
        if joined_actions and any(b.region!=hp.region for b in after):
            item.add("documented_panel_continuation",True,[title[0],next(b for b in after if b.region!=hp.region)],
                     "reconstructed")
        action_sections(item,after)
        numeric_candidates(item,bounded)
        action_damage = {m["damage_type"] for key in ("actions","legendary_actions","bonus_actions","reactions")
                         for a in item.fields.get(key,[]) for m in a.get("mentions",[])
                         if m["role"]=="dealt" and "damage_type" in m}
        if action_damage:
            item.add("damage_type_candidates",sorted(action_damage),after,"structured")
        item.add("distances",[entry for b in bounded for entry in distance_mentions(b.text)],bounded,"structured")
        if scaled:
            item.add("scaling_mentions",[b.text for b in bounded if "nivel" in normalized(b.text)],bounded,"found")
        if not after:
            item.flags.append("actions_not_isolated")
        yield first,item


def magic_items(rows,stops=()):
    anchors = []
    for i,b in enumerate(rows):
        match = RARITY.search(re.sub(r"\)\.\s+", "), ",b.text))
        if not match or not MAGIC_SUBTITLE.match(b.text):
            continue
        near = [(j,previous) for j,previous in enumerate(rows[max(0,i-8):i],max(0,i-8))
                if adjoining(previous,b) and heading(previous)]
        if not near:
            continue
        last,_ = near[-1]
        title = title_before(rows,last+1)
        if title and adjoining(title[-1],b):
            anchors.append((i,rows.index(title[0]),title,match))
    for pos,(i,start,title,match) in enumerate(anchors):
        item = make("magic_item",title)
        item.add("item_group",rows[i].text[:match.start()].strip(", "),[rows[i]])
        item.add("rarity",match[1],[rows[i]])
        meta = [rows[i]]
        cursor = i+1
        while cursor<len(rows) and len(meta)<4 and adjoining(meta[-1],rows[cursor]):
            complete = " ".join(b.text for b in meta)
            if complete.count("(")<=complete.count(")") and not rows[cursor].text.startswith("(requiere"):
                break
            if heading(rows[cursor]):
                break
            meta.append(rows[cursor])
            cursor += 1
        subtitle_text = " ".join(b.text for b in meta)
        header_says = normalized(subtitle_text)
        if "no requiere sintonizaci" in header_says:
            item.add("attunement","not_required",meta,"structured")
        elif "requiere sintonizaci" in header_says:
            item.add("attunement","required",meta,"structured")
            item.add("attunement_mentioned",True,meta,"structured")
            if "sintonizacion con" in header_says or "sintonizacion por" in header_says:
                item.add("attunement_requirements",subtitle_text,meta,"extracted")
        else:
            item.add("attunement","pending",meta,"pending")
        item.add("subtitle",subtitle_text,meta,"reconstructed" if len(meta)>1 else "extracted")
        end = anchors[pos+1][1] if pos+1<len(anchors) else len(rows)
        end = min((stop for stop in stops if i<stop<end),default=end)
        if cursor>=end:
            body,uncertain = [],True
        else:
            # Illustration labels on a text-and-image page may be emitted in
            # the same region as the profile. Test left alignment locally.
            prose = [b for b in rows[cursor:end]
                     if (not same_region(b,rows[i]) or abs(b.x-rows[i].x)<=40)
                     and not (b.size<rows[i].size*.76 and heading(b))]
            body,uncertain = span_body(prose,0,len(prose),115)
        desc = body
        if uncertain:
            item.flags.append("continuation_uncertain")
        content(item,desc)
        for key,phrase in (("charge_mentions","carga"),("activation_mentions","accion"),("curse_mentions","maldicion"),
                           ("sentience_mentions","inteligente"),("restriction_mentions","requisito")):
            hits = [b for b in desc if phrase in normalized(b.text)]
            item.add(key,[b.text for b in hits],hits,"found")
        yield start,item
