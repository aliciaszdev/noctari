"""Cotejos humanos de staging vinculados a una revisión publicada."""
import hashlib
import json


def load(path, revision, candidate_ids):
    if path is None:
        return {}, None
    try:
        content = path.read_bytes()
        document = json.loads(content.decode("utf-8-sig"))
    except (OSError, ValueError) as error:
        raise ValueError(f"No se pudo leer el archivo de cotejos: {error}") from error
    if not isinstance(document, dict) or document.get("revision") != revision:
        raise ValueError("Los cotejos deben identificar exactamente la revisión documental.")
    if not isinstance(document.get("candidates"), dict) or set(document["candidates"]) - candidate_ids:
        raise ValueError("Los cotejos deben identificar candidatos de esta revisión.")
    return document["candidates"], hashlib.sha256(content).hexdigest()


def reference(value, key="reference"):
    return isinstance(value, dict) and isinstance(value.get(key), str) and bool(value[key].strip())


def validate(db, candidate, evidence, decision):
    """Un cotejo acredita el valor de staging y sus localizadores sin sustituirlos."""
    identifier = candidate["id"]
    if (not reference(decision, "reviewer") or not reference(decision)
            or not isinstance(decision.get("fields"), dict)
            or not isinstance(decision.get("dependencies"), dict)):
        raise ValueError(f"Cotejo incompleto para {identifier}.")
    reviewed = set()
    for path, field in decision["fields"].items():
        sequences = [row["sequence"] for row in evidence.get(path, ())]
        if (not reference(field) or not sequences or field.get("sequences") != sequences
                or "value" not in field or path not in candidate["fields"]
                or json.dumps(field["value"], sort_keys=True) != json.dumps(candidate["fields"][path], sort_keys=True)):
            raise ValueError(f"El valor o los localizadores del campo {path} no coinciden para {identifier}.")
        reviewed.add(path)
    identity = decision.get("identity")
    if not reference(identity) or not reference(identity, "canonical_id"):
        raise ValueError(f"Cotejo de identidad incompleto para {identifier}.")
    canonical = identity["canonical_id"]
    matches = db.execute("SELECT 1 FROM canonical_entity WHERE id=? AND category=? AND scope='official'",
                         (canonical, candidate["category"])).fetchone()
    if not matches or candidate["canonical_id"] not in (None, canonical) or candidate["resolution"] == "ambiguous":
        raise ValueError(f"El enlace canónico requiere reconciliación previa para {identifier}.")
    return reviewed


def confirm_dependencies(dependencies, reviewed, eligible_owners):
    for dependency in dependencies:
        role = dependency["role"]
        approval = reviewed.get(role)
        if not reference(approval):
            continue
        if role == "origin_version" and dependency["state"] == "linked_unconfirmed":
            if approval.get("target") == dependency["version_id"]:
                dependency["state"] = "confirmed"
        if role == "documentary_owner" and dependency["state"] == "staged_unconfirmed":
            target = dependency["targets"][0]["id"]
            if approval.get("target") == target and target in eligible_owners:
                dependency["state"] = "confirmed"
