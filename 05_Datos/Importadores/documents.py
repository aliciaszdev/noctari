import re
import json
import os
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

import pymupdf

from common import DATA, NORMALIZED, ORIGINALS, ROOT, decode, normalized, sha, write_json

PAGE_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
ISBN = re.compile(r"\bISBN\s*[:\-]?\s*(97[89][0-9 .·\-–]{10,25})", re.I)
SPELL_SCHOOL = r"abjuraci[oó]n|adivinaci[oó]n|conjuraci[oó]n|encantamiento|evocaci[oó]n|ilusi[oó]n|nigromancia|transmutaci[oó]n"
SPELL_LEVEL = re.compile(r"^(?=.*\b(?:" + SPELL_SCHOOL + r")\b).*(?:nivel\s*[1-9]|truco|[1-9](?:\s*\.?[º°o])?\s*nivel)", re.I)
SPELL_HEADER = re.compile(r"^\s*tiempo\s+de\s+lanzamiento\s*:", re.I)
ARMOR = re.compile(r"^clase de armadura\s*:\s*(\d+)", re.I)
HP = re.compile(r"^(?:puntos|puntos?\s*) de golpe\s*:\s*(\d+)(?:\s*\(([^)]+)\))?", re.I)
CR = re.compile(r"^desaf[ií]o\s*:\s*(\d+(?:/\d+)?)", re.I)
SIZE = re.compile(r"\b(diminut[oa]|pequeñ[oa]|median[oa]|grande|enorme|gargantuesc[oa])\b", re.I)
RARITY = re.compile(r"^(?:arma|armadura|poci[oó]n|pergamino|anillo|cetro|bast[oó]n|varita|objeto maravilloso)[^:]{0,80},\s*(?:com[uú]n|poco com[uú]n|rar[oa]|muy rar[oa]|legendari[oa]|artefacto)\b", re.I)
TOC_ENTRY = re.compile(r"^(.{3,110}?)\s*(?:[.·]{2,}|(?:\.\s+){2,})\s*(\d{1,3})\s*$")


def lines(page, textpage=None):
    kwargs = {"textpage": textpage} if textpage else {"flags": PAGE_FLAGS}
    for block in page.get_text("dict", **kwargs)["blocks"]:
        for line in block.get("lines", ()):
            spans = line["spans"]
            value = " ".join("".join(s["text"] for s in spans).split())
            if value:
                yield line["bbox"], value, max(s["size"] for s in spans), spans[0]["font"]


def columns(page, items):
    midpoint = (page.rect.x0 + page.rect.x1) / 2
    for side in (False, True):
        yield sorted((row for row in items if (row[0][0] >= midpoint) == side),
                     key=lambda row: (round(row[0][1], 1), row[0][0]))


def heading(value):
    value = value.strip(" .:·")
    return value if 2 <= len(value) <= 95 and any(c.isalpha() for c in value) else None


