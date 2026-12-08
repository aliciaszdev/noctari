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

VERSION = "1.0"
HEADER = {"tiempo de lanzamiento":"casting_time","alcance":"range","componentes":"components","duracion":"duration"}
FORMULA = re.compile(r"(?<![\w\d])(?:[1-9]\d*)\s*d\s*(?:[1-9]\d*)(?:\s*[+−-]\s*\d+)?(?![\w\d])",re.I)
BROKEN_DIE = re.compile(r"\b(?:[lI][dD]\s*\d+|\d+[dD][lI][oO]|[lI]\s*d\s*[lI][oO])\b")
SCHOOL = dict(zip(("abjuracion","adivinacion","conjuracion","encantamiento","evocacion","ilusion","nigromancia","transmutacion"),
                  ("abjuration","divination","conjuration","enchantment","evocation","illusion","necromancy","transmutation")))
ARMOR = re.compile(r"^clase de armadura\s*[:.]?\s*(\d+)(.*)",re.I)
HEALTH = re.compile(r"^puntos de golpe\s*[:.]?\s*(\d+)(.*)",re.I)
CHALLENGE = re.compile(r"^desaf[ií]o\s*[:.]?\s*(\d+(?:\s*/\s*\d+)?)(?:\s*[(\[]([\d .]+)\s*PX)?",re.I)
SCORE = re.compile(r"(?<!\d)([1-9]\d?)\s*[(\[{]\s*([+−–-]\s*[\dOo]+)\s*[)\]}]")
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
    return (3<=letters<=86 and len(b.text.split())<=13 and b.text.isupper()
            and not b.text.endswith((".",",",";")) and b.kind not in ("chapter","footer"))


def same_region(a,b):
    return a.physical==b.physical and a.region==b.region


def adjoining(a,b):
    return same_region(a,b) and abs(a.x-b.x)<=14 and 0<=b.y-a.y<=max(a.size,b.size)*1.75


def title_before(rows,end):
    if end<1 or not heading(rows[end-1]):
        return []
    title = [rows[end-1]]
    for previous in reversed(rows[max(0,end-3):end-1]):
        if not (heading(previous) and adjoining(previous,title[0]) and previous.font==title[0].font
                and abs(previous.size-title[0].size)<2):
            break
        title.insert(0,previous)
    return title


def make(category,title,kind="entity"):
    name = " ".join(b.text for b in title)
    item = Candidate(category,name,title[0],kind)
    item.add("raw_name"," ".join(b.raw.strip() for b in title),title,"found")
    item.add("name",name,title,"reconstructed" if len(title)>1 or title[0].text!=title[0].raw else "extracted")
    if len(title)>1:
        item.flags.append("multiline_title")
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


def numeric_candidates(item,body):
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
                     [b for b,_ in pairs],"structured")
    if attacks:
        item.add("attack_mentions",[b.text for b in attacks],attacks,"found")
    if effects:
        item.add("target_area_effect_mentions",[b.text for b in effects],effects,"found")
    if broken:
        item.flags.append("suspect_dice")
        item.add("suspect_dice_lines",[b.text for b in broken],broken,"ambiguous")


def content(item,body):
    if not body:
        item.flags.append("body_missing")
        return
    item.add("paragraphs",paragraphs(body),body,"reconstructed")
    wrapped = [b for b in body if b.text.endswith(("-","­"))]
    item.add("line_break_candidates",[b.text for b in wrapped],wrapped,"found")
    numeric_candidates(item,body)
    for path,pattern in (("reference_mentions",r"\b(?:consulta|v[ée]ase|como se describe|conjuro de|ap[ée]ndice)\b"),
                         ("exception_mentions",r"^(?:salvo|excepto|sin embargo|si |cuando )"),
                         ("example_mentions",r"^(?:por ejemplo|ejemplo)")):
        hits = [b for b in body if re.search(pattern,b.text,re.I)]
        item.add(path,[b.text for b in hits],hits,"found")


def reaches_region_edge(rows,index):
    last = rows[index]
    same = [b for b in rows if same_region(b,last)]
    return last==same[-1] and not last.text.endswith((".","?","!","»"))


def span_body(rows,start,end,limit=115,*,trusted_edges=()):
    """Cruza un límite únicamente con una señal de continuación legible."""
    picked = []
    uncertain = False
    for i in range(start,min(end,start+limit)):
        b = rows[i]
        if picked:
            last = picked[-1]
            if not same_region(last,b):
                editorial_edge = (last.physical,b.physical,b.region) in trusted_edges
                connected = (b.physical-last.physical in (0,1) and reaches_region_edge(rows,i-1)
                             and not heading(b) and abs(last.size-b.size)<2.1
                             and (b.text[0].islower() or last.text.endswith(("-", "­", ",", ":"))))
                if not editorial_edge and not connected:
                    uncertain = not heading(b)
                    break
            if heading(b) and (b.size>(last.size+2) or not same_region(b,last)):
                break
        picked.append(b)
    return picked,uncertain or len(picked)==limit


