"""Reconstrucción de opciones y secciones con contexto editorial."""
import re

from common import normalized
from manual_review import CLASS_NAMES, CLASS_PAGES, RACE_CHAPTER, SUBRACES, BG
from pdf_extractors import BG_LABEL, GENERAL, RULE_TERMS, adjoining, content, heading, make, patch_value, span_body
from pdf_layout import paragraphs

FEAT_RANGES = {"phb":(167,172),"tce":(80,83),"xge":(74,76)}
SUBCLASS_PREFIXES = ("colegio de","circulo de","dominio de","senda de","senda del","juramento de",
                     "arquetipo de","orden de","maestro de batalla","caballero arcano")
CLASS_FIELD = {
    "dados de golpe":"hit_dice","puntos de golpe a nivel 1":"initial_hp","puntos de golpe a niveles superiores":"hp_per_level",
    "armadura":"armor_proficiency","armaduras":"armor_proficiency","armas":"weapon_proficiency",
    "herramientas":"tool_proficiency","tiradas de salvacion":"saving_throws","habilidades":"skills","idiomas":"languages",
}
RACE_FIELD = {
    "tamano":"size","velocidad":"speed","incremento de puntuacion de caracteristica":"ability_score_increase",
    "incremento de caracteristicas":"ability_score_increase","idiomas":"languages","vision en la oscuridad":"darkvision",
    "tipo de criatura":"creature_type","edad":"age","alineamiento":"alignment",
}


def background_anchors(rows,sid):
    if sid!="phb":
        return []
    return [(i,b) for i,b in enumerate(rows) if 128<=b.physical<=143 and heading(b) and normalized(b.text) in BG]


def scoped_heading(sid,b):
    n = normalized(b.text)
    if n in GENERAL or n=="dotes raciales" or b.kind=="chapter":
        return "heading",None
    if sid=="xge" and b.physical in (8,17) and n.replace(" ","") in (
        "colegiodelossusurros","colegiodejossusurros"
    ):
        return "subclass","bard"
    if not heading(b):
        return None,None
    page = b.physical
    if sid in FEAT_RANGES:
        start,end = FEAT_RANGES[sid]
        if start<=page<=end:
            if sid=="phb" and 9.75<=b.size<=12.6 and (page>167 or b.region>0 or b.y>450):
                return "feat",None
            if sid=="tce" and b.font=="Fd370729":
                return "feat",None
            if sid=="xge" and b.font=="Fd412086":
                return "feat",None
    if sid=="phb" and 20<=page<=46:
        for key in ("el ","la "):
            if n.startswith(key):
                n = n[len(key):]
                break
        race = next((race for a,z,race in RACE_CHAPTER if a<=page<=z),None)
        if n in SUBRACES:
            return "subrace",SUBRACES[n].split(":")[0]
        if n in ("enano","elfo","mediano","humano","draconido","gnomo","semielfo","semiorco","tiefling") and b.size>=12:
            return "race",race
    if sid=="mpmm" and 6<=page<=37 and b.font=="Fd846350":
        return "race",None
    if (sid=="phb" and 47<=page<=122) or (sid=="tce" and 10<=page<=18):
        key = re.sub(r"^(?:el|la)\s+","",n)
        if key in CLASS_NAMES and b.size>=13:
            return "class",CLASS_NAMES[key]
        owner = "artificer" if sid=="tce" else max(
            ((p,k) for k,p in CLASS_PAGES.items() if p<=page),default=(0,None))[1]
        if n.startswith(SUBCLASS_PREFIXES):
            return "subclass",owner
        if 9.7<=b.size<=11.4 and b.region>=0 and not n.startswith(("capitulo","aumento","nivel")):
            return "class_feature",owner
    if sid in ("xge","tce") and 9<=page<=79 and n.startswith(SUBCLASS_PREFIXES):
        return "subclass",None
    if b.size>=8 and any(term in n for term in RULE_TERMS):
        return "rule_section",None
    return None,None


