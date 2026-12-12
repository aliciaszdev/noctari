"""Editorial inventory, candidate dispositions and the read-only work catalogue."""
import json
from collections import Counter, defaultdict
from functools import lru_cache

from .model import BOOKS, Invalid, number
from .effective import catalogue_names
from .catalog import challenge_filter
from .reconcile_fields import CORE, name_key, numeric, project


PRIMARY_KINDS = {"entity","partial","revision"}
# Cotejo visual del índice impreso de este ejemplar. Cuenta solo las entradas principales.
PHB_CONTENTS = "e10ee8fb45640d6987d4daaff74990939ee258ce5694c0ee8a8137311a217209"
VERIFIED_TOTALS = {("phb","class"):12,("phb","race"):9}


def has_editorial_content(category, fields):
    observed = project(category,fields,"document","es","entity")
    if category=="feat":
        return bool(observed.get("benefits") and observed.get("description_es"))
    if category=="background":
        return bool(observed.get("skills") and observed.get("starting_equipment"))
    if category in ("spell","creature","class","subclass","race","subrace","lineage"):
        return bool(observed.get("description_es") or
                    len(set(CORE.get(category,())) & observed.keys())>=2)
    if category in ("weapon","armor","shield","tool","equipment","vehicle"):
        return bool({"cost","weight","effects","base_ac","ac_bonus"} & observed.keys())
    return bool(observed.get("description_es") or set(CORE.get(category,())) & observed.keys())


def disposition(candidate, duplicates, observed_index, labels):
    if candidate["kind"] not in PRIMARY_KINDS:
        return "expediente","structural_record"
    if candidate["resolution"]=="rejected":
        return "expediente","rejected_mapping"
    if candidate["canonical_id"] and candidate["origin_version_id"] and candidate["resolution"] in ("proposed","confirmed"):
        return "linked","origin_version"
    if candidate["resolution"]=="ambiguous":
        return "ambiguous","original_ambiguity"
    if duplicates>1 or labels:
        return "ambiguous","competing_names"
    if observed_index or has_editorial_content(candidate["category"],candidate["fields"]):
        return "proposal","independent_index" if observed_index else "documentary_profile"
    return "unlinked","insufficient_field_evidence"


def _row(candidate, state, reason, anchor, issues):
    language = candidate.get("language") or "es"
    return {"id":candidate["id"],"name":candidate["name"],"name_es":candidate["name"] if language=="es" else None,
            "category":candidate["category"],
            "kind":candidate["kind"],"source_id":candidate["source_id"],"physical":candidate["physical"],
            "printed":candidate["printed"],"digest":candidate["digest"],"status":candidate["status"],
            "canonical_id":candidate["canonical_id"],"origin_version_id":candidate["origin_version_id"],
            "state":state,"reason":reason,"independent_matches":anchor,"has_issues":bool(issues),
            "critical":issues.get("critical",0),"type":"candidate","language":language,
            "name_en":candidate["name"] if language=="en" else None,
            "level":candidate["fields"].get("level"),"challenge":candidate["fields"].get("challenge_rating")}