def bestiary(rows):
    for i, (_, value, _, _) in enumerate(rows):
        armor = ARMOR.match(value)
        if not armor or i < 2:
            continue
        nearby = [row[1] for row in rows[i + 1:i + 8]]
        hp = next((match for text in nearby if (match := HP.match(text))), None)
        previous = rows[i - 1][1]
        size = SIZE.search(previous)
        name = heading(rows[i - 2][1])
        if not hp or not size or not name or ':' in name or len(name.split()) > 10:
            continue
        end = next((j for j in range(i + 1, len(rows)) if ARMOR.match(rows[j][1])), len(rows))
        challenge = next((match for row in rows[i + 1:end] if (match := CR.match(row[1]))), None)
        cr = None
        if challenge:
            pieces = [int(p) for p in challenge[1].split("/")]
            if len(pieces) == 1 or pieces[1]:
                cr = pieces[0] / (pieces[1] if len(pieces) == 2 else 1)
        type_text, _, alignment = previous.partition(",")
        stat = {"name": name.title(), "category": "creature", "armor_class": int(armor[1]),
                "hit_points": int(hp[1]), "hit_dice": hp[2], "size": size[0].lower(),
                "type": type_text.strip(), "alignment": alignment.strip() or None,
                "challenge_rating": cr, "method": "pdf-stat-header"}
        phases = {"acciones":"actions","acciones adicionales":"bonus_actions","reacciones":"reactions",
                  "acciones legendarias":"legendary_actions","acciones de guarida":"lair_actions",
                  "efectos regionales":"regional_effects"}
        attributes = {"velocidad":"speed_text","idiomas":"languages","sentidos":"senses_text",
                      "habilidades":"skills_text","tiradas de salvacion":"saving_throws_text",
                      "vulnerabilidades al dano":"damage_vulnerabilities_text",
                      "resistencias al dano":"damage_resistances_text",
                      "inmunidades al dano":"damage_immunities_text","inmunidad a estados":"condition_immunities_text"}
        phase = "special_abilities"
        for _, line, _, font in rows[i + 1:end]:
            head = normalized(line)
            if head in phases:
                phase = phases[head]
                continue
            mark, sep, body = line.partition(":")
            field = attributes.get(normalized(mark))
            if sep and field and body.strip():
                stat.setdefault(field,body.strip())
                continue
            if "BoldItalic" not in font and "BoldOblique" not in font:
                continue
            title, dot, body = line.partition(".")
            if not dot or not heading(title) or not 1<=len(title.split())<=8:
                continue
            entry = {"name": title, "dice_in_first_line": re.findall(r"(?<!\w)\d+d\d+(?:\s*[+-]\s*\d+)?",body)}
            stat.setdefault(phase,[]).append(entry)
        yield stat


def spell_headers(rows):
    schools = {"abjuracion":"abjuration", "adivinacion":"divination", "conjuracion":"conjuration",
               "encantamiento":"enchantment", "evocacion":"evocation", "ilusion":"illusion",
               "nigromancia":"necromancy", "transmutacion":"transmutation"}
    for i, (_, value, _, _) in enumerate(rows):
        if i < 2 or not SPELL_HEADER.match(value):
            continue
        tier = rows[i - 1][1]
        name = heading(rows[i - 2][1])
        if not name or not SPELL_LEVEL.match(tier) or len(name.split()) > 12:
            continue
        school = re.search(SPELL_SCHOOL, tier, re.I)[0]
        numeric = re.search(r"[1-9]", tier)
        level = 0 if "truco" in tier.lower() else int(numeric[0]) if numeric else None
        if level is None:
            continue
        fields = {}
        for _, line, _, _ in rows[i:i + 9]:
            key, sep, val = line.partition(":")
            if sep and normalized(key) in {"tiempo de lanzamiento", "alcance", "componentes", "duracion"}:
                fields.setdefault(normalized(key), val.strip())
        if len(fields) != 4:
            continue
        if "concentraci" not in fields["duracion"].lower() and not fields["duracion"]:
            continue
        yield {"name": name.title() if name.isupper() else name, "category": "spell", "level": level,
               "school": {"index": schools[normalized(school)]}, "casting_time": fields["tiempo de lanzamiento"],
               "range": fields["alcance"], "components": fields["componentes"], "duration": fields["duracion"],
               "ritual": "ritual" in normalized(tier), "concentration": "concentracion" in normalized(fields["duracion"]),
               "method": "pdf-spell-header"}


def magic_headers(rows):
    for i, (_, line, _, _) in enumerate(rows):
        item = RARITY.match(line)
        if i and item and (name := heading(rows[i - 1][1])) and len(name.split()) <= 12:
            if rows[i - 1][2] >= rows[i][2] and ":" not in name:
                yield {"name": name.title() if name.isupper() else name, "category": "magic_item",
                       "rarity_and_type": item[0], "attunement_mentioned": "sintonizaci" in line.lower(),
                       "method": "pdf-item-header"}


def printed_page(book, document, page):
    if book.get("page_offset") is None:
        return str(page) if book["id"].startswith("srd-") else None
    if page <= book["page_offset"] or (book["id"] in {"phb","dmg","mpmm","tce"} and page > len(document) - 2):
        return None
    return str(page - book["page_offset"])


