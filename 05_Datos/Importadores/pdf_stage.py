"""Inventario, caché incremental y área de revisión de extracciones PDF."""
import json
import os
import re
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pymupdf

from common import DATA, ROOT, REPORTS, compact, decode, digest, normalized, sha, write_json
from documents import TOC_ENTRY
from pdf_extractors import (
    VERSION as EXTRACTOR_VERSION, creatures, find_creatures, find_spells, magic_items, make, patch_value, spells,
)
from pdf_layout import VERSION as LAYOUT_VERSION, Block, body_lines, page_data
from pdf_profiles import backgrounds, lair, options, scoped_heading
from pdf_tables import VERSION as TABLE_VERSION, join_table_segments, tables, vector_table

VERSIONS = {"layout":LAYOUT_VERSION,"extractors":EXTRACTOR_VERSION,"tables":TABLE_VERSION,
            "pymupdf":pymupdf.VersionBind}
PILOT = {
    "phb": ((19,23),(48,52),(127,134),(146,148),(150,157),(166,174),(195,197),
            (219,221),(227,232),(233,237),(253,255),(264,272),(281,284)),
    "dmg": ((143,145),(181,185),(199,203),(257,260)),
    "mm": ((13,16),(98,103),(188,190),(205,208),(343,346)),
    "tce": ((11,14),(79,84),(110,118)),
    "xge": ((7,9),(16,18),(23,25),(73,77),(165,172)),
    "mpmm": ((10,12),(102,104),(139,142)),
}
PILOT_QUALITY = "2.2"


@contextmanager
def extraction_lock(path):
    """Un bloqueo del SO se libera también si termina el proceso."""
    lock = path.with_suffix(path.suffix+".pdf.lock")
    with lock.open("a+b") as handle:
        if os.name=="nt":
            import msvcrt
            if not handle.tell():
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:
                raise RuntimeError("Ya existe una extracción PDF sobre esta base") from exc
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield


def manuals(db,selected):
    configured = decode(DATA/"Esquemas/manuals.json")
    recognized = {book["id"] for book in configured}
    if set(selected)-recognized:
        raise ValueError(f"Manuales desconocidos: {sorted(set(selected)-recognized)}")
    files = sorted((ROOT/"04_Recursos/01_Manuales").glob("*.pdf"))
    for book in configured:
        sid = book["id"]
        if selected and sid not in selected:
            continue
        pattern = normalized(book["match"])
        matches = [p for p in files if pattern in normalized(p.stem)]
        if len(matches)!=1:
            raise ValueError(f"{sid}: se esperaba un PDF local y se encontraron {len(matches)}")
        previous = db.execute("SELECT sha256,metadata FROM document WHERE source_id=?",(sid,)).fetchone()
        yield book,matches[0],previous


def store_document(db,book,path,document,previous):
    checksum = sha(path)
    verified = bool(previous and previous["sha256"]==checksum)
    metadata = {k:v for k,v in book.items() if k!="match"}
    index = json.loads(previous["metadata"]).get("contents",[]) if verified else []
    labels = document.get_page_labels()
    metadata.update(language="es",ruleset="2014",file=path.relative_to(ROOT).as_posix(),outline=document.get_toc(),
                    edition_verified=verified,page_labels=labels,prior_contents=index,pdf_metadata=document.metadata)
    db.execute("""INSERT INTO pdf_document(source_id,digest,page_count,metadata) VALUES(?,?,?,?)
                  ON CONFLICT(source_id,digest) DO UPDATE SET metadata=excluded.metadata""",
               (book["id"],checksum,len(document),compact(metadata)))
    doc_id = db.execute("SELECT id FROM pdf_document WHERE source_id=? AND digest=?",(book["id"],checksum)).fetchone()[0]
    return doc_id,metadata


