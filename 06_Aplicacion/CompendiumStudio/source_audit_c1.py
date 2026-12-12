"""Audit registered sources and measure prospective recovery from pinned local data."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from .catalog import Catalog
from .coverage_c1 import OPEN_REFERENCE, OUT, SRD_SPELL_ALIASES, STRUCTURED
from .model import DATA, DATABASE, ROOT
from .reconcile_fields import name_key, project
from .reconciliation import _fingerprint, variant_key
from .verify import write


ORIGINALS = DATA/"Fuentes_Externas/Originales"
COMPARABLE = {"level","school","components","casting_time","range","duration","concentration","ritual","base_ac",
              "attack_bonus","armor_class","hit_points","hit_die","weight","cost","challenge"}
OPEN5E_SPELL_FIELDS = {
    "material_specified":"material_text","material_cost":"material_cost","target_type":"target_type",
    "target_count":"target_count","shape_type":"area_shape","shape_size":"area_size",
    "saving_throw_ability":"spell_saves","damage_roll":"damage_roll","higher_level":"higher_levels",
    "classes":"access","casting_options":"casting_options",
}


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def source_files(db):
    files = defaultdict(list)
    for row in db.execute("SELECT * FROM source_file ORDER BY source_id,path"):
        path = (ROOT/row["path"]).resolve()
        observed = sha256(path) if path.is_relative_to(ROOT.resolve()) and path.is_file() else None
        files[row["source_id"]].append({**dict(row),"available":observed is not None,"verified":observed==row["sha256"]})
    return files


def _record_projection(db):
    observations = defaultdict(lambda:defaultdict(set))
    attachments = defaultdict(set)
    fields = defaultdict(set)
    occupied = defaultdict(set)
    for row in db.execute("""SELECT r.canonical_id,r.source_id,r.kind,c.category,s.language,s.access,v.payload
          FROM canonical_record r JOIN canonical_entity c ON c.id=r.canonical_id
          JOIN source s ON s.id=r.source_id AND s.edition='2014'
          JOIN entity_version v ON v.id=r.version_id WHERE r.active
          ORDER BY r.source_id,r.canonical_id,r.version_id"""):
        identifier,source,category = row["canonical_id"],row["source_id"],row["category"]
        attachments[source,category].add(identifier)
        occupied[identifier].add(source)
        markers = project(category,json.loads(row["payload"]),source,row["language"],row["kind"])
        fields[source,category].update(key for key in markers if not key.startswith("_"))
        eligible = row["access"]=="local" or source in OPEN_REFERENCE
        if eligible and row["kind"] not in ("alias","reference","fragment","heading","localizer","revision","variant","configuration"):
            for key in COMPARABLE & markers.keys():
                observations[identifier,category,variant_key(category,source),key][source].add(_fingerprint(key,markers[key]))
    return observations,attachments,fields,occupied


def catalogue_audit(catalog, revision):
    with catalog.connection() as db:
        catalog.revision(db,revision)
        files = source_files(db)
        observations,attachments,fields,occupied = _record_projection(db)
        original_counts = {(row["source_id"],row["category"]):dict(row) for row in db.execute("""SELECT v.source_id,
            e.category,count(*) AS versions,sum(v.active) AS active,count(DISTINCT v.entity_id) AS origin_entities
            FROM entity_version v JOIN entity e ON e.id=v.entity_id GROUP BY v.source_id,e.category""")}
        disagreements = []
        by_source_category = defaultdict(Counter)
        for (identifier,category,family,key),by_source in observations.items():
            if len(by_source)<2:
                continue
            for source,values in by_source.items():
                peers = {value for other,signatures in by_source.items() if other!=source for value in signatures}
                by_source_category[source,category]["agreement"] += bool(values & peers)
                by_source_category[source,category]["discrepancy"] += bool(values - peers or peers - values)
            if len({frozenset(values) for values in by_source.values()})>1:
                disagreements.append({"identity":identifier,"category":category,"profile_family":family,
                                      "field":key,"sources":sorted(by_source)})
        sources = {}
        for source in db.execute("SELECT * FROM source ORDER BY id"):
            identifier = source["id"]
            documents = [dict(row) for row in db.execute("""SELECT category,count(*) AS candidates
                         FROM pdf_review_candidate_page WHERE revision_id=? AND source_id=? GROUP BY category""",
                                                         (revision,identifier))]
            imported = [dict(row) for row in db.execute("""SELECT started,status,read_count,new_count,
                        duplicate_count,stage,fingerprint FROM import_run WHERE source_id=? ORDER BY id""",(identifier,))]
            counts = {category:{key:value for key,value in row.items() if key not in ("source_id","category")}
                      for (origin,category),row in original_counts.items() if origin==identifier}
            sources[identifier] = {**dict(source),"active_versions":sum(row["active"] for row in counts.values()),
                                   "imported_versions":sum(row["versions"] for row in counts.values()),
                                   "files":files[identifier],"runs":imported,"staging":documents,
                                   "source_review_rows":db.execute("SELECT count(*) FROM source_review WHERE source_id=?",
                                                                   (identifier,)).fetchone()[0],
                                   "categories":{}}
            categories = counts.keys() | {key[1] for key in attachments if key[0]==identifier}
            for category in sorted(categories):
                matched = attachments[identifier,category]
                sources[identifier]["categories"][category] = {
                    **counts.get(category,{}),"canonical":len(matched),
                    "exclusive_active_canonical":sum(occupied[key]=={identifier} for key in matched),
                    "available_fields":sorted(fields[identifier,category]),
                    "technical_comparison":dict(by_source_category[identifier,category]),
                }
    return sources,disagreements


def check_snapshot(sources, source, paths):
    expected = {entry["path"]:entry for entry in sources[source]["files"]}
    for path in paths:
        key = path.relative_to(ROOT).as_posix()
        if not expected.get(key,{}).get("verified"):
            raise ValueError(f"No se acredita el archivo local {key}.")
        yield path,json.loads(path.read_bytes())


def observed(value):
    return value is not None and value!="" and value!=[] and value!={}


def spell_sources(sources):
    raw = defaultdict(lambda:defaultdict(list))
    for source in ("bits","bits-archive","magical20"):
        for _,records in check_snapshot(sources,source,[ORIGINALS/source/"5e-SRD-Spells.json"]):
            for row in records:
                raw[source][name_key(row["name"])].append({"id":row["index"],"fields":row})
    for source in ("open5e","open5e-data"):
        files = sorted((ORIGINALS/source).glob("spells.[0-9][0-9][0-9].json")) if source=="open5e" else [ORIGINALS/source/"Spell.json"]
        for _,body in check_snapshot(sources,source,files):
            records = body["results"] if source=="open5e" else body
            for row in records:
                fields = row if source=="open5e" else row["fields"]
                document = fields["document"]["key"] if source=="open5e" else fields["document"]
                if document=="srd-2014":
                    raw[source][name_key(fields["name"])].append({"id":row.get("key") or row["pk"],"fields":fields})
    casting = defaultdict(list)
    for _,records in check_snapshot(sources,"open5e-data",[ORIGINALS/"open5e-data/SpellCastingOption.json"]):
        parents = {item["id"] for records in raw["open5e-data"].values() for item in records}
        for row in records:
            if row["fields"].get("parent") in parents:
                casting[row["fields"]["parent"]].append(row["pk"])
    return raw,casting


def structured_opportunities(coverage, sources):
    raw,casting = spell_sources(sources)
    rows = []
    counts = defaultdict(Counter)
    for row in coverage["inventory_rows"]:
        if row["category"]!="spell":
            continue
        names = {lang:name_key(value) for lang,value in row["names"].items()}
        known = row["exact_candidates"].get(row["identity"],{}).get("profile",{})
        existing = set(known.get("core_present",[])) | set(known.get("mechanics",[]))
        matches = {}
        ambiguities = {}
        for source,spell_index in raw.items():
            language = "es" if source=="magical20" else "en"
            title = names[language]
            assets = spell_index.get(title) or (spell_index.get(SRD_SPELL_ALIASES.get(title)) if language=="en" else None)
            if not assets:
                continue
            if len(assets)>1:
                ambiguities[source] = [asset["id"] for asset in assets]
                counts[source]["ambiguous_titles"] += 1
                continue
            asset, = assets
            values = asset["fields"]
            available = {key for key,value in values.items() if observed(value)}
            candidates = {key for raw_key,key in OPEN5E_SPELL_FIELDS.items() if raw_key in available}
            options = casting.get(asset["id"],[]) if source=="open5e-data" else []
            if options:
                candidates.add("casting_options")
            possible = sorted(candidates-existing)
            matches[source] = {"external_id":asset["id"],"language":language,"available_raw_fields":sorted(available),
                               "candidate_new_fields":possible,"option_rows":len(options)}
            counts[source].update(expected_title_matches=1,canonical_match=bool(row["identity"]),
                                  no_canonical_crosswalk=not row["identity"],candidate_fields=bool(possible),
                                  currently_absent=row["status"]=="absent",casting_options=len(options))
        rows.append({"file":row["file"],"sheet":row["sheet"],"row":row["row"],"name":row["names"]["en"],
                     "status":row["status"],"identity":row["identity"],"matches":matches,"ambiguous_titles":ambiguities})
    measured = [row for row in rows if any(item["candidate_new_fields"] for item in row["matches"].values())]
    without_link = [row for row in rows if row["matches"] and not row["identity"]]
    absent = [row for row in without_link if row["status"]=="absent"]
    return {"by_source":{key:dict(counts[key],raw_spells=sum(map(len,titles.values())),unique_labels=len(titles),
                             raw_label_collisions=sum(len(items)>1 for items in titles.values()))
                         for key,titles in sorted(raw.items())},
            "open5e_casting_rows_linked_in_snapshot":sum(map(len,casting.values())),
            "inventory_matches_any_source":sum(bool(row["matches"]) for row in rows),
            "with_candidate_fields":len(measured),"unlinked_title_matches":len(without_link),
            "absent_title_matches":len(absent),
            "existing_identity_candidate_fields":sum(bool(row["identity"]) for row in measured),
            "limits":"Coincidencias de título y presencia de datos, pendientes de cotejo. Los formatos fuente y las mecánicas difieren.",
            "rows":rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DATABASE)
    parser.add_argument("--output",type=Path,default=OUT)
    args = parser.parse_args(argv)
    coverage = json.loads((args.output/"COBERTURA_C1.json").read_text(encoding="utf-8"))
    sources,disagreements = catalogue_audit(Catalog(args.db),coverage["revision"])
    opportunities = structured_opportunities(coverage,sources)
    write(args.output/"AUDITORIA_FUENTES.json",
          {"revision":coverage["revision"],"sources":sources,"field_disagreements":disagreements})
    write(args.output/"OPORTUNIDADES_ESTRUCTURADAS.json",opportunities)
    print(json.dumps({key:value for key,value in opportunities.items() if key!="rows"},ensure_ascii=False))


if __name__=="__main__":
    main()
