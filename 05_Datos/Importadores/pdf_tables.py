"""Celdas geométricas y proyección documental de filas de equipo."""
import re
from dataclasses import dataclass
from fractions import Fraction

from common import normalized
from manual_review import grouped_words
from pdf_extractors import FORMULA, make
from pdf_layout import box

VERSION = "1.2"


@dataclass(frozen=True, slots=True)
class TableSpec:
    category: str
    title: str
    rect: tuple
    edges: tuple
    columns: tuple
    header_included: bool = True
    continuation: bool = False
    heading_ordinal: int | None = None


# Tables with no usable vector lines, pinned to the audited edition elsewhere.
# Column boundaries use the unrotated crop coordinates of that edition.
TABLES = {
    ("phb",49): (
        TableSpec("progression","Progresión de bárbaro",(54,57,285,476),(54,84,127,204,242,285),
                  ("level","proficiency","feature","rages","rage_damage")),
    ),
    ("phb",147): (
        TableSpec("armor","Armaduras",(52,433,529,687),(52,171,215,356,406,473,529),
                  ("name","price","armor_class","strength","stealth","weight")),
    ),
    ("phb",151): (
        TableSpec("weapon","Armas",(50,98,532,710),(50,163,204,276,311,532),
                  ("name","price","damage","weight","properties")),
    ),
    ("phb",152): (
        TableSpec("equipment","Equipo de aventureros · izquierda",(45,68,295,733),(45,187,238,295),
                  ("name","price","weight")),
        TableSpec("equipment","Equipo de aventureros · derecha",(299,68,535,733),(299,426,477,535),
                  ("name","price","weight")),
    ),
    ("phb",156): (
        TableSpec("tool","Herramientas",(48,155,291,718),(48,189,237,291),("name","price","weight")),
    ),
    ("tce",12): (
        TableSpec("progression","Progresión de artífice",(45,65,521,382),(45,78,111,270,314,353,403,429,452,475,498,521),
                  ("level","proficiency","feature","infusions_known","infused_items","cantrips","slot_1","slot_2","slot_3","slot_4","slot_5")),
    ),
    ("xge",17): (
        TableSpec("progression","Colegio de los Susurros · rasgos",(42,290,206,339),(42,71,206),("level","feature")),
    ),
    ("xge",74): (
        TableSpec("feat_index","Índice de dotes raciales",(228,37,425,245),(228,282,425),("ancestry","feat")),
    ),
    ("dmg",144): (
        TableSpec("treasure","Creador o destinatario",(54,49,287,450),(54,84,287),("roll","entry")),
        TableSpec("treasure","Creador o destinatario",(307,50,536,450),(307,334,536),("roll","entry"),continuation=True),
    ),
}

BACKGROUND_TABLE_HEADERS = {
    "rasgo de personalidad":("personality","Personalidad"), "ideal":("ideal","Ideales"),
    "vinculo":("bond","Vínculos"), "defecto":("flaw","Defectos"),
    "oficio del gremio":("specialty","Oficio del gremio"), "especialidad":("specialty","Especialidad"),
    "estafa":("specialty","Estafa"), "tipo de actuacion":("specialty","Tipo de actuación"),
}


def background_tables(blocks, width):
    headers = [b for b in blocks if normalized(b.text) in BACKGROUND_TABLE_HEADERS and b.region>=0]
    for label in headers:
        region = [b for b in blocks if b.region==label.region]
        die = next((b for b in region if 9<label.x-b.x<34 and abs(b.y-label.y)<4 and
                    re.fullmatch(r"d(?:[468]|[1lI][0oO]|20)",b.text.strip(),re.I)),None)
        if die is None:
            left = label.x-22
        else:
            left = die.x-4
        side = [b.x-30 for b in headers if b.region==label.region and b.x-label.x>70 and abs(b.y-label.y)<4]
        right = min(side,default=min(width-24,max(b.box[2] for b in region)+4))
        following = [b.y for b in headers if b.region==label.region and abs(b.x-label.x)<14 and b.y>label.y+9]
        limit = min(following,default=float("inf"))
        start = label.y
        roll_rows = [b for b in region if start+5<b.y<limit and left<=b.x<label.x-3 and
                     re.fullmatch(r"(?:[1-9]|1\d|20)(?:[–-](?:[1-9]|1\d|20))?",b.text.strip())]
        rolls = []
        for value in sorted(roll_rows,key=lambda b:b.y):
            number = int(re.match(r"\d+",value.text.strip())[0])
            if rolls and number<=rolls[-1][0]:
                break
            rolls.append((number,value))
        if len(rolls)<3:
            continue
        tail = rolls[-1][1]
        end = tail.box[3]+3
        for line in sorted(region,key=lambda b:b.y):
            if (left<=line.x<right and tail.y+3<line.y<limit and
                    label.x-4<=line.x and end-4<=line.y<=end+9 and line.size<=label.size+1):
                end = line.box[3]+2
        category, title = BACKGROUND_TABLE_HEADERS[normalized(label.text)]
        split = label.x-3
        yield TableSpec(category,title,(left,start-2,right,end),(left,split,right),("roll","entry"),
                        heading_ordinal=label.ordinal)