def record_inventory(db,doc_id,metadata):
    entries = []
    count = db.execute("SELECT page_count FROM pdf_document WHERE id=?",(doc_id,)).fetchone()[0]
    for level,title,physical in metadata["outline"]:
        if isinstance(physical,int) and 1<=physical<=count and title.strip():
            entries.append((doc_id,physical,"outline","heading",title,str(level)))
    for item in metadata["prior_contents"]:
        physical = item.get("pdf_page") or ((item.get("printed_page") or 0)+(metadata.get("page_offset") or 0))
        if item.get("title","").strip() and 1<=physical<=count:
            entries.append((doc_id,physical,"previous_index","mention",item["title"],
                            str(item.get("index_pdf_page",item.get("level","")))))
    if metadata["edition_verified"]:
        entries.extend(db.execute("""SELECT ?,page,method,category,title,cast(index_page AS TEXT)
            FROM manual_inventory WHERE source_id=?""",(doc_id,metadata["id"])))
    db.executemany("INSERT OR IGNORE INTO pdf_inventory VALUES(?,?,?,?,?,?)",entries)


def store_page(db,run_id,doc_id,book,page,document,layout_key,ocr):
    start = time.perf_counter()
    physical = page.number+1
    cached = db.execute("""SELECT id FROM pdf_page WHERE document_id=? AND physical=? AND layout_version=?""",
                        (doc_id,physical,layout_key)).fetchone()
    if cached:
        page_id = cached["id"]
    else:
        data = page_data(book,document,page,ocr)
        printed,printed_method,kind,method,flags,geometry,blocks = data
        page_id = db.execute("""INSERT INTO pdf_page
                 (document_id,physical,printed,printed_method,layout_version,layout,method,flags,geometry,run_id)
                 VALUES(?,?,?,?,?,?,?,?,?,?)""",
                 (doc_id,physical,printed,printed_method,layout_key,kind,method,compact(flags),compact(geometry),run_id)).lastrowid
        db.executemany("INSERT INTO pdf_block VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(
            (page_id,b.ordinal,b.native,b.group,b.region,b.kind,compact(b.box),b.font,b.size,b.flags,b.raw,b.text)
            for b in blocks
        ))
        db.executemany("INSERT INTO pdf_correction VALUES(?,?,?,?,?,?,?)",(
            (page_id,b.ordinal,"spacing_or_unicode","Normalización de espacio y ligaduras Unicode",
             "structural",b.raw,b.text) for b in blocks if b.raw!=b.text
        ))
        inventory = []
        if physical<=7 and book.get("page_offset") is not None:
            for b in blocks:
                if match:=TOC_ENTRY.match(b.text):
                    page_no = int(match[2])+book["page_offset"]
                    if 1<=page_no<=len(document):
                        inventory.append((doc_id,page_no,"printed_index","mention",match[1],str(physical)))
        # Structural anchors are independent of outlines and of body extraction.
        readable = body_lines(blocks)
        for _,_,title,*_ in find_spells(readable):
            inventory.append((doc_id,physical,"visual_anchor","spell"," ".join(b.text for b in title),str(title[0].ordinal)))
        for _,_,title,*_ in find_creatures(readable):
            inventory.append((doc_id,physical,"visual_anchor","creature"," ".join(b.text for b in title),str(title[0].ordinal)))
        if book.get("page_offset") is not None:
            for b in readable:
                cat,_ = scoped_heading(book["id"],b)
                if cat in ("feat","class","subclass","race","subrace"):
                    inventory.append((doc_id,physical,"visual_heading",cat,b.text,str(b.ordinal)))
        db.executemany("INSERT OR IGNORE INTO pdf_inventory VALUES(?,?,?,?,?,?)",inventory)
    elapsed = (time.perf_counter()-start)*1000
    db.execute("INSERT INTO pdf_run_page VALUES(?,?,?,?)",(run_id,page_id,bool(cached),elapsed))
    return page_id,bool(cached),elapsed


def load_blocks(db,page_id,physical):
    return [Block(physical,r["ordinal"],r["native_order"],r["native_block"],tuple(json.loads(r["bbox"])),
                  r["raw"],r["reconstructed"],r["font"],r["font_size"],r["flags"],r["region"],r["kind"],page_id)
            for r in db.execute("SELECT * FROM pdf_block WHERE page_id=? ORDER BY ordinal",(page_id,))]