def inventory(catalog,revision):
    with catalog.connection() as db:
        catalog.revision(db,revision)
        independent = [dict(row) for row in db.execute("""SELECT i.source_id,i.category,
            i.entry_key,i.title,i.chapter,i.index_page,i.page,i.method,s.edition
            FROM manual_inventory i JOIN source s ON s.id=i.source_id
            WHERE s.kind='manual' AND s.edition='2014' AND i.method<>'profile-index'
            ORDER BY i.source_id,i.category,i.page,i.entry_key""")]
        rules = defaultdict(list)
        labels = defaultdict(set)
        for row in db.execute("""SELECT c.category,l.name,l.canonical_id FROM canonical_label l
            JOIN canonical_entity c ON c.id=l.canonical_id JOIN source s ON s.id=l.source_id AND s.edition='2014'"""):
            labels[(row["category"],name_key(row["name"]))].add(row["canonical_id"])
        traceable_labels = defaultdict(set)
        for row in db.execute("""SELECT c.category,l.name,l.source_id,coalesce(l.page,r.page) AS page,l.canonical_id
            FROM canonical_label l JOIN canonical_entity c ON c.id=l.canonical_id
            JOIN canonical_record r ON r.version_id=l.version_id AND r.canonical_id=l.canonical_id AND r.active
            JOIN source s ON s.id=l.source_id AND s.kind='manual' AND s.edition='2014'
            WHERE l.source_id=r.source_id AND coalesce(l.page,r.page) IS NOT NULL"""):
            traceable_labels[(row["source_id"],row["category"],row["page"],name_key(row["name"]))].add(row["canonical_id"])
        verified_contents = db.execute("""SELECT 1 FROM pdf_review_page
            WHERE revision_id=? AND source_id='phb' AND physical=5 AND digest=?""",(revision,PHB_CONTENTS)).fetchone()
        for line in independent:
            rules[(line["source_id"],line["category"],line["page"],name_key(line["title"]))].append(line["entry_key"])
        issues = defaultdict(Counter)
        for row in db.execute("""SELECT candidate_id,severity,count(*) n FROM pdf_review_issue
              WHERE revision_id=? AND status='open' GROUP BY candidate_id,severity""",(revision,)):
            issues[row["candidate_id"]][row["severity"]] = row["n"]
        rows = [dict(row,fields=json.loads(row["fields"])) for row in db.execute(
            """SELECT c.*,s.language FROM pdf_review_candidate_page c JOIN source s ON s.id=c.source_id
               WHERE c.revision_id=? AND s.edition='2014' ORDER BY c.source_id,c.physical,c.id""",(revision,))]
    def key(row):
        return row["source_id"],row["category"],name_key(row["name"])
    duplicates = Counter(key(row) for row in rows if row["kind"] in PRIMARY_KINDS)
    seen_by_id = defaultdict(list)
    catalogue = []
    for candidate in rows:
        source,category,normalized = key(candidate)
        anchor = rules[(source,category,candidate["physical"],normalized)]
        state,reason = disposition(candidate,duplicates[key(candidate)],anchor,labels[(category,normalized)])
        entry = _row(candidate,state,reason,anchor,issues[candidate["id"]])
        catalogue.append(entry)
        for match in anchor:
            seen_by_id[(source,category,match)].append(candidate["id"])
    for entry in independent:
        entry["associated_candidates"] = seen_by_id[(entry["source_id"],entry["category"],entry["entry_key"])]
        entry["state"] = "page_and_title" if entry["associated_candidates"] else "index_only"
        entry["identity_found"] = None
    by_id = {row["id"]:row for row in catalogue}
    for entry in independent:
        known = {by_id[k]["canonical_id"] for k in entry["associated_candidates"] if by_id[k]["state"]=="linked"}
        known |= traceable_labels[(entry["source_id"],entry["category"],entry["page"],name_key(entry["title"]))]
        if len(known)==1:
            entry["identity_found"] = next(iter(known))
    measured = [{"manual":manual,"category":category,"expected_total":total,"physical":5,
                 "digest":PHB_CONTENTS,"scope":"encabezados principales del índice impreso"}
                for (manual,category),total in VERIFIED_TOTALS.items() if verified_contents]
    return {"revision":revision,"candidates":catalogue,"independent":independent,"measured":measured}


