"""Local translation inventory from the same 2014 profiles Studio reads."""
import argparse
import hashlib
import html
import importlib.util
import json
import re
import tempfile
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from . import effective
from .catalog import Catalog
from .model import DATA, DATABASE, REVISION, WORK, Invalid, folded, number
from .reconcile_fields import project
from .reconciliation import Reconciliation
from .workspace import Workspace


OUT = DATA/"Informes/Privados/01c3b2a/bd"
COMPONENTS = {
    "traits","trait_text","features","actions","bonus_actions","reactions","legendary_actions","lair",
    "regional_effects","material_text","higher_levels","proficiencies","casting_time","duration","senses",
    "benefits","ideals","bonds","flaws","personality","starting_equipment","variant_features","subclass_levels",
    "table_rows",
}
EDITABLE_COMPONENTS = ("traits","actions","bonus_actions","reactions","legendary_actions")
MECHANICS = {"abilities","armor_class","hit_points","challenge","level","cost","weight","effects","progression"}
FORMULAS = {"hit_dice","starting_hp","later_hp","effects"}
LANGS = ("es","en")
LABEL_CATEGORIES = {"alignment","creature_type","damage_type","equipment_category","magic_school","size","unit"}
UI_LABEL = re.compile(r'(?:fieldLabel|heading|panel|act|notice|empty|chip|notify|confirmChange|Error)\(\s*"([^"\n]+)"')


def describe(profile):
    fields = profile["fields"]
    row = {key:profile[key] for key in ("id","category","edition")}
    row.update(ref="canonical:"+profile["id"], completion=profile["completion"]["state"],
               missing=profile["completion"]["missing"], manuals=sorted({s["source_id"] for s in profile["sources"]
                                                                        if s.get("active",True)}))
    components,conflicts,known_formulas = {},[],[]
    for key,field in fields.items():
        versions = [field,*field["alternatives"]]
        languages = {mark.get("language") for option in versions for mark in option["sources"]}
        if key in COMPONENTS:
            components[key] = sorted(languages & set(LANGS))
        if key in MECHANICS and field["conflict"] and {"es","en"}<=languages:
            conflicts.append(key)
        if key in FORMULAS and isinstance(field["value"],list) and any(
                item.get("kind") in ("fixed","dice","ability") or item.get("terms")
                for item in field["value"] if isinstance(item,dict)):
            known_formulas.append(key)
    row.update(components=components,conflicts=conflicts,formulas=known_formulas)
    row["description_applicable"] = row["category"] not in LABEL_CATEGORIES or any("description_"+lang in fields for lang in LANGS)
    flags = row["languages"] = {}
    for lang in LANGS:
        name,description = fields.get("name_"+lang,{}),fields.get("description_"+lang,{})
        flags[lang] = {
            "name":name.get("value"),"description":bool(description),
            "name_sources":sorted({source["source_id"] for source in name.get("sources",[])}),
            "description_sources":sorted({source["source_id"] for source in description.get("sources",[])}),
        }
    return row


def apply_local(row, data):
    fields = data.get("fields",{})
    profile = fields.get("studio_profile",{})
    translations = profile.get("translations",{})
    components = {key:set(langs) for key,langs in row["components"].items()}
    for key in EDITABLE_COMPONENTS:
        values = profile.get(key)
        if isinstance(values,list) and values:
            components.setdefault(key,set()).update(lang for lang in LANGS if any(
                item.get("name_"+lang) or item.get("text_"+lang) for item in values if isinstance(item,dict)))
    both = {}
    for lang,other in (("es","en"),("en","es")):
        item = translations.get(lang,{})
        source = translations.get(other,{}).get("description","")
        flags = row["languages"].get(lang,{})
        description = item.get("description") or (
            fields.get("paragraphs") if lang=="es" and not translations else None)
        both[lang] = {**flags,"name":data["name_"+lang],"description":bool(description),
                      "state":item.get("state"),"source":item.get("source"),
                      "stale":item.get("description_original_hash") not in
                              (None,hashlib.sha256(source.encode("utf-8")).hexdigest())}
    return {**row,"languages":both,"components":{key:sorted(langs) for key,langs in components.items()}}


def fingerprint(catalog, revision):
    folder = Path(__file__).parent
    stat = catalog.path.stat()
    files = ("localization.py","reconciliation.py","reconcile_fields.py","reconcile_links.py","reconcile_tables.py")
    digest = hashlib.sha256(f"{catalog.path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}:{revision}".encode())
    for file in files:
        digest.update((folder/file).read_bytes())
    return digest.hexdigest()


