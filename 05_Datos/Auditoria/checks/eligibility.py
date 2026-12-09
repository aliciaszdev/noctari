"""Puerta de calidad de solo lectura para perfiles y campos de staging."""
import json
from collections import Counter, defaultdict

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


def assess(candidate, evidence, issues, dependencies=(), *, identity_confirmed=False, automation="not_assessed"):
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
        elif any(row["state"]=="contrasted" and row["confidence"]=="documented" for row in readings):
            state = "contrasted"
        else:
            state = "observed"
        fields[path] = {"state":state,"eligible":state=="contrasted","issues":related,"locators":len(readings)}
    reasons = []
    if candidate["status"]!="eligible":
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
    return {"documentary_extraction":candidate["status"],
            "completeness":"partial" if missing or candidate["status"]=="partial" else "requirements_present"
                           if required else "not_assessed",
            "contrast":"fields_contrasted" if required and all(fields[path]["eligible"] for path in required)
                       else "pending",
            "identity":"confirmed" if identity_confirmed else candidate["resolution"],
            "incorporation":"excluded" if reasons else "eligible",
            "automation":automation,"reasons":reasons,"critical_fields_missing":missing,
            "severe_issues":severe,"field_quality":fields,"dependencies":list(dependencies)}


def audit_profiles(ctx):
    pool = records(ctx.main, """SELECT * FROM pdf_review_candidate_page WHERE revision_id=?
                                ORDER BY source_id,physical,ordinal,id""",(ctx.revision,))
    by_name = defaultdict(list)
    for row in pool:
        for field in ("fields","flags","provenance"):
            row[field] = json.loads(row[field])
        by_name[(row["source_id"],title(row["name"]),row["category"])].append(row)
    locators = defaultdict(lambda:defaultdict(list))
    for row in records(ctx.db,"SELECT candidate_id,path,state,confidence FROM pdf_review_field"):
        locators[row["candidate_id"]][row["path"]].append(row)
    issues = defaultdict(list)
    for row in records(ctx.db,"SELECT candidate_id,severity,code,field FROM pdf_review_issue WHERE status='open'"):
        issues[row["candidate_id"]].append(row)
    decisions = []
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
        result = assess(row,locators[row["id"]],issues[row["id"]],dependencies)
        add = {key:row[key] for key in ("id","name","source_id","physical","category","kind","bbox")}
        decisions.append({**add,**result})
    dimensions = ("documentary_extraction","completeness","contrast","identity","incorporation","automation")
    stats = {key:dict(Counter(row[key] for row in decisions)) for key in dimensions}
    stats.update(high_candidates=sum(any(i["severity"]=="high" for i in row["severe_issues"]) for row in decisions),
                 exclusion_reasons=dict(Counter(why for row in decisions for why in row["reasons"])),
                 missing_critical_fields=dict(Counter(field for row in decisions for field in row["critical_fields_missing"])),
                 dependencies=dict(Counter(dep["state"] for row in decisions for dep in row["dependencies"])),
                 field_states=dict(Counter(f["state"] for row in decisions for f in row["field_quality"].values())))
    invalid = [r["id"] for r in decisions if r["incorporation"]=="eligible" and
               (r["reasons"] or r["documentary_extraction"]!="eligible" or r["completeness"]!="requirements_present")]
    return Outcome("FAIL" if invalid else "PASS",{"summary":stats,"profiles":decisions,"invalid":invalid},
                   "" if not invalid else "Hay perfiles aptos que incumplen condiciones de calidad.")
