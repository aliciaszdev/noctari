"""Index navigable official corrigenda without applying them to local printings."""
import re

import pymupdf

from common import ORIGINALS, slug
from external_review import Batch

ERRATUM = re.compile(r"^(?:\[NEW\]\s*)?([^()]{2,90}?)\s*\(\s*p(?:p|g)?\.\s*(\d{1,3})(?:\s*[-–—]\s*(\d{1,3}))?\s*\)",re.I)
BOOK_NAMES = {"PH":"phb","DMG":"dmg","MM":"mm","TCE":"tce","XGtE":"xge","CoS":"cos","ERftLW":"erlw",
              "GoS":"gos","HotDQ":"hotdq","MTF":"mtof","OotA":"oota","PotA":"pota","SCAG":"scag",
              "SKT":"skt","TftYP":"tald","ToA":"toa","VGtM":"vgm"}


def errata_index(index):
    batch = Batch("errata")
    cats = ("spell","class_feature","magic_item","creature","class","race","subclass","rule_section","rule")
    for path in sorted((ORIGINALS/"errata").glob("*.pdf")):
        book = BOOK_NAMES.get(path.stem.split("-")[0])
        if not book:
            continue
        with pymupdf.open(path) as pdf:
            for page in pdf:
                for n,line in enumerate(page.get_text().splitlines(),1):
                    match = ERRATUM.match(line.strip())
                    if not match:
                        continue
                    title = match[1].strip()
                    candidate = {eid for cat in cats if (eid:=index.lookup("en",cat,title))}
                    eid = next(iter(candidate)) if len(candidate)==1 else None
                    key = f"{book}:p{page.number+1}:{n}:{slug(title)}"
                    payload = {"title":title,"book":book,"edition_page":int(match[2]),
                               "edition_end_page":int(match[3]) if match[3] else None,
                               "corrigendum_pdf_page":page.number+1,"printing_match":"pending"}
                    batch.note(path.name,key,"erratum",match.group(0),"reference" if eid else "unresolved",
                               "Localizador oficial; la impresión del ejemplar local requiere cotejo",
                               entity=eid,detail=payload)
    return batch
