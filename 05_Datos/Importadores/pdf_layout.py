"""Geometría de páginas y orden de lectura, sin reglas de identidad."""
import re
import time
import unicodedata
from dataclasses import dataclass, replace
from statistics import median

import pymupdf

from common import normalized
from documents import PAGE_FLAGS, printed_page

VERSION = "1.1"
BODY_LIGATURES = str.maketrans({"ﬀ":"ff","ﬁ":"fi","ﬂ":"fl","ﬃ":"ffi","ﬄ":"ffl","ﬆ":"st"})


@dataclass(frozen=True, slots=True)
class Block:
    physical: int
    ordinal: int
    native: int
    group: int
    box: tuple
    raw: str
    text: str
    font: str
    size: float
    flags: int
    region: int = 0
    kind: str = "paragraph"
    page_id: int = 0

    @property
    def x(self):
        return self.box[0]

    @property
    def y(self):
        return self.box[1]


def box(values):
    return tuple(round(float(value),3) for value in values)


def surface(page, textpage=None):
    args = {"textpage":textpage} if textpage else {"flags":PAGE_FLAGS}
    for group, block in enumerate(page.get_text("dict", **args)["blocks"]):
        for line in block.get("lines",()):
            spans = line["spans"]
            raw = "".join(span["text"] for span in spans)
            if not raw.strip():
                continue
            first = next(span for span in spans if span["text"].strip())
            text = " ".join(unicodedata.normalize("NFC",raw.translate(BODY_LIGATURES)).split())
            yield Block(page.number+1,0,0,group,box(line["bbox"]),raw,text,
                        first["font"],round(max(span["size"] for span in spans),2),first["flags"])