def artificer_table(page, number, printed):
    words = page.get_text("words")
    if "infusiones" not in normalized(page.get_text()):
        return []
    levels = sorted((w for w in words if 56<=w[0]<=65 and 90<=w[1]<=374 and w[4].isdigit()),key=lambda w:w[1])
    if [int(w[4]) for w in levels]!=list(range(1,21)):
        return []
    bounds = [(90,105),(298,313),(341,355),(383,396),(416,429),(438,451),(461,474),(484,497),(507,521)]
    result = []
    for level in levels:
        y = level[1]
        grid = []
        for column,(low,high) in enumerate(bounds):
            nearby = [w[4] for w in words if low<=w[0]<=high and abs(y-w[1])<=2.4]
            if not nearby and (column in (1,2) and level[4]=="1" or column>=4):
                # The PDF renders the empty-slot rule as a vector dash instead of a text glyph.
                grid.append(0)
                continue
            if len(nearby)!=1:
                return []
            cell = nearby[0].strip("+")
            if cell in ("—","–","-"):
                grid.append(0)
            elif cell.isdigit():
                grid.append(int(cell))
            else:
                return []
        features = " ".join(w[4] for w in sorted(words,key=lambda w:w[0])
                            if 114<=w[0]<=288 and abs(y-w[1])<=2.4).strip("—–- ")
        n = int(level[4])
        result.append({"name":f"Artífice · nivel {n}","category":"progression","page":number,"printed":printed,
                       "method":"pdf-table-coordinates","class":{"index":"artificer"},"level":n,"prof_bonus":grid[0],
                       "features":[f.strip() for f in features.split(",") if f.strip()],
                       "spellcasting":{"cantrips_known":grid[3],"spell_slots":grid[4:]},
                       "class_specific":{"infusions_known":grid[1],"infused_items":grid[2]}})
    if result[0]["spellcasting"]["spell_slots"]!=[2,0,0,0,0] or result[-1]["spellcasting"]["spell_slots"]!=[4,3,3,3,2]:
        return []
    return result


def recognize_windows(document):
    scratch = ROOT / "tmp/pdfs"
    scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as temporary:
        folder = Path(temporary)
        for number,page in enumerate(document,1):
            page_lines = list(lines(page))
            if sum(len(item[1]) for item in page_lines) < 80 and (page.get_images() or not page_lines):
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2.4,2.4),alpha=False)
                pixmap.save(folder / f"{number:04}.png")
        if not any(folder.iterdir()):
            return {}
        process = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",
                                  str(Path(__file__).with_name("ocr_windows.ps1")),"-ImageFolder",temporary],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                                 timeout=180, check=False)
        if process.returncode:
            return {}
        return {entry["page"]:entry["text"] for line in process.stdout.splitlines()
                if line.strip() and (entry:=json.loads(line))}


