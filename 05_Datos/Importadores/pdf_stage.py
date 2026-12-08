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
    VERSION as EXTRACTOR_VERSION, creatures, find_creatures, find_spells, magic_items, patch_value, spells,
)
from pdf_layout import VERSION as LAYOUT_VERSION, Block, body_lines, page_data
from pdf_profiles import backgrounds, lair, options, scoped_heading
from pdf_tables import VERSION as TABLE_VERSION, join_table_segments, tables, vector_table

VERSIONS = {"layout":LAYOUT_VERSION,"extractors":EXTRACTOR_VERSION,"tables":TABLE_VERSION,
            "pymupdf":pymupdf.VersionBind}
PILOT = {
    "phb": ((19,23),(48,52),(127,132),(146,148),(150,157),(166,173),(195,197),
            (219,221),(227,232),(233,237),(253,255),(264,272),(281,284)),
    "dmg": ((143,145),(181,184),(199,202),(257,260)),
    "mm": ((13,16),(98,103),(188,190),(205,208),(343,346)),
    "tce": ((11,14),(79,84),(110,116)),
    "xge": ((7,9),(16,18),(23,25),(73,77),(165,172)),
    "mpmm": ((10,12),(102,104),(139,142)),
}
PILOT_QUALITY = "1.4"
SELECTED_CORRECTIONS = {
    ("phb",265,"ula atronadora"):("Ola atronadora","Cabecera visible contrastada en la impresión local y en el DRS 5.1."),
    ("phb",254,"in detectable"):("Indetectable","Cabecera visible contrastada y denominada en el DRS 5.1."),
    ("phb",255,"1 nvisibilidad"):("Invisibilidad","Cabecera visible contrastada y denominada en el DRS 5.1."),
    ("xge",8,"colegio de jos susurros"):("Colegio de los Susurros","Tabla editorial cotejada con el encabezado del capítulo."),
    ("xge",17,"c olegio de los susurro s"):("Colegio de los Susurros","Espaciado contrastado en la cabecera renderizada."),
    ("phb",196,"tiradas de ata ue"):("Tiradas de ataque","Glifo recuperado del encabezado renderizado."),
    ("xge",75,"magia de los elfo s de los b o sques"):("Magia de los elfos de los bosques","Espaciado y continuidad cotejados en la cabecera renderizada."),
}
KNOWN_FLAGS = ("guivemo","jos susurros","1 nvisibilidad","1 ndetectable","ula atronadora","tiradas de ata ue")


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
        for r in db.execute("""SELECT r.*,l.lang,l.name,e.category,s.level,s.school,c.armor_class,c.hp,
                             json_extract(v.payload,'$.parent_entity') AS parent
                             FROM canonical_record r JOIN entity_version v ON v.id=r.version_id
                             JOIN entity e ON e.id=v.entity_id JOIN label l ON l.version_id=v.id AND l.role='name'
                             LEFT JOIN spell s ON s.version_id=v.id LEFT JOIN creature c ON c.version_id=v.id
                             WHERE r.active AND r.source_id=? AND r.page IS NOT NULL""",(sid,)):
            self.anchor[(r["page"],r["category"])].append(r)
        for r in db.execute("""SELECT l.canonical_id,l.name,e.category FROM canonical_label l
                               JOIN canonical_entity e ON e.id=l.canonical_id WHERE l.lang='es'"""):
            self.labels[(r["category"],normalized(r["name"]))].add(r["canonical_id"])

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
        named = self.labels[(category,name)]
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