@lru_cache(maxsize=3)
def catalogue_index(path, revision, key):
    cache = OUT/f"indice-{key[:20]}.json"
    if cache.is_file():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except (OSError,ValueError):
            pass
    resolver = Reconciliation(Catalog(path))
    with resolver.catalog.connection() as db:
        identities = [dict(row) for row in db.execute("SELECT * FROM canonical_entity ORDER BY category,id")]
        sources = {row["id"]:dict(row) for row in db.execute("""SELECT id,kind,edition,language,version,
                   content_license,code_license,access,authority FROM source ORDER BY id""")}
    rows = []
    for offset in range(0,len(identities),100):
        batch = identities[offset:offset+100]
        profiles = resolver.profiles(revision,batch,with_relations=False)
        rows.extend(describe(profile) for profile in profiles.values())
    result = {"fingerprint":key,"sources":sources,"rows":rows}
    # Concurrent requests may compute the same inventory. Keep each temporary file private.
    cache.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=cache.parent,encoding="utf-8",delete=False) as handle:
        json.dump(result,handle,ensure_ascii=False)
        temporary = Path(handle.name)
    temporary.replace(cache)
    return result


def inventory(workspace, revision, candidates=()):
    index = catalogue_index(workspace.catalog.path,revision,fingerprint(workspace.catalog,revision))
    rows = {row["ref"]:row for row in index["rows"]}
    with workspace.catalog.connection() as db:
        for candidate in candidates:
            if candidate["state"]!="proposal":
                continue
            ref = f"candidate:{revision}/{candidate['id']}"
            language = candidate["language"]
            original = workspace.catalog.candidate(db,revision,candidate["id"])
            fields = project(candidate["category"],original["fields"],"document",language,candidate["kind"])
            rows[ref] = {"ref":ref,"id":candidate["id"],"category":candidate["category"],"manuals":[candidate["source_id"]],
                         "completion":"documentary","edition":"document","conflicts":[],
                         "components":{field:[language] for field in COMPONENTS & fields.keys()},
                         "languages":{lang:{"name":candidate.get("name_"+lang),
                                             "description":"description_"+lang in fields} for lang in LANGS}}
    with workspace.connection() as db:
        for saved in db.execute("""SELECT reference,data FROM current_effective WHERE revision=?
                 AND catalogue=1 AND json_type(data,'$.fields')='object'""",(revision,)):
            if saved["reference"] in rows:
                row = rows[saved["reference"]]
                rows[saved["reference"]] = apply_local(row,json.loads(saved["data"]))
        for draft in db.execute("""SELECT id,category,data,scope FROM current_draft
                WHERE state IN ('draft','hidden') AND scope IN ('homebrew','variant')"""):
            ref = "draft:"+draft["id"]
            rows[ref] = apply_local({"ref":ref,"id":draft["id"],"category":draft["category"],
                                     "manuals":[],"completion":draft["scope"],"languages":{},
                                     "components":{},"conflicts":[]},json.loads(draft["data"]))
    return list(rows.values()),index["sources"]


def coverage(rows, sources):
    by_category = defaultdict(Counter)
    duplicate_groups = defaultdict(list)
    for row in rows:
        languages = row["languages"]
        counts = by_category[row["category"]]
        applicable = row.get("description_applicable",True)
        counts.update(entities=1,component_fields=len(row["components"]),conflicts=len(row["conflicts"]),
                      formulas=len(row.get("formulas",[])),names_absent_both=not any(v.get("name") for v in languages.values()),
                      descriptions_applicable=applicable,descriptions_not_applicable=not applicable,
                      descriptions_absent_both=applicable and not any(v.get("description") for v in languages.values()))
        for lang,values in languages.items():
            state = values.get("state")
            official = state=="official" or any(sources.get(source,{}).get("authority") in ("publisher","publisher_local")
                       for source in values.get("description_sources",[]))
            counts.update({f"names_{lang}":bool(values.get("name")),f"descriptions_{lang}":bool(values.get("description")),
                           f"components_{lang}":sum(lang in seen for seen in row["components"].values()),
                           "official":official,"automatic":state=="machine","personal":state=="personal",
                           "reviewed":state=="reviewed","stale":bool(values.get("stale")),
                           "pending":not values.get("name") or applicable and not values.get("description") or state=="pending"})
            if row["ref"].startswith("canonical:") and values.get("name"):
                duplicate_groups[(row["category"],lang,folded(values["name"]))].append(row["id"])
    duplicates = []
    for (category,lang,_),ids in duplicate_groups.items():
        if len(ids)>1:
            by_category[category]["duplicate_label_groups"] += 1
            duplicates.append({"category":category,"language":lang,"ids":ids})
    return {key:dict(value) for key,value in sorted(by_category.items())},duplicates


