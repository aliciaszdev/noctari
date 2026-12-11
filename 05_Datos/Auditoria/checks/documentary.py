import json
import re
import unicodedata
from collections import Counter, defaultdict
from functools import cached_property
from pathlib import Path

from core.model import ROOT, Check, Outcome, clear_or_review, digest, expect, read_json, records


def loc(candidate):
    return {key: candidate[key] for key in ("id", "source_id", "physical", "category", "name", "status", "bbox")
            if key in candidate}


def parsed(value):
    return json.loads(value)


class DocumentAudit:
    def __init__(self, ctx):
        self.ctx = ctx

    @cached_property
    def candidates(self):
        rows = records(self.ctx.db, "SELECT * FROM pdf_review_candidate_page ORDER BY source_id,physical,ordinal,id")
        for row in rows:
            row["fields"] = parsed(row["fields"])
            row["provenance"] = parsed(row["provenance"])
        return rows

    @cached_property
    def cells(self):
        result = defaultdict(list)
        for row in records(self.ctx.db, """SELECT t.*,p.source_id,p.physical FROM pdf_review_cell t
                          JOIN main.pdf_review_page p USING(revision_id,page_id)
                          ORDER BY t.candidate_id,t.row_no,t.column_no"""):
            row["value"] = parsed(row["value"]) if row["value"] is not None else None
            result[row["candidate_id"]].append(row)
        return result

    def coverage(self):
        pages = defaultdict(list)
        candidate_counts = Counter(c["source_id"] for c in self.candidates)
        for row in records(self.ctx.db, "SELECT * FROM pdf_review_page ORDER BY source_id,physical"):
            pages[row["source_id"]].append(row)
        books = {}
        expected = self.ctx.policy["pages"]
        if self.ctx.args.manual:
            expected = {self.ctx.args.manual: expected[self.ctx.args.manual]}
        for manual in sorted(expected.keys() | pages.keys()):
            seen = {p["physical"] for p in pages[manual]}
            target = set(range(1, expected.get(manual, 0) + 1))
            books[manual] = {"expected_pages": len(target), "read_pages": len(seen),
                             "missing": sorted(target - seen), "unexpected": sorted(seen - target),
                             "classification": dict(Counter(p["classification"] for p in pages[manual])),
                             "candidates": candidate_counts[manual]}
        bad = any(row["missing"] or row["unexpected"] for row in books.values())
        return Outcome("FAIL" if bad else "PASS", books, "La numeración física diverge del inventario." if bad else "")

    def pages_pending(self):
        rows = records(self.ctx.db, """SELECT source_id,physical,printed,classification,flags,digest
            FROM pdf_review_page WHERE classification IN ('illustration_or_scan_pending','vector_or_sparse_pending')
            ORDER BY source_id,physical""")
        if self.ctx.phase not in ("01C2B","01C3A"):
            return clear_or_review(rows,"El contraste visual distingue ilustración, escaneo y texto recuperable.")
        expected = self.ctx.policy["01c2b"]["page_review"]
        private = self.ctx.references/expected["file"]
        if not private.is_file() or digest(private)!=expected["sha256"]:
            return Outcome("MANUAL_REVIEW",rows,"Clasificación visual local ausente o con huella diferente.")
        review = read_json(private)
        annotations = {(page["source_id"],page["physical"],page["digest"]):page for page in review["pages"]}
        original = {}
        if self.ctx.phase=="01C3A" or self.ctx.closure and review["revision"]==self.ctx.config["previous_revision"]:
            original = {(r["source_id"],r["physical"],r["digest"]):(r["classification"],r["flags"]) for r in
                        records(self.ctx.main,"SELECT source_id,physical,digest,classification,flags FROM pdf_review_page "
                                "WHERE revision_id=?",(review["revision"],))}
        for row in rows:
            key = row["source_id"],row["physical"],row["digest"]
            page = annotations.get(key)
            if page and (review["revision"]==self.ctx.revision or original.get(key)==(row["classification"],row["flags"])):
                row.update(visual_status=page["visual_status"],visual_evidence=page["visual_evidence"],
                           visual_review_revision=review["revision"])
        pending = sum(not bool(row.get("visual_status")) for row in rows)
        return Outcome("MANUAL_REVIEW" if pending else "PASS",rows,
                       f"{pending} páginas sin clasificación visual corroborada." if pending else
                       f"{len(rows)} páginas cotejadas por ejemplar y página física. La clasificación visual es una capa adicional.")

    def local_sources(self):
        manual_root = (ROOT / "04_Recursos/01_Manuales").resolve()
        actual = []
        for row in records(self.ctx.db, """SELECT source_id,digest,page_count,json_extract(metadata,'$.file') AS file
                FROM pdf_document ORDER BY source_id"""):
            path = (ROOT / Path(row.pop("file") or "")).resolve()
            permitted = path.is_relative_to(manual_root) and path.suffix.casefold() == ".pdf"
            actual_sha = digest(path) if permitted and path.is_file() else None
            actual.append({**row, "observed_sha": actual_sha, "status": "missing" if actual_sha is None else
                           "verified" if actual_sha == row["digest"] else "different",
                           "uri": path.as_uri() if actual_sha == row["digest"] else None})
        bad = any(row["status"] == "different" for row in actual)
        missing = any(row["status"] == "missing" for row in actual)
        return Outcome("FAIL" if bad else "MANUAL_REVIEW" if missing else "PASS", actual,
                       "Falta el ejemplar local o su huella difiere del registro." if bad or missing else "")

    def published(self):
        if self.ctx.revision != self.ctx.policy["published_revision"] or self.ctx.document_filter:
            return Outcome("SKIPPED", None, "Los recuentos publicados se refieren a una revisión completa concreta.")
        expected = self.ctx.policy["published_01c2a"]
        pages = records(self.ctx.db, "SELECT classification,previous_flags,geometry FROM pdf_review_page")
        tables = [c for c in self.candidates if c["category"] == "table"]
        cells = [cell for table in self.cells.values() for cell in table]
        critical = self.criticals().actual["rows"]
        evidence = self.ctx.db.execute("""SELECT count(*),count(DISTINCT candidate_id||char(0)||path)
                                               FROM pdf_review_field""").fetchone()
        alerted = [p for p in pages if p["previous_flags"] != "[]"]
        no_text = [p for p in alerted if parsed(p["geometry"]).get("native_chars") == 0]
        performance = parsed(self.ctx.main.execute("SELECT metrics FROM pdf_revision WHERE id=?",
                                                   (self.ctx.revision,)).fetchone()[0])["performance"]
        actual = {
            "specialized_pages": sum(d["pilot_pages"] for d in performance["documents"].values()),
            "pages_with_candidate_anchors": len({(c["source_id"], c["physical"]) for c in self.candidates}),
            "legacy_alerted_pages": len(alerted),
            "legacy_probable_front_back": sum(p["classification"] == "front_or_back_matter_probable" for p in no_text),
            "legacy_pending_illustration_scan": sum(p["classification"] == "illustration_or_scan_pending" for p in no_text),
            "blocked_candidates": sum(c["status"] == "blocked" for c in self.candidates),
            "open_critical": len(critical), "evidence_rows": evidence[0], "evidence_fields": evidence[1],
            "tables": len(tables), "cells": dict(Counter(c["status"] for c in cells)),
            "resolutions": dict(Counter(c["resolution"] for c in self.candidates)),
            "candidates_by_book": dict(Counter(c["source_id"] for c in self.candidates)),
        }
        # Una diferencia documental meramente descriptiva exige aclarar el criterio de recuento.
        expected = {**expected, "candidates_by_book": self.ctx.policy["pilot_01c2a"]}
        mismatches = [key for key, value in expected.items() if actual[key] != value]
        return Outcome("WARNING" if mismatches else "PASS", actual,
                       f"Recuentos que requieren reconciliar la definición: {', '.join(mismatches)}." if mismatches else "")

    def inventory(self):
        actual = {
            "categories": dict(Counter(c["category"] for c in self.candidates)),
            "statuses": dict(Counter(c["status"] for c in self.candidates)),
            "resolutions": dict(Counter(c["resolution"] for c in self.candidates)),
            "blocks": records(self.ctx.db, """SELECT p.source_id,b.kind,count(*) AS total
                FROM pdf_review_block b JOIN pdf_review_page p USING(revision_id,page_id)
                GROUP BY p.source_id,b.kind ORDER BY p.source_id,b.kind"""),
            "severity": {r["severity"]: r["total"] for r in records(self.ctx.db, """SELECT severity,count(*) AS total
                FROM pdf_review_issue WHERE status='open' GROUP BY severity ORDER BY severity""")},
            "blocked": [loc(c) for c in self.candidates if c["status"] == "blocked"],
        }
        return Outcome("EXECUTED" if self.candidates else "WARNING", actual,
                       "" if self.candidates else "El alcance seleccionado está vacío.")

    def completeness(self):
        required = {
            "spell": ("level", "school", "casting_time", "range", "duration", "components", "paragraphs"),
            "creature": ("armor_class", "hit_points", "speed_text", "challenge_rating", "actions"),
            "summon": ("armor_class", "hit_points", "speed_text", "actions"),
            "feat": ("paragraphs", "benefits"), "background": ("paragraphs", "skills", "equipment"),
            "magic_item": ("rarity", "attunement", "paragraphs"),
            "lair": ("lair_description.paragraphs", "lair_actions.paragraphs", "regional_effects.paragraphs"),
        }
        problems = []
        explicit_nulls = Counter()
        for candidate in self.candidates:
            fields = candidate["fields"]
            explicit_nulls.update(f"{candidate['category']}:{key}" for key, value in fields.items() if value is None)
            for key in required.get(candidate["category"], ()):
                value = fields.get(key)
                if key not in fields or value is None or value in ("", []):
                    problems.append({**loc(candidate), "path": key, "reason": "missing" if key not in fields else
                                     "null" if value is None else "empty"})
            paragraphs = fields.get("paragraphs")
            if isinstance(paragraphs, list) and paragraphs and isinstance(paragraphs[-1], str):
                tail = paragraphs[-1].strip()
                if tail.endswith((",", ";", "\u00ad", ":", "—", "-")):
                    problems.append({**loc(candidate), "path": "paragraphs", "reason": "possible_truncation",
                                     "last_chars": tail[-34:]})
        actual = {"mandatory_or_truncated": problems, "nulls_by_field": dict(explicit_nulls)}
        return Outcome("MANUAL_REVIEW" if problems or explicit_nulls else "PASS", actual,
                       "Los faltantes, nulos y finales abiertos requieren cotejo contextual." if problems or explicit_nulls else "")

    def evidence(self):
        problems = records(self.ctx.db, """SELECT e.candidate_id,e.path,e.sequence,e.source_id,e.physical,e.bbox
             FROM pdf_review_evidence e JOIN pdf_review_candidate_page c ON (c.revision_id,c.id)=(e.revision_id,e.candidate_id)
             WHERE json_type(c.fields,'$."'||e.path||'"') IS NULL OR e.digest<>c.digest OR e.source_id<>c.source_id
               OR json_array_length(e.bbox)<>4 OR json_extract(e.bbox,'$[0]')>json_extract(e.bbox,'$[2]')
               OR json_extract(e.bbox,'$[1]')>json_extract(e.bbox,'$[3]')
             ORDER BY e.candidate_id,e.path,e.sequence""")
        return expect(problems, [], "Hay localizadores fuera del ejemplar o con campo o coordenadas inválidas.")

    def ownership(self):
        rows = records(self.ctx.db, """SELECT p.source_id,p.physical,o.page_id,o.ordinal,b.bbox,
                group_concat(DISTINCT o.candidate_id) AS candidates,count(DISTINCT o.candidate_id) AS owners
            FROM pdf_review_ownership o JOIN main.pdf_review_page p USING(revision_id,page_id)
            JOIN main.pdf_review_block b USING(revision_id,page_id,ordinal)
            WHERE o.role='body' GROUP BY o.revision_id,o.page_id,o.ordinal HAVING owners>1
            ORDER BY p.source_id,p.physical,o.ordinal""")
        return clear_or_review(rows, "El mismo bloque de prosa tiene varios propietarios. Contrastar solapamientos legítimos.")

    def continuations(self):
        rows = records(self.ctx.db, """SELECT c.id,c.name,c.status,c.source_id,c.category,c.physical,c.bbox,
              e.path,group_concat(DISTINCT e.physical) AS pages
            FROM pdf_review_evidence e JOIN pdf_review_candidate_page c ON (e.revision_id,e.candidate_id)=(c.revision_id,c.id)
            GROUP BY c.id,e.path HAVING count(DISTINCT e.physical)>1 ORDER BY c.source_id,c.physical,c.id,e.path""")
        for row in rows:
            row["pages"] = sorted(map(int, row["pages"].split(",")))
        incomplete = [row for row in rows if any(b - a != 1 for a, b in zip(row["pages"], row["pages"][1:]))]
        return Outcome("MANUAL_REVIEW" if incomplete else "PASS", {"continuations": rows, "non_adjacent": incomplete},
                       "Hay saltos en la secuencia de páginas de una misma ruta." if incomplete else "")

    def corrections(self):
        def display(text):
            return "".join(unicodedata.normalize("NFKC", text).split()).replace("\u00ad", "")

        marked = 0
        anomalies = []
        for row in self.ctx.db.execute("""SELECT p.source_id,p.physical,b.ordinal,b.bbox,b.raw,b.reconstructed
                FROM pdf_review_block b JOIN pdf_review_page p USING(revision_id,page_id)
                WHERE b.raw<>b.reconstructed ORDER BY p.source_id,p.physical,b.ordinal"""):
            marked += 1
            if display(row["raw"]) != display(row["reconstructed"]):
                anomalies.append({key: row[key] for key in ("source_id", "physical", "ordinal", "bbox")})
        reconstructions = records(self.ctx.db, """SELECT source_id,physical,id,name,category,
             json_array_length(fields,'$.operand_reconstructions') AS operands
             FROM pdf_review_candidate_page WHERE json_type(fields,'$.operand_reconstructions')='array'
             ORDER BY source_id,physical,id""")
        actual = {"different_blocks": marked, "beyond_unicode_spacing": anomalies, "operands": reconstructions}
        return Outcome("MANUAL_REVIEW" if anomalies else "PASS", actual,
                       "Estas diferencias exceden NFKC, espacios y guion blando. Cotejar con el PDF." if anomalies else "")

    def correspondence(self):
        invalid = records(self.ctx.db, """SELECT c.id,c.name,c.category,c.source_id,c.physical,c.canonical_id,
                   c.origin_version_id,c.resolution FROM pdf_review_candidate_page c
            LEFT JOIN canonical_entity e ON e.id=c.canonical_id LEFT JOIN canonical_record r ON r.version_id=c.origin_version_id
            WHERE (c.canonical_id IS NOT NULL AND e.id IS NULL)
               OR (c.resolution='proposed' AND c.canonical_id IS NULL)
               OR (r.canonical_id IS NOT NULL AND c.canonical_id IS NOT NULL AND r.canonical_id<>c.canonical_id)
            ORDER BY c.source_id,c.physical,c.id""")
        open_links = [loc(c) | {"resolution": c["resolution"]} for c in self.candidates
                      if c["resolution"] in ("ambiguous", "pending")]
        return Outcome("FAIL" if invalid else "MANUAL_REVIEW" if open_links else "PASS",
                       {"contradictions": invalid, "pending_or_ambiguous": open_links},
                       "Hay enlaces incompatibles." if invalid else
                       "Las propuestas y dudas requieren evidencia documental." if open_links else "")

    def criticals(self):
        findings = records(self.ctx.db, """SELECT i.id AS issue_id,c.id AS candidate_id,c.source_id,p.physical,
              c.category,c.name,c.status,i.code,i.field,i.value,p.printed,b.bbox
            FROM pdf_review_issue i JOIN pdf_review_candidate_page c ON (c.revision_id,c.id)=(i.revision_id,i.candidate_id)
            JOIN main.pdf_review_page p ON (p.revision_id,p.page_id)=(i.revision_id,i.page_id)
            JOIN main.pdf_review_block b ON (b.revision_id,b.page_id,b.ordinal)=(i.revision_id,i.page_id,i.ordinal)
            WHERE i.status='open' AND i.severity='critical' ORDER BY c.source_id,p.physical,c.name,i.code,i.id""")
        for row in findings:
            row["value"] = parsed(row["value"])
        return Outcome("FAIL" if findings else "PASS", {
            "rows": findings, "critical_count": len(findings),
            "candidates_with_critical": len({row["candidate_id"] for row in findings}),
            "critical_candidates_without_block": sorted({row["candidate_id"] for row in findings if row["status"] != "blocked"}),
            "by_code": dict(Counter(row["code"] for row in findings)),
        }, "Las incidencias críticas abiertas impiden avanzar la fase." if findings else "")

    def assess_criticals(self):
        rows = self.criticals().actual["rows"]
        candidates = {c["id"]: c for c in self.candidates}
        results = []
        for row in rows:
            fields = candidates[row["candidate_id"]]["fields"]
            value = fields.get(row["field"])
            state = "cotejo visual"
            proof = None
            if row["code"] == "ability_modifier_inconsistent" and isinstance(value, dict):
                score, modifier = value.get("score"), value.get("modifier")
                if type(score) is int and type(modifier) is int:
                    correct = (score - 10) // 2
                    proof = {"score": score, "stored_modifier": modifier, "computed_modifier": correct}
                    if correct != modifier:
                        state = "contradicción confirmada"
                elif type(score) is int and value.get("modifier_original"):
                    proof = {"score": score, "original_glyph": value["modifier_original"],
                             "computed_modifier": (score - 10) // 2}
                    state = "glifo de modificador sin confirmar"
            elif row["code"] == "prerequisite_absorbs_benefit" and isinstance(value, str):
                normalized = re.sub(r"[\s\u00ad]+", "", value.casefold())
                transition = re.search(r"obtieneslosbeneficios|recibeslossiguientesbeneficios|ganaslossiguientesbeneficios|beneficiossiguientes", normalized)
                if transition:
                    state = "transición a beneficios dentro del prerrequisito"
                    proof = transition[0]
            elif row["code"] == "action_in_passives" and isinstance(value, list):
                for entry in value:
                    if not isinstance(entry, dict) or entry.get("name") != row["value"]:
                        continue
                    text = str(entry.get("text", ""))
                    if re.match(r"ataque (?:de arma|de conjuro)|\+\d+ al ataque", text, re.I):
                        state = "tirada de ataque dentro de rasgos"
                    proof = {"heading": entry.get("name"), "attack_signature": state != "cotejo visual"}
            elif row["code"] == "table_in_background_prose":
                proof = {"same_page_tables": [c["name"] for c in self.candidates
                         if c["category"] == "table" and c["source_id"] == row["source_id"]
                         and c["physical"] == row["physical"]]}
            results.append({**{k: v for k, v in row.items() if k != "value"}, "diagnosis": state, "proof": proof})
        return Outcome("MANUAL_REVIEW" if rows else "PASS",
                       {"diagnoses": results, "by_diagnosis": dict(Counter(r["diagnosis"] for r in results))},
                       "La forma o aritmética permite corroborar parte de las alertas. El significado y la propiedad requieren la página." if rows else "")

    def revision_comparison(self):
        return Outcome("EXECUTED", records(self.ctx.main, """SELECT r.id,r.created,count(c.id) AS candidates,
              sum(c.status='blocked') AS blocked,
              (SELECT count(*) FROM pdf_review_issue i WHERE i.revision_id=r.id AND i.status='open'
                AND i.severity='critical') AS critical
            FROM pdf_revision r LEFT JOIN pdf_review_candidate c ON r.id=c.revision_id
            GROUP BY r.id ORDER BY r.created,r.id"""))


def checks(audit):
    definitions = (
        ("DOC-001", "Cobertura física por manual", "Documentos", "critical", "Inventario congelado por manual", audit.coverage),
        ("DOC-002", "Páginas que requieren cotejo visual", "Documentos", "medium", [], audit.pages_pending),
        ("DOC-003", "Bloques, candidatos y estados por categoría", "Documentos", "informative", "Inventario observado", audit.inventory),
        ("DOC-004", "Campos ausentes, nulos y finales de prosa", "Documentos", "medium", "Campos de perfil completos", audit.completeness),
        ("DOC-005", "Ruta y coordenadas de las evidencias", "Documentos", "critical", [], audit.evidence),
        ("DOC-006", "Solapamiento de propiedad de prosa", "Documentos", "high", [], audit.ownership),
        ("DOC-007", "Continuaciones y saltos de página", "Documentos", "medium", "Páginas consecutivas", audit.continuations),
        ("DOC-008", "Normalización tipográfica y operandos recuperados", "Documentos", "medium", "NFKC, espacios y guion blando", audit.corrections),
        ("DOC-009", "Recuentos declarados en la entrega 01C.2A", "Documentos", "medium",
         {**audit.ctx.policy["published_01c2a"], "candidates_by_book": audit.ctx.policy["pilot_01c2a"]}, audit.published),
        ("DOC-010", "Comparación de las revisiones publicadas", "Documentos", "informative", "Inventario de todas las revisiones", audit.revision_comparison),
        ("DOC-011", "Huella de los ejemplares locales y enlaces a página", "Documentos", "high", "SHA-256 idéntico",
         audit.local_sources),
        ("SEM-001", "Correspondencia canónica y estado de las propuestas", "Semántica", "high", "Vínculos existentes y coherentes", audit.correspondence),
        ("SEM-002", "Incidencias críticas abiertas y bloqueo", "Semántica", "critical", "Cero críticas abiertas y cero críticas sin bloqueo", audit.criticals),
        ("SEM-003", "Contraste independiente de cada incidencia crítica", "Semántica", "high", [], audit.assess_criticals),
    )
    for key, label, category, severity, expected, evaluate in definitions:
        if audit.ctx.phase in ("01C2B","01C3A") and key == "DOC-009":
            continue
        modes = ("full", "quick") if key in ("DOC-001", "DOC-003", "SEM-002") else ("full",)
        yield Check(key, label, category, severity, expected, "Revisión PDF seleccionada, páginas y bloques locales", evaluate, modes)