def find_spells(rows):
    for i,b in enumerate(rows):
        lead,_,_ = b.text.partition(":")
        if normalized(lead)!="tiempo de lanzamiento" or i<2 or not adjoining(rows[i-1],b):
            continue
        tier = rows[i-1]
        school = re.search(SPELL_SCHOOL,tier.text,re.I)
        level = re.search(r"\bnivel\s*([1-9])\b|\b([1-9])(?:[º°o.]|\s)*\s*nivel\b",tier.text,re.I)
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
            field_name = HEADER.get(normalized(head))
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
        edge_map = {("phb","deseo",235):((235,236,0),),
                    ("phb","polimorfar",269):((269,270,0),)}
        edges = edge_map.get((source,normalized(item.name),item.anchor.physical),())
        desc,uncertain = span_body(rows,cursor,end,trusted_edges=edges)
        if edges and len({b.physical for b in desc})>1:
            item.add("documented_continuation",True,[desc[0],*(b for b in desc if b.physical!=desc[0].physical)][:2],
                     "contrasted")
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
        subtype = rows[i-1]
        if not same_region(subtype,b) or abs(subtype.x-b.x)>14 or not 0<=b.y-subtype.y<=subtype.size*3.55:
            continue
        title = title_before(rows,i-1)
        hp = next((row for row in rows[i+1:i+5] if same_region(row,b) and HEALTH.match(row.text)),None)
        if title and hp and adjoining(title[-1],subtype) and (SIZE.search(subtype.text) or "pequeii" in normalized(subtype.text)):
            yield i-len(title)-1,i,title,subtype,hp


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
            current = (title,[b],body.strip())
            grouped[phase].append(current)
        elif current:
            current[1].append(b)
    for key,entries in grouped.items():
        actions = []
        for title,blocks,first in entries:
            text = " ".join([first,*(b.text for b in blocks[1:])]).strip()
            action = {"name":title,"text":text,"dice":[re.sub(r"\s+","",dice) for dice in FORMULA.findall(text)]}
            for field_name,pattern in (("save_dc",r"\bCD\s*(\d+)\b"),("to_hit",r"([+-]\d+)\s+a impactar"),
                                       ("recharge",r"\brecarga\s*(\d(?:\s*[-–]\s*\d)?)"),
                                       ("per_day",r"\b(\d+)\s*(?:/\s*d[ií]a|veces? por d[ií]a)")):
                match = re.search(pattern,title+" "+text,re.I)
                if match:
                    action[field_name] = match[1]
            actions.append(action)
        item.add(key,actions,[b for _,blocks,_ in entries for b in blocks],"structured")