def matches(row, filters):
    state = filters.get("state")
    selected = filters.get("lang")
    field = filters.get("field")
    sides = {lang:values for lang,values in row["languages"].items() if selected in (None,"",lang)}
    if query := folded(filters.get("q") or ""):
        if not any(query in folded(values.get("name") or "") for values in row["languages"].values()):
            return False
    if field=="components" and not row["components"]:
        return False
    if state=="conflicts":
        return bool(row["conflicts"])
    if state=="absent":
        if field=="components":
            return any(lang not in observed for lang in sides for observed in row["components"].values())
        requiring = [field] if field in ("name","description") else ["name","description"]
        if not row.get("description_applicable",True):
            requiring = [key for key in requiring if key!="description"]
        return any(not values.get(key) for values in sides.values() for key in requiring)
    if state=="stale":
        return any(values.get("stale") for values in sides.values())
    return not state or any(values.get("state")==state for values in sides.values())


def listing(workspace, revision, filters, candidates):
    rows,sources = inventory(workspace,revision,candidates)
    category,manual = filters.get("category"),filters.get("manual")
    region = [row for row in rows if (not category or row["category"]==category)
              and (not manual or manual in row["manuals"])]
    selected = [row for row in region if matches(row,filters)]
    selected.sort(key=lambda row:(folded(row["languages"]["es"].get("name") or
                                        row["languages"]["en"].get("name") or ""),row["ref"]))
    page = number(filters.get("page",1),1,10000,"La página")
    limit = 25
    counts,_ = coverage(region,sources)
    totals = Counter()
    for counts_by_category in counts.values():
        totals.update(counts_by_category)
    return {"rows":selected[(page-1)*limit:page*limit],"total":len(selected),"page":page,"limit":limit,
            "coverage":dict(totals),"manuals":sorted({manual for row in rows for manual in row["manuals"]}),
            "translation_pairs":[list(pair) for pair in local_models()]}


@lru_cache(maxsize=1)
def local_models():
    if not importlib.util.find_spec("argostranslate"):
        return {}
    try:
        from argostranslate import package, settings, translate

        # A local package and no sentence-model download, cloud provider or pivot language.
        settings.model_provider = settings.ModelProvider.OPENNMT
        settings.chunk_type = settings.ChunkType.NONE
        return {(model.from_code,model.to_code):translate.PackageTranslation(
                    translate.Language(model.from_code,model.from_name),
                    translate.Language(model.to_code,model.to_name),model)
                for model in package.get_installed_packages()
                if model.from_code in LANGS and model.to_code in LANGS and model.from_code!=model.to_code}
    except (ImportError,AttributeError,OSError,RuntimeError,ValueError):
        return {}


def automatic_preview(editor, revision, payload):
    target = payload.get("target")
    source = {"es":"en","en":"es"}.get(target)
    if not (model := local_models().get((source,target))):
        raise Invalid("No hay un modelo local instalado para este par de idiomas.")
    references = payload.get("refs")
    if not isinstance(references,list) or not 1<=len(references)<=10 or any(not isinstance(ref,str) for ref in references):
        raise Invalid("Selecciona entre una y diez fichas para traducir.")
    proposals = []
    for ref in dict.fromkeys(references):
        sheet = editor.sheet(revision,ref,compact_reading=True)
        if not sheet.get("work") and sheet.get("draft",{}).get("scope") not in ("homebrew","variant"):
            continue
        data = sheet["data"]
        profile = data["fields"].get("studio_profile",{})
        translations = profile.get("translations",{})
        origin = translations.get(source,{})
        current = translations.get(target,{})
        retry = payload.get("retry") is True and current.get("state")=="machine"
        fields = []
        if current.get("state") not in ("personal","official","reviewed"):
            fields = [
                (["name"],data.get("name_"+source),data.get("name_"+target),False),
                (["description"],origin.get("description"),current.get("description"),retry),
            ]
        observed = sheet.get("unified",{}).get("fields",{})
        for key in EDITABLE_COMPONENTS:
            doc = observed.get(key,{})
            evidence = doc.get("original_language") or next(
                (mark["language"] for mark in doc.get("sources",[]) if mark.get("language") in LANGS),None)
            for index,component in enumerate(profile.get(key,[]) if isinstance(profile.get(key),list) else []):
                if not isinstance(component,dict) or not component.get("name"):
                    continue
                metadata = component.get("translation_"+target,{})
                retriable = payload.get("retry") is True and metadata.get("state")=="machine"
                for field in ("name","text"):
                    value = component.get(field) or (component.get("desc") if field=="text" else None)
                    if isinstance(value,list) and all(isinstance(part,str) for part in value):
                        value = "\n\n".join(value)
                    before = component.get(field+"_"+source) or (value if evidence==source else None)
                    after = component.get(field+"_"+target) or (value if evidence==target else None)
                    fields.append(([key,index,field],before,after,retriable))
        for path,before,after,retry_field in fields:
            if isinstance(before,str) and before and (not after or retry_field):
                parts = before.splitlines()
                if any(len(part)>700 for part in parts) or len(before)>8000:
                    continue
                try:
                    result = "\n".join(model.translate(part).strip() if part.strip() else "" for part in parts).strip()
                except (RuntimeError,ValueError) as error:
                    raise Invalid("El modelo local no pudo traducir este texto.") from error
                if result and (path[-1]!="name" or len(result)<=250):
                    proposals.append({"ref":ref,"path":path,"target":target,"original":before,"proposed":result,
                                      "version":sheet["work"]["version"] if sheet.get("work") else sheet["draft"]["version"]})
                    if len(proposals)==80:
                        return {"rows":proposals,"limit_reached":True}
    return {"rows":proposals}