def value(raw):
    if not raw:
        return None
    plain = raw.strip().replace("−","-").replace("½","1/2").replace("¼","1/4")
    if normalized(raw) in ("ilimitado","ilimitada","ilimitadas","ilimitados"):
        return {"mode":"unlimited"}
    if plain in ("-","–","—","―"):
        return None
    if re.fullmatch(r"[+-]?\d+",plain):
        return int(plain)
    if re.fullmatch(r"[+-]?\d+/\d+",plain) and int(plain.split("/")[1])!=0:
        frac = Fraction(plain)
        return {"numerator":frac.numerator,"denominator":frac.denominator}
    if m := re.fullmatch(r"(\d+)\s*[-–—]\s*(\d+)",plain):
        return {"minimum":int(m[1]),"maximum":int(m[2])}
    if m := re.fullmatch(r"(\d[\d.]*)\s+(po|pp|pc|pe|ppt)",plain,re.I):
        return {"amount":int(m[1].replace(".","")),"currency":m[2].lower()}
    if m := re.fullmatch(r"(\d+(?:[.,]\d+)?|\d+/\d+)\s*(lb|kg)",plain,re.I):
        return {"quantity":m[1],"unit":m[2].lower()}
    if FORMULA.fullmatch(plain):
        return {"dice":re.sub(r"\s+","",plain)}
    return raw


def bounds(words):
    return box((min(w[0] for w in words),min(w[1] for w in words),max(w[2] for w in words),max(w[3] for w in words)))


def cell_words(page,spec):
    x0,y0,x1,y1 = spec.rect
    for _,band in grouped_words(page,2.8):
        row = [[] for _ in spec.columns]
        for word in band:
            if x0<=word[0]<x1 and y0<=word[1]<y1:
                # The start of a word is more stable than its center for left-aligned prose.
                col = sum(word[0]>=edge for edge in spec.edges[1:-1])
                row[col].append(word)
        if any(row):
            yield row


def row_text(cells):
    results = []
    for words in cells:
        bands = []
        for word in sorted(words,key=lambda w:(w[1],w[0])):
            if not bands or word[1]-bands[-1][0][1]>3:
                bands.append([])
            bands[-1].append(word)
        results.append(" ".join(w[4] for band in bands for w in sorted(band,key=lambda w:w[0])) if words else None)
    return results


def row_groups(rows):
    result = []
    for row in rows:
        if result and not row[0] and any(row[1:]) and result[-1][0]:
            delta = min(w[1] for cell in row for w in cell)-max(w[1] for cell in result[-1] for w in cell)
            if 0<delta<12:
                result[-1] = [left+right for left,right in zip(result[-1],row)]
                continue
        result.append(row)
    return result


def roll_groups(rows, spec, visual):
    """Une las bandas de una entrada entre dos números de tirada leídos."""
    result = []
    in_body = False
    for row in rows:
        words = [word for cell in row for word in cell]
        y0,y1 = min(w[1] for w in words),max(w[3] for w in words)
        observed = row_text(row)[0]
        reconstructed = visual((spec.edges[0],y0,spec.edges[1],y1)) if visual and not observed else None
        start = bool(re.fullmatch(r"\d+(?:\s*[-–—]\s*\d+)?",observed or reconstructed or ""))
        if in_body and not start and not observed:
            result[-1] = [left+right for left,right in zip(result[-1],row)]
        else:
            result.append(row)
        in_body = in_body or start
    return result


def progression_rows(rows,first_reader=None):
    anchors = []
    for pos,row in enumerate(rows):
        labels = row_text(row)
        if labels[0] and re.fullmatch(r"(?:[1-9]|1\d|20)(?:[.º°o]+)?",labels[0]) and re.fullmatch(r"\+[2-6]",labels[1] or ""):
            levels = int(re.match(r"\d+",labels[0])[0])
            y = min(word[1] for word in row[1])
            anchors.append((pos,y,levels))
    if len(anchors)<12:
        return row_groups(rows),[],None
    repair = None
    if first_reader and [level for _,_,level in anchors]==list(range(2,21)):
        for pos,row in enumerate(rows[:anchors[0][0]]):
            labels = row_text(row)
            if labels[0] is None and labels[1]=="+2":
                y = min(word[1] for word in row[1])
                if 7<anchors[0][1]-y<36 and first_reader(y)=="1":
                    anchors.insert(0,(pos,y,1))
                    repair = y
                    break
    first_bound = anchors[0][1]-(anchors[1][1]-anchors[0][1])/2
    headers = [row for row in rows if min(w[1] for c in row for w in c) < first_bound]
    headers_at = len(headers)
    grid = headers + [[[] for _ in row] for _ in anchors]
    for row in rows[headers_at:]:
        y = min(w[1] for c in row for w in c)
        index,_ = min(enumerate(anchors),key=lambda p:abs(p[1][1]-y))
        for left,right in zip(grid[headers_at+index],row):
            left.extend(right)
    return grid,[level for _,_,level in anchors],repair