def creatures(rows,stops=(),*,source=""):
    anchors = list(find_creatures(rows))
    for pos,(first,i,title,subtype,hp) in enumerate(anchors):
        armor = ARMOR.match(rows[i].text)
        raw_hp = HEALTH.match(hp.text)
        scaled = any(re.search(r"nivel del conjuro|solo tierra|solo aire",b.text,re.I) for b in (rows[i],hp))
        object_type = normalized(subtype.text).startswith(("objeto ","maquina "))
        item = make("summon" if scaled else "equipment" if object_type else "creature",title,
                    "component" if scaled else "entity")
        item.add("size_and_type",subtype.text,[subtype])
        # A subtype can contain commas inside parentheses in MPMM.
        pair = re.split(r",\s*(?![^()]*\))",subtype.text,maxsplit=1)
        type_text,alignment = pair[0],pair[1] if len(pair)>1 else ""
        size = SIZE.search(type_text)
        item.add("type",type_text.strip(),[subtype])
        item.add("size",size[0] if size else None,[subtype])
        item.add("alignment",alignment.strip(),[subtype])
        item.add("armor_class",rows[i].text.split(":",1)[-1].strip() if scaled else int(armor[1]),[rows[i]],"structured")
        item.add("armor_detail",armor[2].strip(),[rows[i]])
        item.add("hit_points",hp.text.split(":",1)[-1].strip() if scaled else int(raw_hp[1]),[hp],"structured")
        if dice := FORMULA.search(raw_hp[2]):
            item.add("hit_dice",re.sub(r"\s+","",dice[0]),[hp],"structured")
        next_heading = anchors[pos+1][0] if pos+1<len(anchors) else len(rows)
        end = min((stop for stop in stops if i<stop<next_heading),default=next_heading)
        # A neighbouring panel only belongs to the creature when the boundary is explicit.
        bounded = []
        continued_panel = source=="mm" and hp.physical==14 and normalized(item.name)=="aboleth"
        right_actions = source=="mpmm" and hp.physical==102 and normalized(item.name)=="consorte predilecto drow"
        joined_actions = False
        reached_phase = False
        for b in rows[i+1:min(end,i+180)]:
            reached_phase = reached_phase or bool(phase_title(b.text))
            if b.physical>hp.physical:
                break
            if b.region!=hp.region and not continued_panel:
                if right_actions:
                    joined_actions = joined_actions or phase_title(b.text)=="actions"
                    if not joined_actions:
                        continue
                elif not phase_title(b.text):
                    break
            if reached_phase and heading(b) and b.size>subtype.size+4 and not phase_title(b.text):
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
                number = re.sub(r"\s","",found[1])
                numerator,slash,denominator = number.partition("/")
                if not slash or int(denominator)>0:
                    item.add("challenge_rating",int(numerator)/int(denominator or "1"),[b],"structured")
                if found[2]:
                    item.add("xp",int(re.sub(r"\D","",found[2])),[b],"structured")
                in_actions = True
                continue
            if bonus := re.search(r"bonificador por competencia\s*:\s*[+]?(\d+)\b",b.text,re.I):
                item.add("proficiency_bonus",int(bonus[1]),[b],"structured")
            if not in_actions:
                if (previous_field and b.x>previous_field[1].x+3 and 0<b.y-previous_field[1].y<b.size*1.6
                    and not field_name and not SCORE.search(b.text) and not phase_title(b.text)):
                    key,_ = previous_field
                    old_blocks,_ = item.evidence[key]
                    item.add(key,item.fields[key]+" "+b.text,[*old_blocks,b],"reconstructed")
                    previous_field = (key,b)
                for position,(score,sign) in enumerate(SCORE.findall(b.text)):
                    scores.append((b.x+position*.01,b,int(score),sign.strip().replace(" ","")))
            if phase_title(b.text) or in_actions:
                in_actions = True
                after.append(b)
        if len(scores)==6:
            for key,(_,b,score,modifier) in zip(ABILITIES,sorted(scores,key=lambda value:value[0])):
                if modifier[-1:] in ("o","O") or not 1<=score<=30:
                    item.flags.append("ability_modifier_ambiguous")
                else:
                    number = int(modifier.replace("−","-").replace("–","-"))
                    if number!=(score-10)//2:
                        item.flags.append("ability_modifier_mismatch")
                    else:
                        item.add(f"abilities.{key}",{"score":score,"modifier":number},[b],"structured")
        else:
            item.flags.append("ability_grid_incomplete")
        if "challenge_rating" not in item.fields and not scaled and not object_type:
            item.flags.append("challenge_not_found")
        if object_type:
            item.flags.append("object_stat_block")
        if (continued_panel or joined_actions) and any(b.region!=hp.region for b in after):
            item.add("documented_panel_continuation",True,[title[0],next(b for b in after if b.region!=hp.region)],
                     "contrasted")
        action_sections(item,after)
        numeric_candidates(item,bounded)
        if scaled:
            item.add("scaling_mentions",[b.text for b in bounded if "nivel" in normalized(b.text)],bounded,"found")
        if not after:
            item.flags.append("actions_not_isolated")
        yield first,item


def magic_items(rows,stops=()):
    anchors = []
    for i,b in enumerate(rows):
        match = RARITY.search(b.text)
        if not match or not MAGIC_SUBTITLE.match(b.text):
            continue
        title = title_before(rows,i)
        if title and adjoining(title[-1],b):
            anchors.append((i,title,match))
    for pos,(i,title,match) in enumerate(anchors):
        item = make("magic_item",title)
        item.add("item_group",rows[i].text[:match.start()].strip(", "),[rows[i]])
        item.add("rarity",match[1],[rows[i]])
        item.add("attunement_mentioned","sintonizaci" in normalized(rows[i].text),[rows[i]],"structured")
        end = anchors[pos+1][0]-len(anchors[pos+1][1]) if pos+1<len(anchors) else len(rows)
        end = min((stop for stop in stops if i<stop<end),default=end)
        desc,uncertain = span_body(rows,i+1,end,80)
        if uncertain:
            item.flags.append("continuation_uncertain")
        content(item,desc)
        for key,phrase in (("charge_mentions","carga"),("activation_mentions","accion"),("curse_mentions","maldicion"),
                           ("sentience_mentions","inteligente"),("restriction_mentions","requisito")):
            hits = [b for b in desc if phrase in normalized(b.text)]
            item.add(key,[b.text for b in hits],hits,"found")
        yield i-len(title),item
