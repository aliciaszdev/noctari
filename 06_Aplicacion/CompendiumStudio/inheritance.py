"""Sparse versioned overrides for personal variants."""
import copy

from .model import Invalid


def _keyed(sequence):
    if not isinstance(sequence,list):
        return None
    keyed = {}
    for row in sequence:
        if not isinstance(row,dict) or not isinstance(row.get("id"),str) or row["id"] in keyed:
            return None
        keyed[row["id"]] = row
    return keyed


def diff(before, after):
    """Return no instruction for an inherited value, including unchanged components."""
    if before==after:
        return None
    if isinstance(before,dict) and isinstance(after,dict):
        changes = {}
        for key in sorted(before.keys()|after.keys()):
            if key not in after:
                changes[key] = {"op":"remove"}
            elif key not in before:
                changes[key] = {"op":"replace","value":after[key]}
            elif change := diff(before[key],after[key]):
                changes[key] = change
        return {"op":"map","entries":changes}
    old,new = _keyed(before),_keyed(after)
    if old is not None and new is not None:
        order = list(new) if list(old)!=list(new) and set(old)==set(new) else []
        children = diff(old,new)
        if children or order:
            return {"op":"components","entries":children["entries"] if children else {},"order":order}
    return {"op":"replace","value":after}


def apply(value, change):
    if not change:
        return copy.deepcopy(value)
    kind = change.get("op")
    if kind=="replace":
        return copy.deepcopy(change["value"])
    if kind=="map":
        result = copy.deepcopy(value) if isinstance(value,dict) else {}
        for key,operation in change["entries"].items():
            if operation["op"]=="remove":
                result.pop(key,None)
            else:
                result[key] = apply(result.get(key),operation)
        return result
    if kind=="components":
        rows = _keyed(value) or {}
        patched = apply(rows,{"op":"map","entries":change["entries"]})
        order = [key for key in change["order"] if key in patched]
        order += [key for key in patched if key not in order]
        return [patched[key] for key in order]
    raise Invalid("No se reconoce la modificación heredada.")


def display_changes(base, effective):
    old,new = base.get("studio_profile",{}),effective.get("studio_profile",{})
    return [
        {"field":field,"kind":"removed" if field not in new else "added" if field not in old else
            "inherited" if old[field]==new[field] else "changed","base":old.get(field),"value":new.get(field)}
        for field in sorted(old.keys()|new.keys())
    ]