def nearest(blocks,y,x):
    return min(blocks,key=lambda b:(abs(b.y-y),abs(b.x-x)))


def tables(page,blocks,sid,*,edition_verified,ocr_cell=None,visual_cell=None):
    page_id = blocks[0].page_id if blocks else None
    if page_id is None:
        return
    specs = list(TABLES.get((sid,page.number+1),())) if edition_verified else []
    if edition_verified and sid=="phb" and 128<=page.number+1<=143:
        specs.extend(background_tables(blocks,page.rect.width))
    for spec in specs:
        lines = list(cell_words(page,spec))
        def documented(rect):
            value = visual_cell(page,rect) if visual_cell else None
            return value if isinstance(value,tuple) else (value,"visual_transcription")
        def read(rect):
            visual,method = documented(rect)
            if visual:
                return visual,method
            return (ocr_cell(page,rect),"ocr") if ocr_cell else (None,None)
        first_reader = lambda y: read((spec.edges[0],y-3,spec.edges[1],y+12))[0]
        if spec.category=="progression" and len(spec.columns)>2:
            grid,levels,repaired = progression_rows(lines,first_reader=first_reader)
        elif spec.category=="progression":
            # A feature aligned to a line defines a row, even if its number is missing.
            grid,levels,repaired = lines,[],None
        elif spec.columns[0]=="roll":
            grid,levels,repaired = roll_groups(lines,spec,(lambda rect: documented(rect)[0]) if visual_cell else None),[],None
        else:
            grid,levels,repaired = row_groups(lines),[],None
        if len(grid)<2:
            continue
        anchor = next((b for b in blocks if b.ordinal==spec.heading_ordinal),None) or nearest(blocks,spec.rect[1],spec.rect[0])
        table = make("table",[anchor],"component")
        table.name = spec.title
        table.add("name",spec.title,[anchor],"structured")
        table.add("table_type",spec.category,[anchor],"structured")
        table.add("column_keys",list(spec.columns),[anchor],"structured")
        table.add("column_count",len(spec.columns),[anchor],"structured")
        table.add("table_bounds",spec.rect,[anchor],"structured")
        table.add("column_limits",spec.edges,[anchor],"structured")
        table.add("method","roll_header_geometry" if spec.category in ("personality","ideal","bond","flaw","specialty")
                  else "edition_geometry",[anchor],"structured")
        table.add("row_count",len(grid),[anchor],"structured")
        table.add("first_row_role","header" if spec.header_included else "body",[anchor],"structured")
        header_rows = len(grid)-len(levels) if levels else int(spec.header_included)
        table.add("header_rows",header_rows,[anchor],"structured")
        table.flags.append("table_requires_cell_review")
        table.context["table_key"] = spec.category
        if spec.continuation:
            table.context["continuation"] = True
        anchor_rows = []
        readings = []
        for ordinal,row in enumerate(grid):
            for col,words in enumerate(row):
                raw = row_text([words])[0]
                rect = bounds(words) if words else None
                if rect is None:
                    y0 = min(w[1] for c in row for w in c)
                    y1 = max(w[3] for c in row for w in c)
                    rect = box((spec.edges[col],y0,spec.edges[col+1],y1))
                structured = value(raw)
                if spec.columns[col]=="level" and raw and re.fullmatch(r"\d\s+\d",raw):
                    structured = int(raw.replace(" ",""))
                if repaired is not None and col==0 and ordinal==len(grid)-len(levels):
                    rect = box((spec.edges[0],repaired-3,spec.edges[1],repaired+12))
                    structured = levels[0]
                    readings.append({"row":ordinal,"column":col,"value":structured,"method":read(rect)[1],"bbox":rect})
                elif raw is None and (spec.columns[col]=="roll" and ordinal>=header_rows
                                      or levels and ordinal>=len(grid)-len(levels)
                                      or spec.category=="progression" and spec.columns[col]=="level" and ordinal>=2):
                    recovered,method = read(rect)
                    if recovered:
                        if re.fullmatch(r"[+-]?\d{1,2}",recovered) and spec.columns[col]!="feature":
                            structured = int(recovered)
                        elif recovered in ("-","–","—","―"):
                            structured = {"mode":"not_applicable"}
                        if structured is not None:
                            readings.append({"row":ordinal,"column":col,"value":structured,"method":method,"bbox":rect})
                table.cells.append((ordinal,col,1,1,page_id,rect,raw,structured))
            anchor_rows.append(nearest(blocks,min(w[1] for c in row for w in c),spec.rect[0]))
        if levels:
            table.add("observed_levels",levels,anchor_rows[-len(levels):],"structured")
            missing = sorted(set(range(1,21))-set(levels))
            if missing:
                table.flags.append("progression_level_missing")
                table.add("levels_pending",missing,[anchor],"pending")
        if readings:
            table.add("reconstructed_cells",readings,[anchor_rows[r["row"]] for r in readings],"reconstructed")
        table.add("observed_row_labels",[row_text(row)[0] for row in grid],anchor_rows,"found")
        yield table
        if spec.category not in ("weapon","armor","equipment","tool"):
            continue
        for ordinal,row in enumerate(grid):
            vals = row_text(row)
            has_price = isinstance(value(vals[1]),dict) and "currency" in value(vals[1])
            if not vals[0] or not has_price and (not vals[2] or ordinal==0):
                continue
            row_anchor = anchor_rows[ordinal]
            category = "shield" if spec.category=="armor" and normalized(vals[0]).startswith("escudo") else spec.category
            equipment = make(category,[row_anchor])
            equipment.name = vals[0]
            equipment.add("raw_name",vals[0],[row_anchor],"found")
            equipment.add("name",vals[0],[row_anchor],"structured")
            equipment.add("table_title",spec.title,[anchor],"found")
            equipment.context.update(table_key=spec.category,table_row=ordinal)
            if not has_price:
                equipment.flags.append("price_pending")
            for key,words,raw in zip(spec.columns[1:],row[1:],vals[1:]):
                if words:
                    x,y,*_ = bounds(words)
                    equipment.add(key,value(raw),[nearest(blocks,y,x)],"structured")
            yield equipment