def gutters(blocks, width):
    """Busca bandas con texto largo a ambos lados y poca ocupación en medio."""
    long = [b for b in blocks if b.box[2]-b.x >= width*.14 and len(b.text)>=19 and b.kind=="paragraph"]
    if len(long)<12:
        return []
    centers = [width*p/100 for p in range(22,79)]
    scored = []
    for x in centers:
        left = [b for b in long if x-width*.12 <= b.box[2] <= x-width*.008]
        right = [b for b in long if x+width*.008 <= b.x <= x+width*.12]
        crossing = sum(b.x+width*.006 < x < b.box[2]-width*.006 for b in long)
        if min(len(left),len(right))<5 or crossing>min(len(left),len(right))*.3:
            continue
        # A gutter between vertically disjoint text would split consecutive sections.
        overlap = min(max(b.y for b in left),max(b.y for b in right))-max(min(b.y for b in left),min(b.y for b in right))
        if overlap < 48:
            continue
        scored.append((min(len(left),len(right))-crossing*2,min(x-max(b.box[2] for b in left),min(b.x for b in right)-x),x))
    cuts = []
    for _,_,x in sorted(scored,reverse=True):
        if all(abs(x-prev)>width*.16 for prev in cuts):
            cuts.append(x)
    if not cuts:
        # A page may have an illustration above a short right column. A shared
        # vertical interval is then weaker evidence than two stable margins.
        for x in sorted(centers,key=lambda point:abs(point-width/2)):
            left = [b for b in long if b.box[2]<x-width*.007]
            right = [b for b in long if b.x>x+width*.007]
            crossing = len(long)-len(left)-len(right)
            if min(len(left),len(right))<6 or crossing>max(3,len(long)//10):
                continue
            left_border = median(b.x for b in left)
            right_border = median(b.x for b in right)
            if (right_border-left_border>width*.28 and
                sum(abs(b.x-left_border)<width*.045 for b in left)>=len(left)*.68 and
                sum(abs(b.x-right_border)<width*.045 for b in right)>=len(right)*.68):
                cuts.append(x)
                break
    return sorted(cuts)


def layout(blocks,width,height):
    median_size = median(b.size for b in blocks) if blocks else 0
    tagged = []
    for native,b in enumerate(blocks,1):
        normalized_text = normalized(b.text)
        edge = b.y>=height*.925 or b.box[3]<=height*.035
        if edge and (len(b.text)<8 or normalized_text.startswith(("capitulo","apendice"))
                     or b.y>=height*.95 and b.size<=median_size*.9):
            kind = "footer" if b.y>=height*.925 else "page_number"
        elif not any(c.isalnum() for c in b.text):
            kind = "decoration"
        elif normalized_text.startswith(("capitulo ","apendice ")) and b.size>median_size*1.25:
            kind = "chapter"
        elif re.match(r"^(?:[•●▪]|[0-9]+[.)])\s",b.text):
            kind = "list"
        elif re.match(r"^(?:nota|ejemplo|consulta|vease)\b",normalized_text):
            kind = normalized_text.split()[0]
        else:
            kind = "paragraph"
        tagged.append(replace(b,native=native,kind=kind))
    cuts = gutters(tagged,width)
    grouped = []
    for b in tagged:
        crosses = any(b.x<cut-width*.025 and b.box[2]>cut+width*.025 for cut in cuts)
        region = -1 if crosses and b.kind not in ("footer","decoration") else sum(b.x>=cut-width*.004 for cut in cuts)
        grouped.append(replace(b,region=region))
    anchors = sorted((b for b in grouped if b.region==-1),key=lambda b:(b.y,b.x))
    remaining = [b for b in grouped if b.region!=-1]
    ordered = []
    for anchor in anchors:
        before = [b for b in remaining if b.y<anchor.y-2]
        remaining = [b for b in remaining if b.y>=anchor.y-2]
        ordered.extend(sorted(before,key=lambda b:(b.region,round(b.y,1),b.x,b.native)))
        ordered.append(anchor)
    ordered.extend(sorted(remaining,key=lambda b:(b.region,round(b.y,1),b.x,b.native)))
    return [replace(b,ordinal=i) for i,b in enumerate(ordered,1)],cuts


def page_data(book,document,page,ocr=False):
    start = time.perf_counter()
    native = list(surface(page))
    blocks = native
    chars = sum(len(b.text) for b in native)
    flags = []
    method = "native"
    ocr_ms = None
    suspicious = sum(b.text.count("\ufffd") for b in native)
    if chars<80:
        flags.append("sparse_text")
    if suspicious:
        flags.append("replacement_glyph")
    if chars<80 or suspicious>=3:
        flags.append("ocr_candidate")
        if ocr:
            begun = time.perf_counter()
            try:
                textpage = page.get_textpage_ocr(language=book.get("ocr_language","spa"),dpi=220,full=True)
                attempt = list(surface(page,textpage))
                if sum(len(b.text) for b in attempt)>chars and not suspicious:
                    blocks,method = attempt,"ocr-tesseract"
                else:
                    flags.append("ocr_requires_comparison")
            except (RuntimeError, ValueError):
                flags.append("ocr_unavailable")
            ocr_ms = (time.perf_counter()-begun)*1000
    # Text coordinates returned by PyMuPDF use the unrotated crop coordinate system.
    width,height = page.cropbox.width,page.cropbox.height
    captured_ms = (time.perf_counter()-start)*1000
    ordered,cuts = layout(blocks,width,height)
    reconstruct_ms = (time.perf_counter()-start)*1000-captured_ms
    printed = printed_page(book,document,page.number+1)
    observed = [b.text for b in native if b.y>=height*.90 and re.fullmatch(r"\d{1,3}", b.text)]
    printed_method = "observed" if printed in observed else "edition_offset" if printed is not None else "unmapped"
    if printed and observed and printed not in observed:
        flags.append("printed_number_conflict")
    if cuts and sum(b.region==-1 and b.kind=="paragraph" for b in ordered)>5:
        flags.append("complex_order")
    if not cuts and any(b.kind=="paragraph" and len(b.text)>40 for b in ordered) and len(ordered)>20:
        # The lack of a reliable gutter is recorded separately from a verified single-column page.
        flags.append("no_reliable_gutter")
    images = [box(i["bbox"]) for i in page.get_image_info()]
    if not ordered:
        # Raster or decorative vector content is not necessarily a failure.
        coverage = max(((x1-x0)*(y1-y0)/(width*height) for x0,y0,x1,y1 in images),default=0)
        if page.number<3 or page.number>=len(document)-2:
            flags.append("front_or_back_matter_review")
        elif coverage>.40:
            flags.append("image_or_scan_review")
        elif not images:
            flags.append("blank_or_vector_review")
    graphic_types = {}
    for kind,_ in page.get_bboxlog():
        if "path" in kind or kind=="fill-shade":
            graphic_types[kind] = graphic_types.get(kind,0)+1
    geometry = {"width":width,"height":height,"rotation":page.rotation,"gutters":cuts,
                "images":images,"graphics":graphic_types,"native_chars":chars,
                "native_fonts":sorted({b.font for b in native}),"observed_printed":observed,
                "measured_ms":{"capture":round(captured_ms,3),"reconstruction":round(reconstruct_ms,3),"ocr":ocr_ms}}
    if method!="native":
        geometry["native_blocks"] = [{"raw":b.raw,"bbox":b.box,"font":b.font} for b in native]
    kind = f"{len(cuts)+1}_regions" if ordered else "no_text"
    if any(b.region<0 for b in ordered):
        kind += "_wide"
    return printed,printed_method,kind,method,flags,geometry,ordered


def body_lines(blocks):
    return [b for b in blocks if b.kind not in ("footer","page_number","decoration") and b.region>=0]


def paragraphs(blocks):
    """Une líneas de un mismo flujo y conserva cortes de párrafo y listas."""
    groups = []
    for b in blocks:
        apart = not groups or b.kind=="list"
        if groups and not apart:
            last = groups[-1][-1]
            gap = b.y-last.box[3]
            apart = (b.physical==last.physical and b.region==last.region and
                     (gap>max(b.size,last.size)*.72 or b.x-last.x>12))
            if b.physical!=last.physical or b.region!=last.region:
                apart = last.text.endswith((".","?","!","»"))
        if apart:
            groups.append([])
        groups[-1].append(b)
    return [" ".join(b.text for b in group) for group in groups]