def chapter_paths(outline,numbers):
    result = {}
    entries = sorted((page,i,level,title) for i,(level,title,page) in enumerate(outline) if page>0)
    stack = []
    cursor = 0
    for physical in sorted(numbers):
        while cursor<len(entries) and entries[cursor][0]<=physical:
            _,_,level,title = entries[cursor]
            stack = [(rank,name) for rank,name in stack if rank<level]
            stack.append((level,title))
            cursor += 1
        result[physical] = [title for _,title in stack]
    return result


class Resolver:
    """Los nombres dan candidatos. La procedencia y los campos contrastan su identidad."""
    def __init__(self,db,sid):
        self.db = db
        self.source = sid
        self.anchor = defaultdict(list)
        self.labels = defaultdict(set)
        self.documented = defaultdict(set)
        for r in db.execute("""SELECT r.*,l.lang,l.name,e.category,s.level,s.school,c.armor_class,c.hp,
                             json_extract(v.payload,'$.parent_entity') AS parent
                             FROM canonical_record r JOIN entity_version v ON v.id=r.version_id
                             JOIN entity e ON e.id=v.entity_id JOIN label l ON l.version_id=v.id AND l.role='name'
                             LEFT JOIN spell s ON s.version_id=v.id LEFT JOIN creature c ON c.version_id=v.id
                             WHERE r.active AND r.source_id=? AND r.page IS NOT NULL""",(sid,)):
            self.anchor[(r["page"],r["category"])].append(r)
        for r in db.execute("""SELECT l.canonical_id,l.name,e.category FROM canonical_label l
                               JOIN canonical_entity e ON e.id=l.canonical_id WHERE l.lang='es'"""):
            self.labels[(r["category"],normalized(r["name"]).replace(" ",""))].add(r["canonical_id"])
        for r in db.execute("""SELECT r.canonical_id,n.page,n.name FROM identity_name n
                               JOIN canonical_record r ON r.version_id=n.version_id
                               WHERE n.source_id=? AND n.lang='es' AND n.page IS NOT NULL AND r.active""",(sid,)):
            self.documented[(r["canonical_id"],r["page"])].add(r["name"])

    def resolve(self,item):
        if item.category in ("heading","table"):
            return "documentary",None,None,{}
        physical = item.anchor.physical
        name = normalized(item.context.get("owner_title",item.name))
        category = "creature" if item.category=="lair" else item.category
        anchors = self.anchor[(physical,category)]
        if item.category=="lair":
            anchors = anchors+self.anchor[(physical-1,category)]
        same = [r for r in anchors if normalized(r["name"])==name]
        named = self.labels[(category,name.replace(" ",""))]
        if not same and named:
            same = [r for r in anchors if r["canonical_id"] in named and r["kind"] not in ("alias","reference","fragment","heading")]
        if item.category=="spell":
            same = [r for r in same if r["level"]==item.fields.get("level") and r["school"]==item.fields.get("school")]
        if item.category=="creature":
            same = [r for r in same if r["armor_class"]==item.fields.get("armor_class") and r["hp"]==item.fields.get("hit_points")]
        if item.context.get("owner"):
            owner = item.context["owner"]
            same = [r for r in same if r["parent"] is None or r["parent"].endswith(":"+owner)]
        ids = sorted({r["canonical_id"] for r in same})
        if len(ids)==1:
            row = max(same,key=lambda r: (r["external_id"].startswith("01b:"),r["version_id"]))
            extras = {"basis":"source_page_and_anchor","source_kind":row["kind"]}
            if item.category=="magic_item":
                configs = self.db.execute("""SELECT DISTINCT parameter_key FROM identity_configuration
                                            WHERE family_id=? ORDER BY parameter_key""",(ids[0],))
                extras["existing_configurations"] = [c[0] for c in configs]
            return "matched",ids[0],row["version_id"],extras
        hypotheses = sorted(set(ids)|named)
        if hypotheses:
            return "ambiguous",None,None,{"hypotheses":hypotheses,"basis":"title_or_incompatible_anchor"}
        return "new_candidate",None,None,{"basis":"no_corroborated_anchor"}