def fields_by_label(item,body,dictionary):
    for i,b in enumerate(body):
        left,separator,right = re.split(r"([:.])",b.text,maxsplit=1) if re.search(r"[:.]",b.text) else (b.text,"","")
        key = dictionary.get(normalized(left))
        if separator and key:
            blocks = [b]
            for following in body[i+1:i+5]:
                if (following.physical!=b.physical or following.region!=b.region or heading(following)
                    or ":" in following.text and normalized(following.text.partition(":")[0]) in dictionary):
                    break
                if blocks[-1].text.endswith((".","?","!")):
                    break
                blocks.append(following)
            item.add(key," ".join([right.strip(),*(line.text for line in blocks[1:])]).strip(),blocks,
                     "reconstructed" if len(blocks)>1 else "extracted")


def feat_prerequisite(item, body):
    for i, block in enumerate(body):
        lead, separator, text = block.text.partition(":")
        if not separator or normalized(lead) not in ("prerrequisito","prerrequisitos","requisito","requisitos"):
            continue
        parts = [block]
        for following in body[i+1:]:
            last = parts[-1]
            lateral = following.x-block.x
            same_face = following.font==block.font and abs(following.size-block.size)<.6
            if (following.physical!=block.physical or following.region!=block.region or following.kind=="list" or
                not same_face or not -1<=lateral<=22 or not 0<following.y-last.y<=block.size*1.65 or
                parts[-1].text.rstrip().endswith((".","?","!"))):
                break
            parts.append(following)
        item.add("prerequisite"," ".join([text.strip(),*(line.text for line in parts[1:])]),parts,"structured")
        return [line for line in body if line not in parts]
    return body


def backgrounds(rows,sid):
    anchors = background_anchors(rows,sid)
    for position,(i,b) in enumerate(anchors):
        item = make("background",[b])
        end = anchors[position+1][0] if position+1<len(anchors) else len(rows)
        body = [r for r in rows[i+1:min(end,i+180)]
                if b.physical<=r.physical<=b.physical+2 and r.physical<=143
                and (r.physical>b.physical or r.region==b.region)]
        if len(body)>=179 or end==len(rows):
            item.flags.append("background_end_requires_review")
        fields_by_label(item,body,BG_LABEL)
        feature = [r for r in body if normalized(r.text).startswith("rasgo ")]
        if feature:
            item.add("feature_headings",[r.text for r in feature],feature,"found")
        variants = [r for r in body if normalized(r.text).startswith("variante ")]
        if variants:
            item.add("variant_headings",[r.text for r in variants],variants,"found")
        transition = next((pos for pos,r in enumerate(body) if r in variants),len(body))
        if transition<len(body):
            item.add("variant_paragraphs",paragraphs(body[transition:]),body[transition:],"reconstructed")
        body = body[:transition]
        content(item,body)
        yield i,item


