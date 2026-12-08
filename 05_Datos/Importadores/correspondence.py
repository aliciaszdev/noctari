"""Use edition context for titles and match only unique, complete stat signatures."""
from collections import defaultdict
import json

from common import DATA, decode, normalized
from external_review import Batch, linked
from manual_review import ABILITIES, title_key

SIZE = {"diminuto":"tiny","diminuta":"tiny","pequeno":"small","pequena":"small",
        "mediano":"medium","mediana":"medium","grande":"large","enorme":"huge",
        "gargantuesco":"gargantuan","gargantuesca":"gargantuan"}
TYPES = {"aberracion":"aberration","bestia":"beast","celestial":"celestial","constructo":"construct",
         "automata":"construct","dragon":"dragon","elemental":"elemental","feerico":"fey",
         "infernal":"fiend","gigante":"giant","humanoide":"humanoid","monstruosidad":"monstrosity",
         "cieno":"ooze","planta":"plant","muerto viviente":"undead"}


def signature(row,language):
    profile = json.loads(row["profile"])
    scores = profile.get("ability_scores",profile)
    if not isinstance(scores,dict):
        return None
    attributes = tuple(scores.get(k) for k in ABILITIES)
    other = tuple(row[k] for k in ("armor_class","hp","cr"))
    if None in (*attributes,*other) or not row["size"] or not row["creature_type"]:
        return None
    size = normalized(row["size"])
    kind = normalized(row["creature_type"])
    if language=="es":
        size = SIZE.get(size)
        kind = next((value for word,value in TYPES.items() if kind==word or kind.startswith(word+" ")),None)
    return (*other,*attributes,size,kind) if size and kind else None


def add_profile_names(db,batch):
    sql = """SELECT v.entity_id,v.file,v.page,v.page_printed,l.name,c.* FROM entity_version v
          JOIN creature c ON c.version_id=v.id JOIN label l ON l.version_id=v.id AND l.role='name'
          WHERE v.source_id=? AND v.active AND l.lang=?"""
    english,spanish = defaultdict(set),defaultdict(dict)
    for row in db.execute(sql,("bits","en")):
        if key:=signature(row,"en"):
            english[key].add(row["entity_id"])
    for r in batch.records:
        if r.category!="creature" or r.evidence!="pdf-profile-layout":
            continue
        data = r.payload
        row = dict(data,entity_id=r.id,file=r.file,page=r.page,page_printed=r.printed,
                   creature_type=data.get("type"),hp=data.get("hit_points"),cr=data.get("challenge_rating"),
                   profile=json.dumps({k:data.get(k) for k in ABILITIES}))
        row.setdefault("armor_class",None)
        if key:=signature(row,"es"):
            spanish[key][row["entity_id"]] = row
    for key,local in spanish.items():
        target = english.get(key,set())
        if len(target)!=1 or len(local)!=1:
            continue
        eid = next(iter(target))
        local_id,row = next(iter(local.items()))
        if local_id==eid:
            continue
        data = {"name":row["name"],"local_profile":local_id,"signature":list(key),"correspondence":"stat-signature"}
        batch.add(eid,f"bilingual-profile:{local_id}",row["file"],data,row["name"],lang="es",
                  links=[linked("$.profile_correspondence",local_id)],page=row["page"],printed=row["page_printed"],
                  method="bilingual-profile-signature")


def catalogue_titles(db):
    batch = Batch("dndb")
    crosswalk = decode(DATA/"Esquemas/official_title_crosswalk.json")
    for source,definition in crosswalk.items():
        known = defaultdict(set)
        for r in db.execute("""SELECT v.entity_id,l.name,e.category FROM entity_version v
            JOIN entity e ON e.id=v.entity_id JOIN label l ON l.version_id=v.id AND l.role='name'
            WHERE v.source_id=? AND v.active AND l.lang='es'""",(source,)):
            known[r["category"],title_key(r["name"])].add(r["entity_id"])
        for row in definition["titles"]:
            es,en = row[:2]
            category = "race" if source=="mpmm" else "subclass" if row[2] else "class"
            candidates = known[category,title_key(es)]
            reference = {"name":en,"source_url":definition["url"],"paired_label_es":es,
                         "edition_source":source,"record_type":"bibliographic-title"}
            external = f"title:{source}:{title_key(es)}"
            if len(candidates)==1:
                eid = next(iter(candidates))
                batch.add(eid,external,"official_title_crosswalk.json",reference,en,method="publisher-title")
                batch.note("official_title_crosswalk.json",external,category,reference,"translation",
                           "Nombre original en el índice oficial con correspondencia local única",entity=eid)
            else:
                batch.note("official_title_crosswalk.json",external,category,reference,"unresolved",
                           "Nombre original localizado pero con coincidencia local ausente o múltiple")
    return batch