def interface_coverage():
    assets = Path(__file__).with_name("web")
    catalogue = (assets/"localization.js").read_text(encoding="utf-8").split("Object.fromEntries(`",1)[1].split("`.trim()",1)[0]
    translations = dict(line.split("|",1) for line in catalogue.splitlines() if "|" in line)
    labels = set()
    files = {}
    for path in sorted(assets.glob("*.js")):
        if path.name=="localization.js":
            continue
        found = {value.strip() for value in UI_LABEL.findall(path.read_text(encoding="utf-8"))}
        labels.update(found)
        files[path.name] = {"literals":len(found),"missing":sorted(found-translations.keys())}
    return {"scope":"Static literal arguments to shared UI helpers. Dynamic, server, HTML and vocabulary text not measured.",
            "catalogue_entries":len(translations),"measured":len(labels),"translated":len(labels & translations.keys()),
            "missing":sorted(labels-translations.keys()),"files":files}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DATABASE)
    parser.add_argument("--workspace",type=Path,default=WORK/"studio.sqlite")
    parser.add_argument("--output",type=Path,default=OUT)
    options = parser.parse_args(argv)
    from .editorial import Editorial
    from .verify import write

    workspace = Workspace(options.workspace,Catalog(options.db))
    begin = time.perf_counter()
    rows,sources = inventory(workspace,REVISION,Editorial(workspace).index(REVISION)["candidates"])
    counts,duplicates = coverage(rows,sources)
    report = {"revision":REVISION,"by_category":counts,"sources":sources,"rows":len(rows),
              "duration_seconds":round(time.perf_counter()-begin,3),
              "denominators":{"names":"identities and recognised working entries",
                              "description":"entries except bare taxonomy labels without an observed description",
                              "components":"observed translatable field groups, not individual component strings",
                              "states":"language slots, up to two per entry"}}
    discrepancies = [{"ref":row["ref"],"category":row["category"],"languages":row["languages"],
                      "components":row["components"],"mechanical_conflicts":row["conflicts"]}
                     for row in rows if any(not flags.get("name") or not flags.get("description")
                                            for flags in row["languages"].values()) or row["conflicts"]]
    incomplete = [{key:row.get(key) for key in ("ref","category","edition","completion","missing")}
                  for row in rows if row["completion"] in ("partial","description","name_or_reference","documentary")]
    write(options.output/"COBERTURA_LINGUISTICA.json",report)
    write(options.output/"DISCREPANCIAS_BILINGUES.json",{"entries":discrepancies,"duplicate_label_candidates":duplicates})
    write(options.output/"PERFILES_INCOMPLETOS.json",incomplete)
    write(options.output/"COBERTURA_INTERFAZ.json",interface_coverage())
    columns = ("entities","names_es","names_en","descriptions_es","descriptions_en","component_fields",
               "components_es","components_en","official","automatic","personal","pending","conflicts","formulas")
    table = "".join("<tr><th>"+html.escape(category)+"</th>"+
                    "".join(f"<td>{values.get(key,0)}</td>" for key in columns)+"</tr>" for category,values in counts.items())
    write(options.output/"COBERTURA_LINGUISTICA.html",f"""<!doctype html><html lang="es"><meta charset="utf-8">
<title>Cobertura lingüística · Noctari</title><style>body{{font:1rem system-ui;margin:2rem}}table{{border-collapse:collapse}}
td,th{{text-align:left;padding:.4rem;border:1px solid #999}}th{{background:#eee}}</style>
<h1>Cobertura lingüística · Noctari</h1><p>{len(rows)} fichas. Los componentes se cuentan por grupo de campo observado.</p>
<table><thead><tr><th>Categoría</th>{"".join(f"<th>{key}</th>" for key in columns)}</tr></thead><tbody>{table}</tbody></table>""")
    print(json.dumps({key:report[key] for key in ("rows","duration_seconds")}))


if __name__=="__main__":
    main()
