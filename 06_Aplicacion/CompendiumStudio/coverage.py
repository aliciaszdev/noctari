"""Matriz verificable de clases y de acceso documental a conjuros."""
from collections import Counter, defaultdict
from .model import folded


ALIASES = {"class:artificer":{"artifices"},"class:monk":{"monje"}}
WIZARD_SCHOOLS = {"abjuracion","adivinacion","conjuracion","encantamiento","evocacion",
                  "ilusion","nigromancia","transmutacion"}


def key(value):
    return "".join(char for char in folded(value) if char.isalnum())


def class_coverage(catalog, revision):
    with catalog.connection() as db:
        catalog.revision(db,revision)
        classes = [dict(row) for row in db.execute("""SELECT id,name_es,name_en FROM canonical_entity
                    WHERE category='class' AND scope='official' ORDER BY fold(name_es),id""")]
        stage = [dict(row) for row in db.execute("""SELECT id,name,category,source_id,physical,printed,status,kind,
                  json_extract(provenance,'$.owner') AS owner,json_extract(fields,'$.documentary_owner') AS table_owner,
                  json_extract(fields,'$.row_count') AS rows FROM pdf_review_candidate_page WHERE revision_id=?
                  AND (category IN ('class','subclass','class_feature','heading') OR
                       json_extract(fields,'$.table_type')='progression') ORDER BY source_id,physical,ordinal""",
                                                (revision,))]
        discrete = defaultdict(Counter)
        for origin,target,kind in db.execute("""SELECT DISTINCT z.origin_id,z.target_id,z.kind
                    FROM canonical_relation z JOIN canonical_record r ON r.version_id=z.version_id AND r.active
                    WHERE z.target_id LIKE 'class:%' OR z.origin_id LIKE 'class:%'"""):
            if target.startswith("class:"):
                category = origin.partition(":")[0]
                if category in ("spell","class_feature","subclass","resource","progression"):
                    discrete[target][(category,origin)] += 1
            if origin.startswith("class:") and target.startswith("spell:"):
                discrete[origin][("spell",target)] += 1
        levels = dict(db.execute("""SELECT class_id,count(DISTINCT p.level) FROM progression p
                      JOIN canonical_record r USING(version_id) WHERE r.active
                      AND p.subclass_id IS NULL GROUP BY class_id"""))
        index_methods = [dict(row) for row in db.execute("""SELECT source_id,chapter,method,count(*) AS entries
                    FROM manual_inventory WHERE category='spell' AND method LIKE '%list%' GROUP BY 1,2,3
                    ORDER BY source_id,chapter,method""")]
        rows = []
        misclassified = []
        for entry in classes:
            owner=entry["id"].partition(":")[2]
            names={key(entry["name_es"]),key(entry["name_en"])} | ALIASES.get(entry["id"],set())
            expected_book="tce" if owner=="artificer" else "phb"
            candidates=[r for r in stage if r["source_id"]==expected_book and key(r["name"]) in names
                        and r["category"] in ("class","heading")]
            features=[r for r in stage if r["owner"]==owner and r["category"]=="class_feature"]
            subclasses=[r for r in stage if r["owner"]==owner and r["category"]=="subclass"]
            if owner=="wizard":
                misclassified=[r for r in features if any(school in key(r["name"]) for school in WIZARD_SCHOOLS)
                              and key(r["name"]).startswith("escuela")]
            tables=[r for r in stage if r["rows"] and key(r["table_owner"]) in names]
            historical = Counter(category for category,_ in discrete[entry["id"]])
            rows.append({**entry,"anchors":candidates,"subclasses":subclasses,"features":features,"progressions":tables,
                         "historical_links":dict(historical),"historical_levels":levels.get(entry["id"],0),
                         "spell_list_structured_coverage":None,"resource_coverage":None,"options_coverage":None,
                         "prerequisite_coverage":None,"optional_rules_coverage":None,
                         "extraction":"class" if any(r["category"]=="class" for r in candidates)
                         else "heading" if candidates else "missing",
                         "contrast":"pending",
                         "pending":["Cotejar listas y acceso por subclase","Comprobar recursos y prerrequisitos",
                                    "Delimitar opciones y reglas opcionales"]})
    return {"revision":revision,"classes":rows,"wizard_schools":misclassified,"reference_lists":index_methods,
            "notes":"Los vínculos históricos y los índices documentales tienen poblaciones distintas. "
                    "La cobertura total de acceso estructurado por clase y subclase sigue sin verificarse."}
