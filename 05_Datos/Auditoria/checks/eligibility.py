"""Puerta de calidad de solo lectura para perfiles y campos de staging."""
import json
from collections import Counter, defaultdict

from checks import adjudications
from checks.regression import title
from core.model import Outcome, records


ABILITIES = tuple("abilities."+key for key in ("strength","dexterity","constitution","intelligence","wisdom","charisma"))
REQUIRED = {
    "creature": ("armor_class","hit_points","speed_text","challenge_rating","actions",*ABILITIES),
    "summon": ("armor_class","hit_points","speed_text","actions"),
    "spell": ("level","school","casting_time","range","components","duration","paragraphs"),
    "background": ("skills","equipment","paragraphs"),
    "feat": ("benefits","paragraphs"),
    "magic_item": ("rarity","attunement","paragraphs"),
    "table": ("row_count","column_count","column_keys","documentary_owner"),
    "lair": ("documentary_owner","lair_actions.paragraphs","regional_effects.paragraphs"),
    "equipment": ("name","price"),
    "weapon": ("price","damage"),
    "tool": ("price",),
    "armor": ("price","armor_class"),
    "shield": ("armor_class",),
}
OWNER_CATEGORY = {"table":("background","class","subclass"),"lair":("creature",),
                  "summon":("spell",),"class_feature":("class","subclass"),
                  "subclass":("class",),"subrace":("race",)}
SEVERE = ("critical","high")
UNCERTAIN = {"pending","ambiguous","inferred","unreadable","partial"}
REVIEWABLE = {"extracted", "review_pending", "contrasted"}
CLOSURE_REVISION = "c0eca2f149e5ea31f1b68af701b987a4fa894dd2dd7c4f52545b235a3d4fd6ca"
VERIFIED_EXTRACTION_DEFECTS = {
    ("mm", 102, "dragonrojojoven", "missing_ability"),
    ("mm", 190, "ghast", "missing_ability"),
    ("mm", 14, "aboleth", "truncated_action"),
    ("phb", 132, "charlatan", "missing_field"),
}
EDITORIAL_CONFLICT = ("mpmm", 104, "inquisidordrow", "ability_modifier_inconsistent")


def assess(candidate, evidence, issues, dependencies=(), *, identity_confirmed=False,
           contrasted_paths=(), preparation_confirmed=False, automation="not_assessed"):
    """Evalúa un perfil. La confirmación de identidad se suministra desde una adjudicación independiente."""
    data = candidate["fields"]
    required = REQUIRED.get(candidate["category"],())
    if candidate["category"]=="equipment" and "object_stat_block" in candidate["flags"]:
        required = ("armor_class","hit_points","size_and_type","actions")
    missing = [key for key in required if data.get(key) in (None,"",[])]
    severe = [row for row in issues if row["severity"] in SEVERE]
    fields = {}
    for path in sorted(set(data)|set(required)|{row["field"] for row in severe}):
        readings = evidence.get(path,())
        related = [row["code"] for row in severe if row["field"]==path]
        if data.get(path) in (None,"",[]):
            state = "missing"
        elif related or any(row["state"] in UNCERTAIN or row["confidence"]=="ambiguous" for row in readings):
            state = "excluded"
        elif not readings:
            state = "unlocated"
        elif path in contrasted_paths or any(row["state"]=="contrasted" and row["confidence"]=="documented"
                                            for row in readings):
            state = "contrasted"
        else:
            state = "observed"
        fields[path] = {"state":state,"eligible":state=="contrasted","issues":related,"locators":len(readings)}
    reasons = []
    ready = candidate["status"] == "eligible" or (
        preparation_confirmed and candidate["status"] in REVIEWABLE)
    if not ready:
        reasons.append("preparation_status")
    if not required or missing:
        reasons.append("incomplete_or_unmodelled")
    if any(not fields[path]["eligible"] for path in required):
        reasons.append("required_fields_unverified")
    if severe:
        reasons.append("open_critical_or_high")
    if not identity_confirmed:
        reasons.append("identity_unconfirmed")
    if any(row["state"]!="confirmed" for row in dependencies):
        reasons.append("dependencies_unconfirmed")
    return {"documentary_extraction":candidate["status"],"preparation_confirmed":ready,
            "completeness":"partial" if missing or candidate["status"]=="partial" else "requirements_present"
                           if required else "not_assessed",
            "contrast":"fields_contrasted" if required and all(fields[path]["eligible"] for path in required)
                       else "pending",
            "identity":"confirmed" if identity_confirmed else candidate["resolution"],
            "incorporation":"excluded" if reasons else "eligible",
            "automation":automation,"reasons":reasons,"critical_fields_missing":missing,
            "severe_issues":severe,"field_quality":fields,"dependencies":list(dependencies)}