def stage_range(db,run_id,document_id,book,document,metadata,selected,layout_key):
    if not selected:
        return {"cached":False,"candidates":0,"elapsed_ms":0,"extractor_ms":{}}
    recipe = digest([VERSIONS,PILOT_QUALITY,layout_key,selected])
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
    for group in consecutive(selected):
        blocks = {physical:load_blocks(db,page_id,physical) for physical,page_id in group}
        rows = [b for part in blocks.values() for b in body_lines(part)]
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
        all_items.extend(item for _,item in capture("backgrounds",backgrounds(rows,sid)))
        ruled = capture("class_race_feat_rules",options(rows,sid if verified else "",paths))
        reserved = {(item.anchor.page_id,item.anchor.ordinal) for _,item in localized_spells+profiles}
        all_items.extend(item for _,item in ruled if (item.anchor.page_id,item.anchor.ordinal) not in reserved)
        all_items.extend(item for _,item in capture("lair",lair(rows,[item for _,item in profiles])))
        for physical,region in blocks.items():
            all_items.extend(capture("tables",tables(document[physical-1],region,sid,edition_verified=verified)))
            if sid in ("dmg","xge") and region and physical in (144,166):
                all_items.extend(capture("vector_grids",vector_table(document[physical-1],region)))
    by_id = {}
    for item in join_table_segments(all_items):
        coords = (item.anchor.page_id,item.anchor.ordinal,item.category,item.context.get("table_key"),
                  item.context.get("table_row"))
        if coords in by_id:
            continue
        fix = SELECTED_CORRECTIONS.get((sid,item.anchor.physical,normalized(item.name))) if verified else None
        if verified and sid=="xge" and item.anchor.physical==17 and normalized(item.name).replace(" ","")=="colegiodelossusurros":
            fix = ("Colegio de los Susurros","Espaciado contrastado en la cabecera renderizada.")
        if fix:
            patch_value(item,"name",fix[0],fix[1])
        elif any(flag in normalized(item.name) for flag in KNOWN_FLAGS):
            item.flags.append("known_heading_error")
        if (verified and sid=="phb" and item.anchor.physical==235 and normalized(item.name)=="deseo"
            and item.fields.get("duration")=="[nstantáneo"):
            patch_value(item,"duration","Instantáneo","Inicial cotejada en el PDF renderizado.")
            item.flags.remove("suspect_duration")
        if (verified and sid=="phb" and item.anchor.physical==196 and normalized(item.name)=="tiradas de ataque"
            and any("ld20" in paragraph for paragraph in item.fields.get("paragraphs",[]))):
            corrected = [paragraph.replace("lanza ld20","lanza 1d20") for paragraph in item.fields["paragraphs"]]
            patch_value(item,"paragraphs",corrected,"Dado 1d20 cotejado en el inicio de la sección renderizada.")
        by_id[coords] = item
    with db:
        # Publication of the staged snapshot and the associated cache marker is atomic.
        db.execute("""DELETE FROM pdf_candidate WHERE page_id IN
                   (SELECT id FROM pdf_page WHERE document_id=?)""",(document_id,))
        db.execute("DELETE FROM pdf_recipe WHERE document_id=?",(document_id,))
        for item in by_id.values():
            stage_item(db,run_id,document_key,EXTRACTOR_VERSION,resolver,item)
        db.execute("INSERT INTO pdf_recipe VALUES(?,?,?,?)",(document_id,recipe,run_id,len(by_id)))
    return {"cached":False,"candidates":len(by_id),"elapsed_ms":(time.perf_counter()-started)*1000,"extractor_ms":dict(timings)}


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


def run(db,path,scope,selected=(),*,ocr=False):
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
                    stages = stage_range(db,run_id,doc_id,book,document,metadata,chosen,layout_key)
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
        write_json(REPORTS/f"phase01c2_run_{run_id}.json",output)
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
    if os.name!="nt":
        raise ValueError("El comparador de revisión utiliza OCR local de Windows")
    started = time.perf_counter()
    with tempfile.TemporaryDirectory() as temporary, pymupdf.open(path) as document:
        page = document[physical-1]
        scale = min(3.0,3000/max(page.rect.width,page.rect.height))
        page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False).save(Path(temporary)/f"{physical}.png")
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
        return {**data,"method":"windows-ocr","language":language,"digest":row["digest"],
                "elapsed_ms":(time.perf_counter()-started)*1000}
