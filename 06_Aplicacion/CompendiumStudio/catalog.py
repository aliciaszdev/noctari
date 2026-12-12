"""Consultas paginadas y fuentes locales. La conexión nunca escribe."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from functools import lru_cache

from .model import ROOT, Conflict, Invalid, Missing, folded, literal_like, number
from .reconcile_fields import joined_initial, name_key, numeric


def challenge_filter(filters):
    if filters.get("challenge") in ("",None):
        return None
    value = numeric(filters["challenge"])
    if value is None or not 0<=value<=30:
        raise Invalid("Selecciona un valor de desafío válido.")
    return value


def unpack(row, *keys):
    result = dict(row)
    for key in keys:
        if result.get(key) is not None:
            result[key] = json.loads(result[key])
    return result


class Catalog:
    def __init__(self, path):
        self.path = path.resolve()

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True)
        try:
            db.row_factory = sqlite3.Row
            db.create_function("fold",1,folded,deterministic=True)
            db.create_function("name_key",1,name_key,deterministic=True)
            db.create_function("joined_initial",1,joined_initial,deterministic=True)
            db.execute("PRAGMA query_only=ON")
            yield db
        finally:
            db.close()

    def revisions(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("""SELECT id,created,json_extract(versions,'$.phase') AS phase
                 FROM pdf_revision ORDER BY created DESC,id DESC""")]

    def revision(self, db, revision):
        if not db.execute("SELECT 1 FROM pdf_revision WHERE id=?",(revision,)).fetchone():
            raise Missing("No existe la revisión documental seleccionada.")

    def options(self):
        with self.connection() as db:
            categories = dict(db.execute("SELECT id,label_es FROM category ORDER BY label_es"))
        categories.update({"heading":"Encabezados","summon":"Invocaciones","lair":"Guaridas",
                           "table":"Tablas","tool":"Herramientas","subrace":"Subrazas","weapon":"Armas",
                           "action":"Acciones","lineage":"Linajes","resource":"Recursos"})
        return categories

    def dashboard(self, revision):
        with self.connection() as db:
            self.revision(db,revision)
            summary = dict(db.execute("""SELECT count(*) AS candidates,
                sum(status='partial') AS partial,sum(status='blocked') AS blocked,
                sum(status IN ('extracted','review_pending','partial')) AS pending,
                sum(resolution='proposed') AS proposed,sum(resolution='ambiguous') AS ambiguous
                FROM pdf_review_candidate WHERE revision_id=?""",(revision,)).fetchone())
            summary["canonical"] = db.execute("SELECT count(*) FROM canonical_entity").fetchone()[0]
            books = [dict(row) for row in db.execute("""SELECT source_id,count(*) AS pages,total.expected AS expected,
                sum(classification IN ('illustration_or_scan_pending','vector_or_sparse_pending')) AS flagged,
                (SELECT count(*) FROM pdf_review_candidate_page c WHERE c.revision_id=p.revision_id
                 AND c.source_id=p.source_id) AS candidates
                FROM pdf_review_page p JOIN (SELECT source_id,digest,max(page_count) AS expected FROM pdf_document
                      GROUP BY source_id,digest) total USING(source_id,digest)
                WHERE revision_id=? GROUP BY source_id ORDER BY source_id""",(revision,))]
            summary["books"] = books
            summary["severity"] = dict(db.execute("""SELECT severity,count(*) FROM pdf_review_issue
                WHERE revision_id=? AND status='open' GROUP BY severity""",(revision,)))
            summary["categories"] = dict(db.execute("""SELECT category,count(*) FROM pdf_review_candidate
                WHERE revision_id=? GROUP BY category ORDER BY count(*) DESC,category""",(revision,)))
            return summary

    def list(self, revision, filters, area="documentary", alternative_ids=()):
        page = number(filters.get("page",1),1,10000,"La página")
        limit = number(filters.get("limit",25),1,100,"El tamaño de página")
        with self.connection() as db:
            self.revision(db,revision)
            if area=="canonical":
                sources,columns,criteria,params,ordering = self.canonical_query(filters,alternative_ids)
            else:
                sources,columns,criteria,params,ordering = self.documentary_query(revision,filters,area)
            where = " WHERE " + " AND ".join(criteria) if criteria else ""
            total = db.execute("SELECT count(*) FROM "+sources+where,params).fetchone()[0]
            rows = db.execute(f"SELECT {columns} FROM {sources}{where} ORDER BY {ordering} LIMIT ? OFFSET ?",
                              [*params,limit,(page-1)*limit])
            return {"total":total,"page":page,"limit":limit,"rows":[dict(row) for row in rows]}

    @staticmethod
    def canonical_query(filters, alternative_ids=()):
        sources = "canonical_entity c"
        criteria,params = [],[]
        language = filters.get("lang")
        if language in ("es","en"):
            criteria.append(f"c.name_{language} IS NOT NULL")
        if query := filters.get("q","").strip():
            names = (f"c.name_{language}",) if language in ("es","en") else ("c.name_es","c.name_en","c.id")
            if filters.get("studio")=="yes" and (normalized := name_key(query)):
                alias_language = " AND l.lang=?" if language in ("es","en") else ""
                conditions = [f"name_key({name}) LIKE ? ESCAPE '\\'" for name in names]
                conditions.append("""c.id IN (SELECT l.canonical_id FROM canonical_label l
                    WHERE name_key(l.name) LIKE ? ESCAPE '\\' """+alias_language+")")
                params.extend([literal_like(normalized)]*(len(names)+1))
                if alias_language:
                    params.append(language)
                if filters.get("category")=="creature" and language!="en":
                    conditions.append("name_key(joined_initial(c.name_es)) LIKE ? ESCAPE '\\'")
                    params.append(literal_like(normalized))
                if alternative_ids:
                    conditions.append("c.id IN (SELECT value FROM json_each(?))")
                    params.append(json.dumps(alternative_ids))
                criteria.append("("+" OR ".join(conditions)+")")
            else:
                criteria.append("("+" OR ".join(f"fold({name}) LIKE ? ESCAPE '\\'" for name in names)+")")
                params.extend([literal_like(query)]*len(names))
        for key in ("category","scope"):
            if filters.get(key):
                criteria.append(f"c.{key}=?")
                params.append(filters[key])
        studio = filters.get("studio")=="yes"
        if studio:
            criteria.append("""NOT (c.category='class_feature' AND c.id LIKE '%-slots-%'
                                   AND fold(coalesce(c.name_es,c.name_en)) IN
                                   ('1st','2nd','3rd','4th','5th','6th','7th','8th','9th'))""")
        record_conditions = []
        if filters.get("manual"):
            record_conditions.append("r.source_id=?")
            params.append(filters["manual"])
        if filters.get("level"):
            record_conditions.append("s.level=?")
            params.append(number(filters["level"],0,20,"El nivel"))
        if filters.get("version"):
            record_conditions.append("r.version_id=?")
            params.append(number(filters["version"],1,2**53-1,"La versión"))
        if record_conditions:
            criteria.append("""EXISTS(SELECT 1 FROM canonical_record r LEFT JOIN spell s ON s.version_id=r.version_id
                WHERE r.canonical_id=c.id AND r.active AND """ + " AND ".join(record_conditions) + ")")
        if (challenge := challenge_filter(filters)) is not None:
            criteria.append("""c.id IN (SELECT r.canonical_id FROM creature m
                JOIN canonical_record r ON r.version_id=m.version_id WHERE r.active AND m.cr=?)""")
            params.append(challenge)
        columns = "c.*,coalesce(c.name_es,c.name_en,c.id) AS name"
        if studio:
            columns += """,(SELECT r.source_id FROM canonical_record r WHERE r.canonical_id=c.id AND r.active
                              ORDER BY r.version_id DESC LIMIT 1) AS source_id"""
        ordering = "fold(name) DESC,c.id" if filters.get("sort")=="name_desc" else "fold(name),c.id"
        return sources,columns,criteria,params,ordering

    @staticmethod
    def documentary_query(revision, filters, area):
        issues = area=="issues"
        if area not in ("documentary","issues"):
            raise Invalid("Área de catálogo desconocida.")
        sources = ("pdf_review_candidate c JOIN pdf_review_page p USING(revision_id,page_id)"
                   " LEFT JOIN source s ON s.id=p.source_id")
        criteria,params = ["c.revision_id=?"],[revision]
        if issues:
            sources += " JOIN pdf_review_issue i ON (i.revision_id,i.candidate_id)=(c.revision_id,c.id)"
            criteria.append("i.status='open'")
        if q := filters.get("q","").strip():
            queries = ["fold(c.name) LIKE ? ESCAPE '\\'"]
            if filters.get("lang")=="en":
                queries = []
            else:
                params.append(literal_like(q))
            if filters.get("lang")!="es":
                queries.append("""c.canonical_id IN (SELECT l.canonical_id FROM canonical_label l
                                WHERE l.lang='en' AND fold(l.name) LIKE ? ESCAPE '\\')""")
                params.append(literal_like(q))
            if issues:
                queries.append("fold(i.field||' '||i.code) LIKE ? ESCAPE '\\'")
                params.append(literal_like(q))
            criteria.append("("+" OR ".join(queries)+")")
        elif filters.get("lang")=="en":
            criteria.append("c.canonical_id IN (SELECT l.canonical_id FROM canonical_label l WHERE l.lang='en')")
        for key,column in (("manual","p.source_id"),("status","c.status"),("identity","c.resolution")):
            if filters.get(key):
                value = filters[key]
                if key=="status" and value=="pending":
                    criteria.append("c.status IN ('extracted','review_pending','partial')")
                else:
                    criteria.append(column+"=?")
                    params.append(value)
        if category := filters.get("category"):
            if category=="progression":
                criteria.append("(c.category='progression' OR json_extract(c.fields,'$.table_type')='progression')")
            else:
                criteria.append("c.category=?")
                params.append(category)
        if filters.get("level"):
            criteria.append("json_extract(c.fields,'$.level')=?")
            params.append(number(filters["level"],0,20,"El nivel"))
        if filters.get("kind"):
            criteria.append("c.kind=?")
            params.append(filters["kind"])
        if filters.get("studio")=="yes":
            criteria.append("""(c.kind IN ('entity','partial') OR
                               (c.kind='component' AND c.category IN ('class_feature','racial_trait','table','progression')))""")
        if filters.get("availability") in ("located","unlocated"):
            exists = "EXISTS" if filters["availability"]=="located" else "NOT EXISTS"
            criteria.append(exists+"(SELECT 1 FROM pdf_review_field f WHERE (f.revision_id,f.candidate_id)=(c.revision_id,c.id))")
        if filters.get("severity"):
            if issues:
                criteria.append("i.severity=?")
            else:
                criteria.append("""EXISTS(SELECT 1 FROM pdf_review_issue si
                    WHERE (si.revision_id,si.candidate_id)=(c.revision_id,c.id)
                    AND si.status='open' AND si.severity=?)""")
            params.append(filters["severity"])
        columns = """c.id,c.name,c.status,c.category,c.kind,c.resolution,p.source_id,p.physical,p.printed,
                     c.canonical_id,json_extract(c.fields,'$.level') AS level,s.title AS manual"""
        ordering = "fold(c.name),p.source_id,p.physical,c.id"
        if filters.get("studio")=="yes":
            columns += ",c.fields AS editor_fields"
            if filters.get("sort")=="name_desc":
                ordering = "fold(c.name) DESC,p.source_id,p.physical,c.id"
        if issues:
            columns += ",i.id AS issue_id,i.code,i.field,i.severity,i.explanation"
            ordering = ("CASE i.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 "
                        "WHEN 'low' THEN 3 ELSE 4 END,"+ordering+",i.id")
        return sources,columns,criteria,params,ordering

    def candidate(self, db, revision, identifier):
        row = db.execute("SELECT * FROM pdf_review_candidate_page WHERE revision_id=? AND id=?",
                         (revision,identifier)).fetchone()
        if not row:
            raise Missing("No existe ese candidato en la revisión.")
        return unpack(row,"fields","provenance","flags","bbox")

    def candidate_details(self, revision, identifier):
        with self.connection() as db:
            result = self.candidate(db,revision,identifier)
            result["paths"] = [dict(row) for row in db.execute("""SELECT path,count(*) AS locators,
                      group_concat(DISTINCT state) AS states,group_concat(DISTINCT confidence) AS confidence
                      FROM pdf_review_field WHERE revision_id=? AND candidate_id=? GROUP BY path ORDER BY path""",
                                                                (revision,identifier))]
            result["issues"] = [unpack(row,"observed","bbox") for row in db.execute("""
                SELECT i.id,i.code,i.field,i.severity,i.explanation,i.value AS observed,i.status,
                       b.raw AS original,b.bbox,p.physical,p.printed,p.source_id
                FROM pdf_review_issue i LEFT JOIN pdf_review_field f
                ON (f.revision_id,f.candidate_id,f.path,f.sequence)=(i.revision_id,i.candidate_id,
                    CASE WHEN i.code='ability_modifier_inconsistent' THEN i.field
                         WHEN i.code='prose_geometry_conflict' THEN i.code END,0)
                JOIN pdf_review_block b
                ON (b.revision_id,b.page_id,b.ordinal)=(i.revision_id,coalesce(f.page_id,i.page_id),
                                                           coalesce(f.ordinal,i.ordinal))
                JOIN pdf_review_page p ON (p.revision_id,p.page_id)=(b.revision_id,b.page_id)
                WHERE i.revision_id=? AND i.candidate_id=? ORDER BY
                CASE i.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 ELSE 2 END,i.id""",(revision,identifier))]
            result["cells"] = [unpack(row,"bbox","value") for row in db.execute("""SELECT t.row_no,t.column_no,t.raw,
                 t.value,t.status,t.row_span,t.column_span,t.bbox,p.physical
                 FROM pdf_review_cell t JOIN pdf_review_page p USING(revision_id,page_id)
                 WHERE t.revision_id=? AND t.candidate_id=? ORDER BY t.row_no,t.column_no""",(revision,identifier))]
            result["history"] = [dict(row) for row in db.execute("""SELECT r.id,r.created,c.status,c.resolution
                 FROM pdf_review_candidate c JOIN pdf_revision r ON r.id=c.revision_id
                 WHERE c.id=? ORDER BY r.created DESC""",(identifier,))]
            return result

    def evidence(self, revision, identifier, field):
        with self.connection() as db:
            record = self.candidate(db,revision,identifier)
            return [dict(unpack(row,"bbox","value"),field_value=record["fields"].get(field)) for row in db.execute("""
                SELECT path,sequence,source_id,physical,printed,digest,bbox,value,raw,reconstructed,state,
                       method,confidence FROM pdf_review_evidence WHERE revision_id=? AND candidate_id=? AND path=?
                ORDER BY sequence""",(revision,identifier,field))]

    def canonical(self, identifier, version=None):
        with self.connection() as db:
            row = db.execute("SELECT * FROM canonical_entity WHERE id=?",(identifier,)).fetchone()
            if not row:
                raise Missing("No existe la identidad canónica solicitada.")
            result = dict(row)
            result["versions"] = [dict(r) for r in db.execute("""SELECT r.*,s.title FROM canonical_record r
              JOIN source s ON s.id=r.source_id WHERE r.canonical_id=? ORDER BY r.active DESC,r.version_id DESC""",
                                                               (identifier,))]
            version = number(version,1,2**53-1,"La versión") if version else next(
                (r["version_id"] for r in result["versions"] if r["active"]),None)
            selected = db.execute("""SELECT n.payload,n.review,n.automation,n.file FROM entity_version n
              JOIN canonical_record r ON r.version_id=n.id WHERE r.canonical_id=? AND n.id=?""",
                                  (identifier,version)).fetchone()
            if selected:
                result["record"] = unpack(selected,"payload")
                result["version"] = version
            return result

    def relationships(self, canonical_id, page=1, access=False):
        size = 25
        page = number(page,1,10000,"La página de relaciones")
        query = """SELECT DISTINCT z.origin_id AS source,z.target_id AS target,
              z.kind,z.field_path,r.source_id AS manual,r.version_id
              FROM canonical_relation z JOIN canonical_record r ON r.version_id=z.version_id AND r.active
              WHERE (z.origin_id=? OR z.target_id=?)"""
        if access:
            query += " AND (z.origin_id LIKE 'spell:%' OR z.target_id LIKE 'spell:%')"
        with self.connection() as db:
            params = (canonical_id,canonical_id)
            total = db.execute("SELECT count(*) FROM ("+query+")",params).fetchone()[0]
            rows = [dict(row) for row in db.execute(query+" ORDER BY z.kind,z.origin_id,z.target_id,r.version_id LIMIT ? OFFSET ?",
                                                   (*params,size,(page-1)*size))]
            ids = {row["target"] if row["source"]==canonical_id else row["source"] for row in rows}
            names = dict(db.execute("""SELECT id,coalesce(name_es,name_en,id) FROM canonical_entity WHERE id IN ("""
                                    +",".join("?" for _ in ids)+")",tuple(ids))) if ids else {}
            for row in rows:
                other = row["target"] if row["source"]==canonical_id else row["source"]
                row["other"] = names.get(other,other)
            return {"rows":rows,"page":page,"limit":size,"total":total}

    def render(self, revision, source, physical, quality):
        with self.connection() as db:
            row = db.execute("""SELECT p.digest,p.printed,json_extract(d.metadata,'$.file')
                 FROM pdf_review_page p JOIN pdf_document d USING(source_id,digest)
                 WHERE p.revision_id=? AND p.source_id=? AND p.physical=?""",(revision,source,physical)).fetchone()
        if not row:
            raise Missing("Esa página no consta en la revisión.")
        checksum,_,file = tuple(row)
        path = (ROOT/(file or "")).resolve()
        if not path.is_relative_to((ROOT/"04_Recursos/01_Manuales").resolve()) or path.suffix.casefold()!=".pdf":
            raise Missing("No hay un ejemplar PDF autorizado en la carpeta de manuales.")
        if not path.is_file():
            raise Missing("Coloca el PDF de este ejemplar en la carpeta local de manuales.")
        info = path.stat()
        if hash_file(path,info.st_size,info.st_mtime_ns)!=checksum:
            raise Conflict("El ejemplar local tiene una huella distinta de la revisión.")
        return page_png(path,checksum,physical,quality)


@lru_cache(maxsize=12)
def hash_file(path, size, modified):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


@lru_cache(maxsize=8)
def page_png(path, checksum, physical, quality):
    import pymupdf
    with pymupdf.open(path) as document:
        page = document[physical-1]
        scale = (1.45 if quality=="high" else .95)
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
        return pixmap.tobytes("png"),page.rect.width,page.rect.height