class Editorial:
    def __init__(self,workspace):
        self.workspace = workspace
        self.catalog = workspace.catalog

    @lru_cache(maxsize=3)
    def _index(self, revision, fingerprint):
        return inventory(self.catalog,revision)

    def index(self,revision):
        stat = self.catalog.path.stat()
        return self._index(revision,(stat.st_mtime_ns,stat.st_size))

    @lru_cache(maxsize=8)
    def _by_id(self, revision, fingerprint):
        return {row["id"]:row for row in self._index(revision,fingerprint)["candidates"]}

    def candidate(self, revision, identifier):
        stat = self.catalog.path.stat()
        return self._by_id(revision,(stat.st_mtime_ns,stat.st_size)).get(identifier)

    def _canonical_page(self, revision, filters, state, local_rows, page, limit):
        # Merge lightweight references first. Only the selected page needs record metadata.
        query = dict(filters,studio="yes")
        query.pop("scope",None)
        with self.workspace.connection() as work:
            names = catalogue_names(work,revision)
        key = name_key(query.get("q"))
        matched = [identifier for identifier,labels in names.items()
                   if key and any(key in name_key(name) for name in labels)]
        sources,columns,criteria,params,_ = self.catalog.canonical_query(query,matched)
        if state=="reviewed":
            criteria.append("""c.id IN (SELECT r.canonical_id FROM canonical_record r
                JOIN entity_version v ON v.id=r.version_id WHERE r.active AND v.review='contrasted')""")
        if state in ("issues","pending"):
            hit = """c.id IN (SELECT pc.canonical_id FROM pdf_review_candidate pc WHERE pc.revision_id=?"""
            if state=="issues":
                hit += """ AND EXISTS(SELECT 1 FROM pdf_review_issue i WHERE i.revision_id=pc.revision_id
                     AND i.candidate_id=pc.id AND i.status='open'))"""
            else:
                hit += " AND pc.status IN ('blocked','review_pending','partial'))"
            criteria.append(hit)
            params.append(revision)
        where = " WHERE " + " AND ".join(criteria) if criteria else ""
        index = {(row["type"],row["id"]):row for row in local_rows}
        references = json.dumps([(row["type"],row["id"],row["name"]) for row in local_rows],ensure_ascii=False)
        direction = "DESC" if filters.get("sort")=="name_desc" else "ASC"
        offset = (page-1)*limit
        with self.catalog.connection() as db:
            total = db.execute(f"SELECT count(*) FROM {sources}{where}",params).fetchone()[0]
            rename = json.dumps({identifier:es or en for identifier,(es,en) in names.items()},ensure_ascii=False)
            keys = db.execute(f"""WITH names(id,name) AS (SELECT key,value FROM json_each(?)),
                entries(type,id,name) AS (
                    SELECT 'canonical',c.id,coalesce((SELECT name FROM names WHERE id=c.id),c.name_es,c.name_en,c.id)
                    FROM {sources}{where}
                    UNION ALL SELECT json_extract(value,'$[0]'),json_extract(value,'$[1]'),json_extract(value,'$[2]')
                    FROM json_each(?))
                SELECT type,id FROM entries
                ORDER BY name_key(name) {direction},type {direction},id {direction} LIMIT ? OFFSET ?""",
                              [rename,*params,references,limit,offset]).fetchall()
            identifiers = [key["id"] for key in keys if key["type"]=="canonical"]
            if identifiers:
                placeholders = ",".join("?" for _ in identifiers)
                index.update({("canonical",row["id"]):dict(row,type="canonical") for row in db.execute(
                    f"SELECT {columns} FROM {sources} WHERE c.id IN ({placeholders})",identifiers)})
        return [index[tuple(key)] for key in keys],total

    def _drafts(self,filters,state):
        if state not in ("all","drafts","homebrew","archived","variants"):
            return []
        query = {"category":filters.get("category"),"q":filters.get("q"),"limit":100}
        if state=="homebrew":
            query["scope"] = "homebrew"
        if state=="variants":
            query["scope"] = "variant"
        if state=="archived":
            query["state"] = "archived"
        elif state in ("drafts","homebrew","variants"):
            query["state"] = "draft"
        result = []
        for page in range(1,10001):
            batch = self.workspace.drafts(dict(query,page=page))
            result.extend(dict(row,type="draft") for row in batch["rows"]
                          if row["scope"]!="proposal" or state in ("drafts","archived"))
            if page*100>=batch["total"]:
                break
        return result

    def listing(self,revision,filters):
        state = filters.get("status") or "all"
        if state not in ("all","reviewed","pending","issues","drafts","homebrew","archived","variants","documentary"):
            raise Invalid("Selecciona un estado del catálogo.")
        page = number(filters.get("page",1),1,10000,"La página")
        limit = number(filters.get("limit",25),1,100,"El tamaño de página")
        category,query,manual = filters.get("category"),name_key(filters.get("q")),filters.get("manual")
        level = number(filters["level"],0,20,"El nivel") if filters.get("level") not in ("",None) else None
        challenge = challenge_filter(filters)
        with self.workspace.connection() as work:
            names = catalogue_names(work,revision,"candidate")
        candidates = []
        for row in self.index(revision)["candidates"]:
            es,en = names.get(revision+"/"+row["id"],(None,None))
            if query and not any(query in name_key(name) for name in (row["name"],es,en)):
                continue
            if ((not category or row["category"]==category) and (not manual or row["source_id"]==manual)
                    and (level is None or level==row["level"])
                    and (challenge is None or numeric(row["challenge"])==challenge)):
                candidates.append(dict(row,name=es or en or row["name"],name_es=es or row["name_es"],
                                       name_en=en or row["name_en"]))
        if state=="documentary":
            visible = candidates
        elif state in ("all","pending","issues"):
            visible = [row for row in candidates if row["state"] in
                       (("proposal",) if state=="all" else ("proposal","unlinked","ambiguous"))
                       and (state!="issues" or row["has_issues"])]
        else:
            visible = []
        drafts = self._drafts(filters,state) if not manual else []
        if level is not None:
            drafts = [row for row in drafts if row.get("level")==level]
        if challenge is not None:
            drafts = [row for row in drafts if numeric((row.get("profile") or {}).get("challenge"))==challenge]
        local_rows = [*visible,*drafts]
        if state in ("drafts","homebrew","archived","variants","documentary"):
            total = 0
            local_rows.sort(key=lambda r:(name_key(r["name"]),r["type"],r["id"]),reverse=filters.get("sort")=="name_desc")
            rows = local_rows[(page-1)*limit:page*limit]
        else:
            rows,total = self._canonical_page(revision,filters,state,local_rows,page,limit)
        candidate_states = Counter(row["state"] for row in candidates)
        return {"rows":rows,"total":total+len(local_rows),"page":page,"limit":limit,
                "counts":{"canonical":total,"proposals":candidate_states["proposal"],
                          "pending":candidate_states["unlinked"]+candidate_states["ambiguous"],
                          "dossiers":len(candidates),"drafts":len(drafts)}}


