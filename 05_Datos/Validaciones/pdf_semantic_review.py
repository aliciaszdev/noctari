"""Controles independientes sobre categorías, valores y bloques documentales."""
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from common import normalized
from manual_review import ABILITIES
from pdf_extractors import ability_labels
from pdf_text_review import semantic_mentions

VERSION = "1.1"
BODY_CATEGORIES = {"spell","feat","background","magic_item"}
REQUIRED = {
    "spell":("level","school","casting_time","range","components","duration","paragraphs"),
    "creature":("armor_class","hit_points","speed_text","challenge_rating"),
    "summon":("armor_class","hit_points","speed_text"),
    "feat":("paragraphs","benefits"),"background":("paragraphs","skills"),
    "magic_item":("rarity","paragraphs"),"table":("row_count","column_count"),
}
ACTION_FIELDS = ("actions","bonus_actions","reactions","legendary_actions","special_abilities")


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    field: str
    value: object
    explanation: str
    page_id: int | None = None
    ordinal: int | None = None


def structural(category,fields):
    for key in REQUIRED.get(category,()):
        if fields.get(key) in (None,"",[]):
            yield Finding("missing_field","high",key,None,"Falta un campo esencial para este tipo de registro.")
    if category=="spell" and "level" in fields and (type(fields["level"]) is not int or not 0<=fields["level"]<=9):
        yield Finding("spell_level_range","critical","level",fields["level"],"El nivel extraído queda fuera del intervalo de la edición.")
    if category=="spell":
        duration = normalized(fields.get("duration",""))
        if duration and fields.get("concentration") is not None and ("concentracion" in duration)!=fields["concentration"]:
            yield Finding("concentration_conflict","critical","duration",fields["duration"],"La concentración contradice la cabecera.")
    if category=="creature":
        for key in ("armor_class","hit_points"):
            observed = fields.get(key)
            if observed is not None and (type(observed) is not int or observed<0):
                yield Finding("creature_number_type","critical",key,observed,"CA y PG de una criatura convencional requieren números.")
        for ability in ABILITIES:
            path = f"abilities.{ability}"
            value = fields.get(path)
            if not isinstance(value,dict):
                yield Finding("missing_ability","high",path,value,"La cuadrícula de una criatura convencional requiere seis características.")
            elif (type(value.get("score")) is not int or not 1<=value["score"]<=30
                  or type(value.get("modifier")) is not int or value["modifier"]!=(value["score"]-10)//2):
                yield Finding("ability_modifier_inconsistent","critical",path,value,
                              "El valor observado y su modificador no se pueden confirmar como un par coherente.")
    if category in ("armor","equipment","shield","tool","weapon") and "armor_class" not in fields:
        if "table_title" in fields and not isinstance(fields.get("price"),dict):
            yield Finding("unresolved_price","medium","price",fields.get("price"),"La combinación de cantidad y moneda requiere revisión.")
    if category=="table" and fields.get("table_type")=="progression":
        levels = fields.get("observed_levels")
        if levels is not None and levels!=list(range(1,21)):
            yield Finding("progression_levels_gap","high","observed_levels",levels,"Hay niveles ausentes, repetidos o fuera de orden.")


def semantic(category,fields,flags=()):
    if category=="spell" and fields.get("prose_geometry_conflict"):
        yield Finding("prose_geometry_conflict","high","paragraphs",None,
                      "Un bloque de altura atípica se superpone a las líneas de lectura. Requiere cotejo visual.")
    speed = fields.get("speed_text","")
    if speed and any(ability_labels(part) for part in re.findall(r"(?:\b[A-Z]{3}\b\s*){2,}",speed)):
        yield Finding("ability_header_in_speed","critical","speed_text",speed,
                      "La velocidad incluye abreviaturas de la cuadrícula de características.")
    for key in ACTION_FIELDS:
        for action in fields.get(key,[]) or []:
            text = action.get("text","")
            label = action.get("name","")
            attack_opening = re.match(r"^\s*ataque (?:con|de) (?:arma|conjuro)\b[^.]{0,125}"
                                      r"(?:(?:[+\-−]\d+)\s+a impactar|alcance|distancia)",text,re.I)
            multiattack = normalized(label)=="ataque multiple" and bool(re.search(
                r"\b(?:realiza|hace|efectúa)\s+(?:dos|tres|cuatro|varios|[2-9])\s+ataques\b",text,re.I))
            if key=="special_abilities" and (attack_opening or multiattack):
                yield Finding("action_in_passives","critical",key,label,"Una acción ofensiva se clasificó como rasgo pasivo.")
            if text.count("(")>text.count(")") or text.endswith((":",",","-","­")):
                yield Finding("truncated_action","high",key,label,"La acción termina con una apertura o continuación sin resolver.")
    description = " ".join(fields.get("paragraphs",[]))
    if category=="spell":
        mentions = semantic_mentions("\n".join(fields.get("paragraphs",[])))
        protective = {m["damage_type"] for m in mentions if m["role"] in
                      ("immunity","resistance","vulnerability","prevention") and "damage_type" in m}
        dealt = {m["damage_type"] for m in mentions if m["role"]=="dealt" and "damage_type" in m}
        structured = {str(t).lower() for t in fields.get("damage_type_candidates",[])}
        if mismatch := sorted(structured & (protective-dealt)):
            yield Finding("damage_role_conflict","critical","damage_type_candidates",mismatch,
                          "El tipo solo aparece con un efecto protector en el fragmento extraído.")
    if category=="magic_item":
        text = normalized(fields.get("subtitle","")+" "+" ".join(fields.get("paragraphs",[])[:2]))
        if ("requiere sintonizaci" in text and "no requiere sintonizaci" not in text and
            (fields.get("attunement")=="not_required" or fields.get("attunement_mentioned") is False)):
            yield Finding("attunement_conflict","critical","attunement",fields.get("attunement"),
                          "La ficha se declaró sin sintonización aunque el texto indica que se requiere.")
        if fields.get("attunement") in (None,"pending") and fields.get("attunement_mentioned") is not True:
            yield Finding("attunement_unresolved","medium","attunement",None,"Falta confirmar el estado de sintonización.")
    if category=="background" and re.search(r"\bd(?:6|8|10|12|20)\b.{0,30}\b(?:ideal|personalidad|v[ií]nculo|defecto)\b",
                                             description,re.I):
        yield Finding("table_in_background_prose","critical","paragraphs",None,
                      "La descripción contiene una cabecera de tabla y necesita separar propiedad y contenido.")
    if category=="feat" and fields.get("prerequisite") and "beneficios" in normalized(fields["prerequisite"]):
        yield Finding("prerequisite_absorbs_benefit","critical","prerequisite",fields["prerequisite"],
                      "El campo de prerrequisitos absorbió beneficios.")
    if any(flag in flags for flag in ("continuation_uncertain","section_may_continue","background_end_requires_review")):
        yield Finding("continuation_unconfirmed","high","paragraphs",None,"Un límite documental necesita cotejo antes de reutilizar el texto.")
    if "suspect_dice" in flags or re.search(r"\b(?:[lI][dD]\s*[0-9lIOo]+|[0-9]+d[lI][Oo])\b",description):
        yield Finding("unresolved_dice_glyph","high","dice_candidates",None,"Se conserva un posible operando ilegible.")
    if fields.get("operand_reconstructions"):
        yield Finding("inferred_operand","medium","operand_reconstructions",None,
                      "La gramática permite reconstruir el operando, pero su lectura sigue pendiente de cotejo.")


def cell_status(raw,value,row_span,column_span,column_key=None,header=False):
    if row_span>1 or column_span>1:
        return "merged"
    if raw is not None and (raw.strip() in ("–","—","―","-") or value=={"mode":"not_applicable"}):
        return "not_applicable"
    if raw is None:
        if value is not None:
            return "reconstructed" if value!={"mode":"not_applicable"} else "not_applicable"
        return "pending_review" if not header and column_key and column_key.startswith(("slot_","level","roll")) else "empty"
    if "\ufffd" in raw or not raw.strip():
        return "unreadable" if "\ufffd" in raw else "empty"
    return "observed" if value is not None else "pending_review"


def classify(findings,kind,resolution):
    if any(f.severity=="critical" for f in findings):
        return "blocked"
    if kind=="partial" or any(f.code in ("missing_field","missing_ability") for f in findings):
        return "partial"
    if resolution=="ambiguous" or any(f.severity in ("high","medium") for f in findings):
        return "review_pending"
    return "extracted"


def inspect(db,*,historical=False,layout_key=None,batch=None):
    where = "" if historical else "WHERE p.layout_version=?"
    args = () if historical else (layout_key,)
    evidence_filter = where
    if batch:
        selector = "p.document_id=? AND p.physical BETWEEN ? AND ?"
        where += " AND " + selector
        evidence_filter = ("WHERE f.candidate_id IN (SELECT c.id FROM pdf_candidate c "
                           "JOIN pdf_page p ON p.id=c.page_id " + where + ")")
        args += tuple(batch)
    candidates = [dict(row) for row in db.execute(f"""SELECT c.*,d.source_id,d.digest,p.physical,p.printed
      FROM pdf_candidate c JOIN pdf_page p ON p.id=c.page_id JOIN pdf_document d ON d.id=p.document_id {where}""",args)]
    locations = {(r["page_id"],r["ordinal"]):r["id"] for r in candidates
                 if r["category"] in BODY_CATEGORIES and r["kind"] not in ("heading","reference")}
    valid_targets = {row[0] for row in db.execute("SELECT id FROM canonical_entity")}
    owners = defaultdict(set)
    evidence = defaultdict(list)
    for row in db.execute(f"""SELECT f.*,b.bbox,b.kind,b.raw,p.document_id
      FROM pdf_field f JOIN pdf_page p ON p.id=f.page_id JOIN pdf_block b ON b.page_id=f.page_id
      AND b.ordinal=f.ordinal {evidence_filter}""",args):
        evidence[row["candidate_id"]].append(row)
        if row["path"]=="paragraphs":
            owners[(row["page_id"],row["ordinal"])].add(row["candidate_id"])
    paths_by_id = {r["id"]:r["category"] for r in candidates}
    for r in candidates:
        fields = json.loads(r["fields"])
        flags = json.loads(r["flags"])
        category = r["category"]
        findings = [*structural(category,fields),*semantic(category,fields,flags)]
        if r["canonical_id"] is not None and r["canonical_id"] not in valid_targets:
            findings.append(Finding("unknown_canonical_target","critical","canonical_id",r["canonical_id"],
                                    "La referencia propuesta no existe en el catálogo canónico."))
        if category=="table" and json.loads(r["provenance"]).get("owner_status","pending")=="pending":
            findings.append(Finding("owner_pending","medium","documentary_owner",None,"La tabla requiere un propietario documental."))
        for entry in evidence[r["id"]]:
            key = entry["page_id"],entry["ordinal"]
            if entry["path"] not in fields:
                findings.append(Finding("broken_evidence_path","critical",entry["path"],None,
                                        "La ruta del localizador no resuelve a un valor.",*key))
            if entry["path"]!="paragraphs" or category not in BODY_CATEGORIES:
                continue
            if entry["kind"] in ("footer","page_number","chapter"):
                findings.append(Finding("footer_in_body","critical","paragraphs",entry["raw"],
                                        "El cuerpo incorporó un pie, número o capítulo.",*key))
            owner = locations.get(key)
            same_kind = sum(paths_by_id.get(owner)==category for owner in owners[key])
            if owner is not None and owner!=r["id"] or same_kind>1:
                findings.append(Finding("cross_profile_ownership","critical","paragraphs",entry["raw"],
                                        "Un bloque del cuerpo se solapa con otro candidato del mismo nivel.",*key))
        # Retain one representative locator for identical findings without changing the historical data.
        unique = {(f.code,f.field,f.page_id,f.ordinal,str(f.value)):f for f in findings}
        r["status"] = classify(unique.values(),r["kind"],r["resolution"])
        yield r,list(unique.values())