def stage_item(db,run_id,document_key,version,resolver,item):
    status,target,origin,detail = resolver.resolve(item)
    alternatives = resolver.documented[(target,item.anchor.physical)]
    if len(alternatives)==1:
        corrected = next(iter(alternatives))
        if normalized(corrected)!=normalized(item.name):
            patch_value(item,"name",corrected,"Nombre documentado de la misma identidad, fuente y página del catálogo previo.")
    if detail.get("source_kind")=="revision" and item.category=="creature":
        item.kind = "revision"
    identity = digest([document_key,item.anchor.physical,item.anchor.ordinal,item.category,
                       item.context.get("table_key"),item.context.get("table_row")])
    method = item.category
    db.execute("""INSERT INTO pdf_candidate VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (identity,item.anchor.page_id,item.anchor.ordinal,method,version,run_id,item.category,item.name,item.kind,
                status,target,origin,compact({**item.context,**detail}),compact(item.fields),compact(item.flags)))
    db.executemany("INSERT INTO pdf_field VALUES(?,?,?,?,?,?,?,?,?)",(
        (identity,path,b.page_id,b.ordinal,n,compact(item.fields[path] if len(blocks)==1 else b.text),state,"geometry",
         "documented" if state=="contrasted" else "ambiguous" if state=="ambiguous" else "candidate")
        for path,(blocks,state) in item.evidence.items() for n,b in enumerate(blocks)
    ))
    db.executemany("INSERT INTO pdf_table_cell VALUES(?,?,?,?,?,?,?,?,?)",(
        (identity,row,col,rs,cs,page_id,compact(rect),raw,compact(val) if val is not None else None)
        for row,col,rs,cs,page_id,rect,raw,val in item.cells
    ))


def stage_range(db,run_id,document_id,book,document,metadata,selected,layout_key,*,cell_ocr=False,
                visual_cells=None,recipe_tag=None,batch=None,validate_batch=None):
    if not selected:
        return {"cached":False,"candidates":0,"elapsed_ms":0,"extractor_ms":{}}
    recipe = digest([VERSIONS,PILOT_QUALITY,layout_key,selected,cell_ocr]+([recipe_tag] if recipe_tag else [])
                    +([batch] if batch else []))
    exists = db.execute("SELECT candidate_count FROM pdf_recipe WHERE document_id=? AND fingerprint=?",
                        (document_id,recipe)).fetchone()
    if exists:
        return {"cached":True,"candidates":exists[0],"elapsed_ms":0,"extractor_ms":{}}
    started = time.perf_counter()
    sid = book["id"]
    selected_ids = dict(selected)
    paths = chapter_paths(metadata["outline"],selected_ids)
    resolver = Resolver(db,sid)
    document_key = (sid,db.execute("SELECT digest FROM pdf_document WHERE id=?",(document_id,)).fetchone()[0],layout_key)
    all_items = []
    timings = Counter()
    verified = metadata["edition_verified"]
    ocr_pages = {}
    visual_cells = visual_cells or {}
    def visual_cell(page,rect):
        x0,y0,x1,y1 = rect
        matching = [r for r in visual_cells.get(page.number+1, ())
                    if x0<=r["x"]<x1 and y0<=r["y"]<y1]
        if len(matching)==1:
            cell = matching[0]
            return (cell["text"],cell["origin"]) if "origin" in cell else cell["text"]
        return None
    def read_cell(page,rect):
        if page.number not in ocr_pages:
            try:
                ocr_pages[page.number] = windows_page_words(page,"es-ES")
            except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired):
                ocr_pages[page.number] = {"lines":[]}
        left,top,right,bottom = rect
        words = [w["text"] for line in ocr_pages[page.number]["lines"] for w in line["words"]
                 if left<=(w["bbox"][0]+w["bbox"][2])/2<=right and top<=(w["bbox"][1]+w["bbox"][3])/2<=bottom]
        return " ".join(words)
    for group in consecutive(selected):
        blocks = {physical:load_blocks(db,page_id,physical) for physical,page_id in group}
        prepared_tables = []
        grids = defaultdict(list)
        for physical,region in blocks.items():
            records = list(tables(document[physical-1],region,sid,edition_verified=verified,
                                  ocr_cell=read_cell if cell_ocr else None,visual_cell=visual_cell))
            if sid in ("dmg","xge") and region and physical in (144,166):
                records.extend(vector_table(document[physical-1],region))
            prepared_tables.extend(records)
            for record in records:
                if record.category=="table" and "table_bounds" in record.fields:
                    grids[physical].append(record.fields["table_bounds"])
        def table_text(b):
            return any(x0-2<=b.x<x1 and y0-2<=b.y<y1 and b.box[2]<=x1+8
                       for x0,y0,x1,y1 in grids[b.physical])
        rows = [b for part in blocks.values() for b in body_lines(part) if not table_text(b)]
        starts = list(find_creatures(rows))
        spell_starts = list(find_spells(rows))
        def capture(name,generator):
            start = time.perf_counter()
            records = list(generator)
            timings[name] += (time.perf_counter()-start)*1000
            return records
        source = sid if verified else ""
        localized_spells = capture("spells",spells(rows,{i for i,*_ in starts},source=source))
        profiles = capture("creatures",creatures(rows,{i for i,*_ in spell_starts},source=source))
        for _,item in profiles:
            if item.category!="summon":
                continue
            owners = [spell for _,spell in localized_spells if spell.anchor.physical in (item.anchor.physical-1,item.anchor.physical)
                      and normalized(item.name) in normalized(" ".join(spell.fields.get("paragraphs",[])))]
            if len(owners)==1:
                item.context["owner_title"] = owners[0].name
                item.add("spell_heading",owners[0].name,[owners[0].anchor],"found")
        all_items.extend(item for _,item in localized_spells+profiles)
        all_items.extend(item for _,item in capture("magic_items",magic_items(rows,{i for i,*_ in spell_starts+starts})))
        background_profiles = capture("backgrounds",backgrounds(rows,sid if verified else ""))
        all_items.extend(item for _,item in background_profiles)
        ruled = capture("class_race_feat_rules",options(rows,sid if verified else "",paths))
        reserved = {(item.anchor.page_id,item.anchor.ordinal) for _,item in localized_spells+profiles}
        all_items.extend(item for _,item in ruled if (item.anchor.page_id,item.anchor.ordinal) not in reserved)
        all_items.extend(item for _,item in capture("lair",lair(rows,[item for _,item in profiles])))
        bg_profiles = [profile for _,profile in background_profiles]
        def precedes(first,last):
            return (first.physical,first.ordinal)<(last.physical,last.ordinal)
        markers = []
        for line in rows:
            if normalized(line.text).replace(" ","").startswith("caracteristicasrecomendadas"):
                predecessors = [profile for profile in bg_profiles if precedes(profile.anchor,line)]
                if predecessors:
                    markers.append((line,predecessors[-1]))
        for table in prepared_tables:
            if table.category!="table":
                continue
            table.context["owner_status"] = "pending"
            table_type = table.fields.get("table_type")
            owner, signals = None, []
            if table_type in ("personality","ideal","bond","flaw"):
                nearest_markers = [(line,profile) for line,profile in markers if
                                   table.anchor.physical-line.physical in (0,1,2) and precedes(line,table.anchor)]
                if nearest_markers:
                    marker,owner = nearest_markers[-1]
                    signals = [marker]
            elif table_type=="specialty":
                predecessors = [profile for profile in bg_profiles if precedes(profile.anchor,table.anchor)]
                if predecessors:
                    owner = predecessors[-1]
            elif table_type=="progression":
                possible = [profile for _,profile in ruled if profile.category in ("class","subclass") and
                            table.anchor.physical-profile.anchor.physical in (0,1,2) and precedes(profile.anchor,table.anchor)]
                same_document = [profile for profile in possible if profile.anchor.physical==table.anchor.physical]
                owner = (same_document or possible)[-1] if possible else None
                if owner is None and table.fields["column_keys"][:2]==["level","proficiency"]:
                    x,y,*_ = table.fields["table_bounds"]
                    class_caption = next((b for b in blocks[table.anchor.physical] if abs(b.x-x)<25 and
                                          0<y-b.y<45 and normalized(b.text).startswith(("el ","la "))),None)
                    if class_caption:
                        title = table.name.partition(" de ")[2].capitalize()
                        if title:
                            table.context.update(owner_status="section",owner_title=title,owner_category="class")
                            table.add("documentary_owner",title,[class_caption,table.anchor],"structured")
            if owner:
                table.context.update(owner_status="proposed",owner_title=owner.name,owner_category=owner.category,
                                     owner_ordinal=owner.anchor.ordinal)
                table.add("documentary_owner",owner.name,[owner.anchor,*signals],"found")
            elif table_type in ("equipment","weapon","armor","tool","treasure","feat_index"):
                path = paths.get(table.anchor.physical,[])
                if path:
                    table.context.update(owner_status="section",owner_title=path[0])
                    table.add("documentary_owner",path[0],[table.anchor],"found")
        all_items.extend(prepared_tables)
        if batch:
            first,last = batch["pages"]
            anchored = {(item.anchor.physical, normalized(item.name).replace(" ","")) for item in all_items}
            anchors = defaultdict(list)
            for line in rows:
                if first<=line.physical<=last and len(line.text)<=140:
                    anchors[line.physical,normalized(line.text).replace(" ","")].append(line)
            for physical,category,name,method in db.execute("""
                SELECT physical,category,title,method FROM pdf_inventory WHERE document_id=?
                AND physical BETWEEN ? AND ? AND method IN ('pdf-outline','printed-contents','profile-index')
                ORDER BY physical,category,title,method""",(document_id,first,last)):
                key = physical,normalized(name).replace(" ","")
                if key not in anchored and len(anchors[key])==1:
                    entry = make("heading",anchors[key],"heading")
                    entry.context.update(inventory_category=category,inventory_method=method,
                                         structural_status="pending")
                    entry.flags.append("inventory_heading_only")
                    all_items.append(entry)
                    anchored.add(key)
    by_id = {}
    for item in join_table_segments(all_items):
        if batch and not batch["pages"][0]<=item.anchor.physical<=batch["pages"][1]:
            continue
        coords = (item.anchor.page_id,item.anchor.ordinal,item.category,item.context.get("table_key"),
                  item.context.get("table_row"))
        if coords in by_id:
            continue
        by_id[coords] = item
    with db:
        # Publication of the staged snapshot and the associated cache marker is atomic.
        if batch:
            db.execute("""DELETE FROM pdf_candidate WHERE page_id IN (SELECT id FROM pdf_page
                          WHERE document_id=? AND layout_version=? AND physical BETWEEN ? AND ?)""",
                       (document_id,layout_key,*batch["pages"]))
            db.execute("""DELETE FROM pdf_recipe WHERE document_id=? AND run_id IN
                          (SELECT id FROM pdf_run WHERE json_extract(metrics,'$.batch')=?)""",
                       (document_id,batch["id"]))
        else:
            db.execute("""DELETE FROM pdf_candidate WHERE page_id IN
                       (SELECT id FROM pdf_page WHERE document_id=?)""",(document_id,))
            db.execute("DELETE FROM pdf_recipe WHERE document_id=?",(document_id,))
        for item in by_id.values():
            stage_item(db,run_id,document_key,EXTRACTOR_VERSION,resolver,item)
        db.execute("INSERT INTO pdf_recipe VALUES(?,?,?,?)",(document_id,recipe,run_id,len(by_id)))
        if validate_batch:
            validate_batch(db,run_id,recipe,(time.perf_counter()-started)*1000,dict(timings))
    return {"cached":False,"candidates":len(by_id),"elapsed_ms":(time.perf_counter()-started)*1000,
            "extractor_ms":dict(timings),"ocr_pages":len(ocr_pages)}


def consecutive(selected):
    result = []
    for entry in selected:
        if not result or entry[0]!=result[-1][-1][0]+1:
            result.append([])
        result[-1].append(entry)
    return result


def working_set():
    if os.name!="nt":
        from resource import getrusage,RUSAGE_SELF
        return getrusage(RUSAGE_SELF).ru_maxrss*(1 if os.uname().sysname=="Darwin" else 1024)
    import ctypes
    class MemoryCounters(ctypes.Structure):
        _fields_ = [("cb",ctypes.c_ulong),("faults",ctypes.c_ulong),("peak",ctypes.c_size_t),
                    ("working",ctypes.c_size_t),("pool_peak",ctypes.c_size_t),("pool",ctypes.c_size_t),
                    ("nonpaged_peak",ctypes.c_size_t),("nonpaged",ctypes.c_size_t),
                    ("pagefile",ctypes.c_size_t),("pagefile_peak",ctypes.c_size_t)]
    counters = MemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    current = ctypes.windll.kernel32.GetCurrentProcess
    current.restype = ctypes.c_void_p
    measured = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(current()),ctypes.byref(counters),counters.cb)
    return counters.peak if measured else None


def run(db,path,scope,selected=(),*,ocr=False,cell_ocr=False,report_folder=REPORTS,visual_cells=None,recipe_tag=None):
    layout_key = f"{LAYOUT_VERSION}:{pymupdf.VersionBind}:{'ocr' if ocr else 'native'}"
    started = time.perf_counter()
    with extraction_lock(path):
        with db:
            db.execute("UPDATE pdf_run SET status='interrupted' WHERE status='running'")
            run_id = db.execute("INSERT INTO pdf_run(scope,status,versions) VALUES(?,'running',?)",
                                (scope,compact(VERSIONS))).lastrowid
        output = {"run":run_id,"scope":scope,"documents":{}}
        try:
            for book,file,previous in manuals(db,selected):
                sid = book["id"]
                start = time.perf_counter()
                with pymupdf.open(file) as document:
                    with db:
                        doc_id,metadata = store_document(db,book,file,document,previous)
                        record_inventory(db,doc_id,metadata)
                    pages, chosen, cache_hits, page_ms = len(document),[],0,0
                    enabled_pages = {p for start_p,end_p in PILOT.get(sid,()) for p in range(start_p,end_p+1)}
                    page_book = book if metadata["edition_verified"] else {**book,"page_offset":None}
                    for index in range(0,pages,16):
                        with db:
                            for p in range(index,min(index+16,pages)):
                                page_id,cached,elapsed = store_page(db,run_id,doc_id,page_book,document[p],document,layout_key,ocr)
                                page_ms += elapsed
                                cache_hits += cached
                                if scope=="pilot" and p+1 in enabled_pages:
                                    chosen.append((p+1,page_id))
                    observations = (visual_cells or {}).get(sid,{})
                    if observations and observations["digest"]!=sha(file):
                        raise ValueError(f"{sid}: la edición no coincide con los recortes transcritos.")
                    stages = stage_range(db,run_id,doc_id,book,document,metadata,chosen,layout_key,cell_ocr=cell_ocr,
                                         visual_cells={int(k):v for k,v in observations.get("pages",{}).items()},
                                         recipe_tag=recipe_tag)
                    output["documents"][sid] = {"pages":pages,"cached_pages":cache_hits,"page_ms":page_ms,
                                                "edition_verified":metadata["edition_verified"],"pilot_pages":len(chosen),
                                                "seconds":time.perf_counter()-start,"specialized":stages}
        except BaseException:
            with db:
                db.execute("UPDATE pdf_run SET status='failed',finished=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                           (run_id,))
            raise
        output["seconds"] = time.perf_counter()-started
        output["process_peak_bytes"] = working_set()
        with db:
            db.execute("""UPDATE pdf_run SET status='complete',finished=strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                       metrics=? WHERE id=?""",(compact(output),run_id))
        write_json(report_folder/f"phase01c2_run_{run_id}.json",output)
        return output


def review(db,source,physical):
    page = db.execute("""SELECT d.source_id,d.digest,p.* FROM pdf_page p JOIN pdf_document d ON d.id=p.document_id
                         WHERE d.source_id=? AND p.physical=? ORDER BY p.id DESC LIMIT 1""",(source,physical)).fetchone()
    if page is None:
        raise ValueError(f"Página sin analizar: {source} {physical}")
    params = (page["id"],)
    entries = dict(page)
    for title,sql in (
        ("blocks","SELECT * FROM pdf_block WHERE page_id=? ORDER BY ordinal"),
        ("candidates","SELECT * FROM pdf_candidate_page WHERE page_id=? ORDER BY ordinal,id"),
        ("evidence","SELECT * FROM pdf_evidence WHERE candidate_id IN (SELECT id FROM pdf_candidate WHERE page_id=?) ORDER BY candidate_id,path,sequence"),
        ("cells","SELECT * FROM pdf_table_cell WHERE page_id=? ORDER BY candidate_id,row_no,column_no"),
        ("corrections","SELECT * FROM pdf_correction WHERE page_id=? ORDER BY ordinal,kind"),
    ):
        entries[title] = [dict(r) for r in db.execute(sql,params)]
    return entries


def render_review(db,source,physical,output):
    row = db.execute("""SELECT d.metadata,d.digest,p.id FROM pdf_page p JOIN pdf_document d ON d.id=p.document_id
                        WHERE d.source_id=? AND p.physical=? ORDER BY p.id DESC LIMIT 1""",(source,physical)).fetchone()
    if row is None:
        raise ValueError(f"Página sin analizar: {source} {physical}")
    path = ROOT/json.loads(row["metadata"])["file"]
    if sha(path)!=row["digest"]:
        raise ValueError("El PDF local ha cambiado. Vuelve a analizar el documento antes de dibujar las regiones.")
    if output.suffix.lower()!=".png":
        raise ValueError("La revisión visual se guarda en PNG")
    output.parent.mkdir(parents=True,exist_ok=True)
    with pymupdf.open(path) as document:
        page = document[physical-1]
        for b in load_blocks(db,row["id"],physical):
            color = (.8,.4,.1) if b.region==-1 else (.07,.5,.75) if b.region%2==0 else (.56,.16,.68)
            rect = pymupdf.Rect(b.box)
            page.draw_rect(rect,color=color,width=.45,overlay=True)
            page.insert_text((max(2,rect.x0-11),rect.y0+3),str(b.ordinal),fontsize=3.5,color=color,overlay=True)
        page.get_pixmap(matrix=pymupdf.Matrix(1.4,1.4),alpha=False).save(output)


def ocr_review(db,source,physical,language):
    """Compara una página local con el OCR de Windows y mantiene ambas lecturas."""
    row = db.execute("""SELECT d.metadata,d.digest FROM pdf_page p JOIN pdf_document d ON d.id=p.document_id
                        WHERE d.source_id=? AND p.physical=? ORDER BY p.id DESC LIMIT 1""",(source,physical)).fetchone()
    if row is None:
        raise ValueError(f"Página sin analizar: {source} {physical}")
    path = ROOT/json.loads(row["metadata"])["file"]
    if sha(path)!=row["digest"]:
        raise ValueError("El PDF local ha cambiado. Vuelve a analizar el documento antes de comparar OCR.")
    with pymupdf.open(path) as document:
        return {**windows_page_words(document[physical-1],language),"digest":row["digest"]}


def windows_page_words(page,language):
    if os.name!="nt":
        raise ValueError("El comparador de revisión utiliza OCR local de Windows")
    started = time.perf_counter()
    with tempfile.TemporaryDirectory() as temporary:
        scale = min(3.0,3000/max(page.rect.width,page.rect.height))
        page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False).save(Path(temporary)/f"{page.number+1}.png")
        command = ["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",
                   str(Path(__file__).with_name("ocr_windows.ps1")),"-ImageFolder",temporary,"-Language",language,"-Coordinates"]
        result = subprocess.run(command,capture_output=True,encoding="utf-8",timeout=30,check=False)
        if result.returncode:
            raise RuntimeError(f"OCR local no disponible para {language}: {result.stderr.strip()[:500]}")
        data = json.loads(result.stdout)
        for line in data.get("lines",[]):
            for word in line["words"]:
                rendered = pymupdf.Rect(*(coord/scale for coord in word["bbox"]))
                word["bbox"] = list(rendered*page.derotation_matrix)
        return {**data,"method":"windows-ocr","language":language,
                "elapsed_ms":(time.perf_counter()-started)*1000}