def diagnosis(profile, revision):
    if profile["incorporation"] == "eligible":
        return "eligible"
    if revision == CLOSURE_REVISION:
        prefix = (profile["source_id"], profile["physical"], title(profile["name"]))
        findings = {(*prefix, issue["code"]) for issue in profile["severe_issues"]}
        if EDITORIAL_CONFLICT in findings:
            return "confirmed_editorial_conflict"
        if findings & VERIFIED_EXTRACTION_DEFECTS:
            return "confirmed_extraction_defect"
    if profile["severe_issues"]:
        return "severe_finding_to_resolve"
    if profile["completeness"] != "requirements_present":
        return "incomplete_or_unmodelled"
    if any(field["state"] == "excluded" for field in profile["field_quality"].values()):
        return "field_uncertainty_to_resolve"
    return "pending_documentary_review"


def distribution(profiles):
    def counts(rows):
        return {"candidates":len(rows),
                "diagnoses":dict(Counter(row["diagnosis"] for row in rows)),
                "exclusion_reasons":dict(Counter(reason for row in rows for reason in row["reasons"]))}

    groups = {}
    for label, keys in (("by_manual", ("source_id",)), ("by_category", ("category",)),
                        ("by_manual_and_category", ("source_id", "category"))):
        buckets = defaultdict(list)
        for profile in profiles:
            buckets[tuple(profile[key] for key in keys)].append(profile)
        groups[label] = [{**dict(zip(keys, group)), **counts(rows)} for group, rows in sorted(buckets.items())]
    return {"total":counts(profiles), **groups}


