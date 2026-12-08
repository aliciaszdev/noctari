import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

DATA = Path(__file__).resolve().parents[1]
ROOT = DATA.parent
ORIGINALS = DATA / "Fuentes_Externas/Originales"
NORMALIZED = DATA / "Fuentes_Externas/Normalizadas"
REPORTS = DATA / "Informes"
DATABASE = DATA / "Compendio/noctari_compendium.sqlite"
RELEASE = "0.3.0"


def decode(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(value):
    return hashlib.sha256(compact(value).encode("utf-8")).hexdigest()


def normalized(value):
    text = unicodedata.normalize("NFKD", value.casefold())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).strip()


def slug(value):
    return normalized(value).replace(" ", "-")


def connect(path, *, readonly=False):
    if readonly:
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path.resolve().as_uri(), uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def migrate(db):
    db.execute("CREATE TABLE IF NOT EXISTS migration(version INTEGER PRIMARY KEY, sha256 TEXT NOT NULL) STRICT")
    for path in sorted((DATA / "Migraciones").glob("[0-9]*.sql")):
        version = int(path.name.split("_", 1)[0])
        sql = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        previous = db.execute("SELECT sha256 FROM migration WHERE version=?", (version,)).fetchone()
        if previous:
            if previous[0] != checksum:
                raise ValueError(f"Migración aplicada modificada: {path.name}")
            continue
        try:
            db.executescript("BEGIN IMMEDIATE;\n" + sql)
            db.execute("INSERT INTO migration VALUES(?,?)", (version, checksum))
            db.commit()
        except BaseException:
            db.rollback()
            raise


def register(db):
    sources = decode(DATA / "Esquemas/sources.json")
    for source in sources:
        db.execute("""INSERT INTO source(id,title,url,publisher,kind,language,version,content_license,
                      code_license,access,authority,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                      ON CONFLICT(id) DO UPDATE SET title=excluded.title,url=excluded.url,
                      publisher=excluded.publisher,version=excluded.version,content_license=excluded.content_license,
                      code_license=excluded.code_license,access=excluded.access,authority=excluded.authority,notes=excluded.notes""",
                   tuple(source.get(k) for k in ("id","title","url","publisher","kind","language","version",
                                                 "content_license","code_license","access","authority","notes")))
    db.executemany("INSERT INTO category VALUES(?,?) ON CONFLICT(id) DO UPDATE SET label_es=excluded.label_es",
                   decode(DATA / "Esquemas/categories.json").items())