def editorial_counts(index, categories):
    totals = {name:Counter() for name in set(categories)|{row["category"] for row in index["candidates"]}}
    by_manual = defaultdict(Counter)
    for row in index["independent"]:
        stats = by_manual[(row["source_id"],row["category"])]
        stats["observed_index"] += 1
        stats["index_with_candidate"] += bool(row["associated_candidates"])
        stats["index_with_identity"] += bool(row["identity_found"])
    for row in index["candidates"]:
        stats = totals[row["category"]]
        stats["extracted_candidates"] += 1
        stats[row["state"]] += 1
        stats["record_with_open_issues"] += row["has_issues"]
        book = by_manual[(row["source_id"],row["category"])]
        book.update({"extracted_candidates":1,row["state"]:1,"record_with_open_issues":int(row["has_issues"])})
    measured = {(row["manual"],row["category"]):row for row in index["measured"]}
    rows = [{"manual":manual,"category":category,"expected_total":None,"coverage":"desconocida",
             **(measured[(manual,category)]|{"coverage":"medible"} if (manual,category) in measured else {}),
             **{key:int(value) for key,value in by_manual[(manual,category)].items()}}
            for manual in BOOKS for category in sorted(totals)]
    return {"categories":{key:dict(totals[key]) for key in sorted(totals)},"manuals":rows}