def audit_profiles(ctx):
    pool = records(ctx.main, """SELECT * FROM pdf_review_candidate_page WHERE revision_id=?
                                ORDER BY source_id,physical,ordinal,id""",(ctx.revision,))
    by_name = defaultdict(list)
    for row in pool:
        for field in ("fields","flags","provenance"):
            row[field] = json.loads(row[field])
        by_name[(row["source_id"],title(row["name"]),row["category"])].append(row)
    locators = defaultdict(lambda:defaultdict(list))
    for row in records(ctx.db,"""SELECT candidate_id,path,sequence,state,confidence FROM pdf_review_field
                                 ORDER BY candidate_id,path,sequence"""):
        locators[row["candidate_id"]][row["path"]].append(row)
    issues = defaultdict(list)
    for row in records(ctx.db,"SELECT id,candidate_id,severity,code,field FROM pdf_review_issue WHERE status='open'"):
        issues[row["candidate_id"]].append(row)
    reviews, review_digest = adjudications.load(ctx.args.adjudications, ctx.revision, {row["id"] for row in pool})
    decisions, reviewed = {}, {}
    for row in pool:
        if not ctx.in_scope(row["source_id"],row["category"]):
            continue
        data, provenance = row["fields"],row["provenance"]
        relationship = data.get("documentary_owner") or data.get("spell_heading") or provenance.get("owner_title")
        categories = OWNER_CATEGORY.get(row["category"],())
        if not categories and data.get("table_title"):
            relationship,categories = data["table_title"],("table",)
        dependencies = []
        if categories:
            valid = [candidate for kind in categories
                     for candidate in by_name.get((row["source_id"],title(relationship or ""),kind),())
                     if candidate["id"]!=row["id"]]
            state = ("staged_unconfirmed" if len(valid)==1 else "ambiguous" if valid else
                     "documentary_section" if provenance.get("owner_status")=="section" else "missing")
            dependencies.append({"role":"documentary_owner","name":relationship,"state":state,
                                 "targets":[{"id":candidate["id"],"status":candidate["status"]} for candidate in valid]})
        if row["origin_version_id"] is not None:
            origin = ctx.main.execute("SELECT active,canonical_id FROM canonical_record WHERE version_id=?",
                                      (row["origin_version_id"],)).fetchone()
            state = "linked_unconfirmed" if origin and origin[0] and origin[1]==row["canonical_id"] else "unresolved"
            dependencies.append({"role":"origin_version","state":state,"version_id":row["origin_version_id"]})
        identifier = row["id"]
        if identifier in reviews:
            review = reviews[identifier]
            fields = adjudications.validate(ctx.main,row,locators[identifier],review)
            reviewed[identifier] = (row, fields, dependencies, review["dependencies"])
        result = assess(row,locators[identifier],issues[identifier],dependencies)
        add = {key:row[key] for key in ("id","name","source_id","physical","category","kind","bbox")}
        decisions[identifier] = {**add,**result}
    # Las dependencias apuntan a propietarios aptos del mismo lote. Los ciclos
    # carecen de un propietario ya acreditado y permanecen excluidos.
    eligible = set()
    while reviewed:
        newly_eligible = set()
        for identifier, (row, fields, dependencies, proofs) in reviewed.items():
            adjudications.confirm_dependencies(dependencies,proofs,eligible)
            result = assess(row,locators[identifier],issues[identifier],dependencies,
                            identity_confirmed=True,contrasted_paths=fields,preparation_confirmed=True)
            decisions[identifier].update(result)
            if result["incorporation"] == "eligible":
                newly_eligible.add(identifier)
        if not newly_eligible:
            break
        eligible.update(newly_eligible)
        for identifier in newly_eligible:
            del reviewed[identifier]
    decisions = list(decisions.values())
    for profile in decisions:
        profile["diagnosis"] = diagnosis(profile,ctx.revision)
    breakdown = distribution(decisions)
    dimensions = ("documentary_extraction","completeness","contrast","identity","incorporation","automation")
    stats = {key:dict(Counter(row[key] for row in decisions)) for key in dimensions}
    stats.update(high_candidates=sum(any(i["severity"]=="high" for i in row["severe_issues"]) for row in decisions),
                 exclusion_reasons=breakdown["total"]["exclusion_reasons"],
                 diagnoses=breakdown["total"]["diagnoses"],
                 missing_critical_fields=dict(Counter(field for row in decisions for field in row["critical_fields_missing"])),
                 dependencies=dict(Counter(dep["state"] for row in decisions for dep in row["dependencies"])),
                 field_states=dict(Counter(f["state"] for row in decisions for f in row["field_quality"].values())))
    invalid = [r["id"] for r in decisions if r["incorporation"]=="eligible" and
               (r["reasons"] or not r["preparation_confirmed"] or r["identity"]!="confirmed"
                or r["completeness"]!="requirements_present" or r["contrast"]!="fields_contrasted"
                or r["severe_issues"] or any(dep["state"]!="confirmed" for dep in r["dependencies"]))]
    return Outcome("FAIL" if invalid else "PASS",{"summary":stats,"distribution":breakdown,"profiles":decisions,
                                                  "adjudications_sha256":review_digest,"invalid":invalid},
                   "" if not invalid else "Hay perfiles aptos que incumplen condiciones de calidad.")