def vector_table(page,blocks):
    """Evalúa cuadros con retícula real y conserva las celdas que abarcan varias."""
    if not blocks:
        return
    for found in page.find_tables(strategy="lines_strict").tables:
        if found.row_count<3 or found.col_count<2:
            continue
        x,y,*_ = found.bbox
        anchor = nearest(blocks,y,x)
        table = make("table",[anchor],"component")
        table.name = found.header.names[0] if found.header.names and found.header.names[0] else "Tabla con retícula"
        table.add("name",table.name,[anchor],"structured")
        table.add("column_count",found.col_count,[anchor],"structured")
        table.add("column_headers",found.header.names,[anchor],"structured")
        table.add("row_count",found.row_count,[anchor],"structured")
        table.add("method","vector_grid",[anchor],"structured")
        table.add("table_bounds",box(found.bbox),[anchor],"structured")
        values = found.extract()
        all_cells = [cell for row in found.rows for cell in row.cells if cell is not None]
        xs = sorted({round(cell[i],2) for cell in all_cells for i in (0,2)})
        ys = sorted({round(cell[i],2) for cell in all_cells for i in (1,3)})
        for row_no,row in enumerate(found.rows):
            for col_no,rect in enumerate(row.cells):
                if rect is None:
                    continue
                raw = values[row_no][col_no]
                row_span = ys.index(round(rect[3],2))-ys.index(round(rect[1],2))
                col_span = xs.index(round(rect[2],2))-xs.index(round(rect[0],2))
                table.cells.append((row_no,col_no,max(1,row_span),max(1,col_span),anchor.page_id,box(rect),raw,value(raw)))
        yield table


def join_table_segments(items):
    """Agrupa segmentos explícitos con la misma denominación y formato."""
    groups = {}
    for item in items:
        if item.category!="table":
            yield item
            continue
        key = (item.name,tuple(item.fields.get("column_keys",[])))
        previous = groups.get(key)
        if (
            previous and item.context.get("continuation") and key[1]
            and item.anchor.physical-previous.anchor.physical in (0,1)
            and item.fields.get("first_row_role")==previous.fields.get("first_row_role")=="header"
        ):
            first = previous.fields["row_count"]
            previous.cells.extend((first+row,col,rs,cs,page_id,rect,raw,val)
                                  for row,col,rs,cs,page_id,rect,raw,val in item.cells)
            blocks = [*previous.evidence["row_count"][0],item.anchor]
            previous.add("row_count",first+item.fields["row_count"],blocks,"structured")
            previous.add("segment_starts",[
                *previous.fields.get("segment_starts",[{"row":0,"page":previous.anchor.physical}]),
                {"row":first,"page":item.anchor.physical,"repeated_header":True},
            ],blocks,"structured")
            previous.flags.append("repeated_header_preserved")
            continue
        if previous:
            yield previous
        groups[key] = item
    yield from groups.values()