def analyze(book, path, *, ocr=False, use_windows_ocr=False, render=False):
    key = book["id"]
    pages, candidates, contents, credits, table_candidates = [], [], [], [], []
    with pymupdf.open(path) as doc:
        outline = doc.get_toc()
        windows_ocr = recognize_windows(doc) if use_windows_ocr and os.name=="nt" and book.get("language","es")=="es" else {}
        for number, page in enumerate(doc, 1):
            items = list(lines(page))
            lengths = sum(len(item[1]) for item in items)
            images = len(page.get_images())
            flags = []
            method = "text-layer"
            if lengths < 80:
                flags.append("sparse_text")
                if images or not items:
                    flags.append("ocr_candidate")
                if ocr and "ocr_candidate" in flags:
                    if number in windows_ocr:
                        flags.append("ocr_reviewed")
                        if len(windows_ocr[number]) > lengths:
                            method = "windows-ocr"
                            if number <= 6:
                                credits.extend(match[0] for match in ISBN.finditer(windows_ocr[number]))
                    else:
                        try:
                            textpage = page.get_textpage_ocr(language="spa" if book.get("language","es") == "es" else "eng",
                                                            dpi=240, full=True)
                            recognized = list(lines(page, textpage))
                            if sum(len(item[1]) for item in recognized) > lengths:
                                items, method = recognized, "ocr"
                            flags.append("ocr_reviewed")
                        except (RuntimeError, ValueError):
                            flags.append("ocr_unavailable")
            hidden = sum(len(text) for _, text, _, font in items if "OCR" in font)
            if hidden:
                flags.append("ocr_layer")
            suspicious = sum(text.count("\ufffd") + sum(ord(c) < 32 for c in text) for _, text, _, _ in items)
            if suspicious:
                flags.append("invalid_glyphs")
            if number <= 6:
                credits.extend(text for _, text, _, _ in items if re.search(r"isbn|primera impresi|edici[oó]n espa|dungeon master|edge entertainment", text, re.I))
                for _, text, _, _ in items:
                    match = TOC_ENTRY.match(text)
                    if match and len(match[1].split()) <= 16:
                        contents.append({"title": match[1].strip(), "printed_page": int(match[2]),
                                         "index_pdf_page": number})
            confidence = "low" if "sparse_text" in flags or suspicious else "medium" if hidden or key in {
                "phb","dmg","mm","xge","tce","mpmm"} else "text-layer"
            printed = printed_page(book, doc, number)
            pages.append((number, printed, method, max(sum(len(item[1]) for item in items),len(windows_ocr.get(number,""))),
                          confidence, images, flags))
            if key=="tce" and printed=="10":
                candidates.extend(artificer_table(page,number,printed))
            if key=="srd-en":
                for _,text,points,font in items:
                    if "GillSans-SemiBold" in font and points >= 11.5:
                        section = "spell" if 118<=number<=190 else "creature" if number>=259 else "other"
                        candidates.append({"name":text,"category":section,"page":number,"printed":printed,
                                           "method":"pdf-heading"})
            if key not in {"phb","dmg","mm","xge","tce","mpmm","srd-es"}:
                continue
            numeric_rows = defaultdict(set)
            for bbox, text, _, _ in items:
                if re.fullmatch(r"[+−-]?\d+(?:[/–-]\d+)?", text):
                    numeric_rows[round(bbox[1] / 3)].add(round(bbox[0] / 15))
            if sum(len(cells) >= 3 for cells in numeric_rows.values()) >= 3:
                table_candidates.append(number)
            for col in columns(page, items):
                for candidate in (*bestiary(col), *spell_headers(col), *magic_headers(col)):
                    candidate.update(page=number, printed=printed)
                    if key=="mm" and number>=344 and number<=351 and candidate["category"]=="creature":
                        candidate["profile_role"]="npc"
                    candidates.append(candidate)
        if render:
            for n in {0, min(4,len(doc) - 1), min(len(doc) - 1,len(doc)//2)}:
                output = ROOT / "tmp/pdfs" / f"{key}-{n+1}.png"
                output.parent.mkdir(parents=True, exist_ok=True)
                doc[n].get_pixmap(matrix=pymupdf.Matrix(.7,.7), alpha=False).save(output)
    isbns = []
    for line in credits:
        if match := ISBN.search(line):
            digits = re.sub(r"\D","",match[1])
            if len(digits) == 13 and sum(int(d)*(1 if i%2==0 else 3) for i,d in enumerate(digits))%10 == 0:
                isbns.append(digits)
    if not contents:
        contents = [{"title": title, "pdf_page": page, "level": level}
                    for level, title, page in outline if page > 0 and not re.fullmatch(r"[\d.]+",title)]
    candidates.extend(index_candidates(key, contents, outline, pages, book.get("page_offset",0)))
    return {"source_id": key, "file": path.relative_to(ROOT).as_posix(), "sha256": sha(path),
            "metadata": {**book, "isbn": sorted(set(isbns)),
                         "credit_notes": [l for l in credits if "primera impresi" in l.lower()],
                         "possible_alteration": key in {"phb", "dmg"},
                         "contents": contents, "table_candidate_pages": table_candidates},
            "outline": outline, "pages": pages, "candidates": candidates}


def index_candidates(key, contents, outline, pages, offset):
    def candidate(category, title, page, method, **extra):
        return {"category":category,"name":title,"page":page,"printed":pages[page-1][1],"method":method,**extra}

    if key=="mpmm":
        for item in contents:
            title = item["title"]
            n = item.get("printed_page",0)
            if 6<=n<=36:
                category = "racial_trait" if title.startswith("Atributos de") else "race"
                yield candidate(category,title,n+offset,"pdf-contents")
        for title in ("Caza salvaje","Dientes largos","Paso rápido","Piel de bestia"):
            yield candidate("racial_trait",title,9,"pdf-verified-pilot",variant_of="race:mpmm-cambiante")
    elif key in ("tce","xge"):
        for item in contents:
            title = re.sub(r"[.·\s]+$","",item["title"])
            n = item.get("printed_page",0)
            if not n:
                continue
            category = None
            if key=="tce" and normalized(title)=="artifices":
                category,title = "class","Artífice"
            elif re.match(r"^(Senda de|Colegio de|Dominio de|Círculo de|Juramento de|Tradición de|Camino de)\b",title,re.I):
                category = "subclass"
            elif re.match(r"^(Rasgo[s]? de clase opcional)",title,re.I):
                category = "class_feature"
                title = f"{title} · sección {n}"
            if category:
                yield candidate(category,title,n+offset,"pdf-contents")
    elif key=="phb":
        phase = None
        for level,title,n in outline:
            if level==2 and re.match(r"Capítulo \d",title):
                phase = "race" if n==19 else "class" if n==47 else None
            elif level==3 and phase and n>0 and not title.startswith("Elegir"):
                yield candidate(phase,title,n,"pdf-bookmark")
    elif key=="dmg":
        typed = {"trampas":"trap","enfermedades":"disease","venenos":"poison"}
        mode = None
        for level,title,n in outline:
            if level<=3:
                mode = typed.get(normalized(title))
            elif mode and level==4 and n>0:
                yield candidate("rule_section",title,n,"pdf-bookmark",subject_category=mode)
    if key=="srd-es":
        section = None
        for level,title,n in outline:
            if level==1:
                section = "spell" if title=="Descripciones de conjuros" else None
            if ((level==2 and section) or (n<=7 and level==1) or (n>=219 and title=="Sintonización")) and n>0:
                category = section if level==2 else "race" if n<=7 else "rule_section"
                yield candidate(category,title,n,"pdf-bookmark")
        for level,title,n in outline:
            if n>0 and any(normalized(title)==v for v in ("concentracion","ataques de oportunidad","descanso corto",
                    "descanso largo","descanso breve","descanso prolongado")):
                yield candidate("rule_section",title,n,"pdf-bookmark")


def extract(*, ocr=False, use_windows_ocr=False, render=False, refresh=False):
    definitions = decode(DATA / "Esquemas/manuals.json")
    manuals = ROOT / "04_Recursos/01_Manuales"
    known = {item["id"]: item for item in definitions}
    errors = []
    for path in sorted(manuals.glob("*.pdf")):
        found = [m for m in definitions if normalized(m["match"]) in normalized(path.stem)]
        if len(found) != 1:
            errors.append(f"{path.name}: identifique la edición y añada una entrada a manuals.json")
            continue
        key = found[0]["id"]
        if key not in known:
            errors.append(f"{path.name}: ya existe otra copia para {key}; identifique sus ediciones")
            continue
        del known[key]
        extract_one(found[0], path, ocr, use_windows_ocr, render, refresh)
    errors.extend(f"Manual ausente: {key}" for key in known)
    references = {"srd-en": "en","srd-es": "es","sage": "en","errata": "en"}
    for prefix, language in references.items():
        for path in sorted((ORIGINALS / prefix).glob("*.pdf")):
            key = prefix if prefix != "errata" else f"errata-{path.stem.lower()}"
            extract_one({"id": key, "source_id": prefix, "language": language}, path, ocr, use_windows_ocr, render, refresh)
    return errors


def extract_one(book, path, ocr, use_windows_ocr, render, refresh):
    output = NORMALIZED / "documents" / (book["id"] + ".json")
    if output.exists() and not (ocr or render or refresh):
        previous = decode(output)
        if previous["sha256"] == sha(path) and previous["metadata"].get("extractor") == sha(Path(__file__)):
            return
    result = analyze(book, path, ocr=ocr, use_windows_ocr=use_windows_ocr, render=render)
    result["metadata"]["extractor"] = sha(Path(__file__))
    write_json(output, result)