def options(rows,sid,chapters):
    anchors = [(i,b,*scoped_heading(sid,b)) for i,b in enumerate(rows)]
    anchors = [a for a in anchors if a[2] is not None]
    consumed = set()
    for pos,(i,b,category,owner) in enumerate(anchors):
        if i in consumed:
            continue
        kind = "heading" if category=="heading" else "component" if category in ("class_feature","rule_section") else "entity"
        name_blocks = [b]
        if (category=="feat" and pos+1<len(anchors) and anchors[pos+1][0]==i+1
            and anchors[pos+1][2]=="feat" and b.font==rows[i+1].font and adjoining(b,rows[i+1])):
            consumed.add(i+1)
            name_blocks.append(rows[i+1])
        item = make(category,name_blocks,kind)
        chain = chapters.get(b.physical,[])
        item.add("document_path",chain,[b],"found")
        if owner:
            item.context["owner"] = owner
            item.add("owner_hint",owner,[b],"found")
        if kind=="heading":
            yield i,item
            continue
        nearest = min((a[0] for a in anchors[pos+1:] if a[0] not in consumed and a[1].physical<=b.physical+1),default=len(rows))
        trusted = set()
        if category in ("race","subrace"):
            section = rows[i+len(name_blocks):nearest]
            if any(row.physical==b.physical and normalized(row.text).startswith("atributos de") for row in section):
                for row in section:
                    if (row.physical==b.physical and row.region==b.region+1 and not heading(row) and
                            re.match(r"^[A-ZÁÉÍÓÚÑ][^.]{3,48}\.\s",row.text)):
                        trusted.add((b.physical,row.physical,row.region))
                        break
        nested = ("atributos de",) if category in ("race","subrace") else ()
        body,uncertain = span_body(rows,i+len(name_blocks),nearest,100,trusted_edges=trusted,nested_headings=nested)
        if uncertain or category in ("class","race","subclass"):
            item.flags.append("section_may_continue")
        if category=="feat":
            body = feat_prerequisite(item,body)
            benefit_blocks = [line for line in body if line.kind=="list"]
            if benefit_blocks:
                benefit_offset = body.index(benefit_blocks[0])
                benefits = body[benefit_offset:]
                item.add("benefits",paragraphs(benefits),benefits,"reconstructed")
            elif body and any(cue in normalized(" ".join(line.text for line in body))
                              for cue in ("puedes","obtienes","aumenta","tienes","cuando","ganas","aprendes")):
                item.add("benefits",paragraphs(body),body,"reconstructed")
        elif category in ("race","subrace"):
            fields_by_label(item,body,RACE_FIELD)
        elif category in ("class","subclass","class_feature"):
            fields_by_label(item,body,CLASS_FIELD)
            level_marks = [line for line in body if re.search(r"\bnivel\s+\d+\b",line.text,re.I)]
            item.add("level_mentions",[line.text for line in level_marks],level_marks,"found")
            if sid=="tce":
                item.flags.append("tasha_option_requires_class_context")
        if category=="rule_section" and owner:
            item.context["owner"] = owner
        content(item,body)
        if category in ("race","subrace") and "paragraphs" in item.fields:
            current = item.fields["paragraphs"]
            repaired = [re.sub(r"\b(?:[rIlJ]\s+)?[rnIlJ]n?fraoscuridad\b","Infraoscuridad",paragraph,
                               flags=re.I) for paragraph in current]
            if repaired!=current:
                patch_value(item,"paragraphs",repaired,"Separación de glifos del topónimo Infraoscuridad.")
        yield i,item


def lair(rows,anchors):
    """Conecta apartados de guarida por encabezado y criatura cercana del mismo documento."""
    for i,b in enumerate(rows):
        name = normalized(b.text)
        if not name.startswith("la guarida de "):
            continue
        owner = re.sub(r"^(?:la guarida de (?:un |una |el |la )?|la guarida del )","",name)
        matching = [c for c in anchors if c.anchor.physical in (b.physical,b.physical-1)
                    and (normalized(c.name)==owner or normalized(c.name).endswith(" "+owner))]
        item = make("lair",[b],"component")
        if len(matching)==1:
            item.context["owner_title"] = matching[0].name
            item.add("documentary_owner",matching[0].name,[matching[0].anchor],"structured")
        else:
            item.flags.append("lair_owner_unconfirmed")
        body = []
        from manual_review import phase_title
        for pos,following in enumerate(rows[i+1:i+160],i+1):
            if following.physical!=b.physical:
                break
            if following.region!=b.region:
                # The next panel can continue the same subsystem and lead into
                # an effects heading before any new entity title.
                nearby = [line for line in rows[pos:pos+28]
                          if line.physical==following.physical and line.region==following.region]
                if not any(phase_title(line.text)=="regional_effects" for line in nearby) and not any(
                    phase_title(line.text)=="regional_effects" for line in body
                ):
                    break
            if following.size>b.size+2 and heading(following):
                break
            body.append(following)
        from pdf_extractors import action_sections
        action_sections(item,body,initial="lair_description")
        sections = {}
        phase = "lair_description"
        for row in body:
            if marker := phase_title(row.text):
                phase = marker
            sections.setdefault(phase,[]).append(row)
        for phase,lines in sections.items():
            item.add(f"{phase}.paragraphs",[line.text for line in lines],lines,"reconstructed")
        content(item,body)
        yield i,item
