"""Reproduce the pre-reconciliation inventory of sources and presentation gaps."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from .catalog import Catalog
from .model import DATA, DATABASE, REVISION
from .profiles import from_catalogue


OUT = DATA/"Informes/Privados/01c3b1b"
IDENTITY_ONLY = {"name","raw_name","category","index","key","url","file","page","printed","source_url",
                 "edition_source","method","chapter","name_es","name_en","paired_label_es","record_type",
                 "document","locator_type","document_path","source_line","coordinate_y","heading_depth"}
STRUCTURAL = {"reference","parent","parent_entity","of","crossreferences","label","subsections"}


def records(row):
    payload = json.loads(row["payload"])
    snapshot = payload.get("snapshot_fields")
    return {**payload,**snapshot} if isinstance(snapshot,dict) else payload


def meaningful(fields):
    return {key for key,value in fields.items()
            if key not in IDENTITY_ONLY|STRUCTURAL and value not in (None,"",[],{})}


def status_before(db, identities):
    inventory = {row["id"]:{"category":row["category"],"sources":set(),"fields":set(),
                            "selected_version":None,"selected_payload":{}, "selected_source":None}
                 for row in identities}
    for row in db.execute("""SELECT r.canonical_id,r.source_id,r.kind,r.version_id,v.payload
          FROM canonical_record r JOIN entity_version v ON v.id=r.version_id
          WHERE r.active ORDER BY r.version_id DESC"""):
        state = inventory.get(row["canonical_id"])
        if state is None:
            continue
        state["sources"].add(row["source_id"])
        if row["kind"] not in ("alias","reference","heading","fragment","localizer"):
            state["fields"].update(meaningful(records(row))-{"snapshot_fields","foundry_system_fields"})
        if state["selected_version"] is None:
            state.update(selected_version=row["version_id"],selected_source=row["source_id"],
                         selected_payload=json.loads(row["payload"]))
    return inventory


def collect(catalog, revision):
    with catalog.connection() as db:
        catalog.revision(db,revision)
        sources = [dict(row) for row in db.execute("""SELECT s.id,s.kind,s.edition,s.language,s.version,
            s.content_license,s.authority,s.access,v.historical,v.active,v.entities,
            (SELECT count(*) FROM source_file f WHERE f.source_id=s.id) AS files,
            (SELECT count(*) FROM source_review f WHERE f.source_id=s.id) AS review_records
            FROM source s LEFT JOIN (
                SELECT source_id,count(*) AS historical,sum(active) AS active,count(DISTINCT entity_id) AS entities
                FROM entity_version GROUP BY source_id
            ) v ON v.source_id=s.id ORDER BY s.id""")]
        for source in sources:
            for name in ("historical","active","entities"):
                source[name] = source[name] or 0
        inventory_rows = [dict(row) for row in db.execute("""SELECT category,source_id,kind,resolution,
            count(*) AS records,sum(canonical_id IS NOT NULL) AS assigned,
            sum(origin_version_id IS NOT NULL) AS matched_version
            FROM pdf_review_candidate_page WHERE revision_id=? GROUP BY category,source_id,kind,resolution
            ORDER BY category,source_id,kind,resolution""",(revision,))]
        associations = {r[0] for r in db.execute("""SELECT DISTINCT canonical_id FROM pdf_review_candidate
                                                  WHERE revision_id=? AND canonical_id IS NOT NULL""",(revision,))}
        relations = {v for row in db.execute("""SELECT DISTINCT origin_id,target_id FROM canonical_relation x
            JOIN entity_version v ON v.id=x.version_id AND v.active""") for v in row}
        identities = [dict(r) for r in db.execute("SELECT id,category,scope,name_es,name_en FROM canonical_entity ORDER BY id")]
        states = status_before(db,identities)
        cases = []
        statistics = defaultdict(Counter)
        samples = defaultdict(list)
        for identity in identities:
            key = identity["id"]
            state = states[key]
            category = state["category"]
            p = state["selected_payload"]
            shown = meaningful(p)-{"snapshot_fields","row_text","foundry_system_fields","price_text","local_excerpt"}
            profile = from_catalogue(category,p)
            meaningful_available = state["fields"]
            count = statistics[category]
            count.update(identities=1,selected_version_has_data=bool(shown or profile),historical_has_data=bool(meaningful_available),
                         linked_document=key in associations,has_relations=key in relations,
                         spanish=bool(identity["name_es"]),english=bool(identity["name_en"]),
                         bilingual=bool(identity["name_es"] and identity["name_en"]))
            unused = meaningful_available-meaningful(p)
            if unused:
                count["fields_outside_selected_version"] += len(unused)
            cases.append({"id":key,"category":category,"selected_version":state["selected_version"],
                          "selected_source":state["selected_source"],"sources":sorted(state["sources"]),
                          "state":"data" if shown or profile else "other_records" if meaningful_available else
                          "document" if key in associations else "name_or_reference",
                          "available_fields":sorted(meaningful_available),"fields_outside_selected_version":sorted(unused)})
            samples[category].append(key)
        digest_key = lambda k: hashlib.sha256((revision+"/control/"+k).encode()).hexdigest()
        return {"revision":revision,"sources":sources,"candidates":inventory_rows,"categories":statistics,
                "identities":cases,"independent_sample":{k:sorted(ids,key=digest_key)[:3] for k,ids in samples.items()}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=DATABASE)
    parser.add_argument("--revision",default=REVISION)
    parser.add_argument("--output",type=Path,default=OUT/"INVENTARIO_ANTES.json")
    args = parser.parse_args(argv)
    result = collect(Catalog(args.db),args.revision)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(args.output,len(result["identities"]),len(result["categories"]))


if __name__=="__main__":
    main()
