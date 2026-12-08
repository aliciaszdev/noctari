import json
import re
from collections import Counter

from checks.documentary import loc
from core.model import Check, Outcome, clear_or_review, expect


DICE = re.compile(r"[1-9]\d*d(?:[2-9]|[1-9]\d+)(?:\s*[-+−]\s*\d+)?", re.I)
DAMAGE = set("ácido contundente cortante frío fuego fuerza necrótico perforante psíquico radiante relámpago trueno veneno".split())
ATTACK = re.compile(r"^(?:ataque (?:de arma|de conjuro)|\+\d+ al ataque)\b", re.I)


def anomalies(audit, field_group):
    results = []
    for candidate in audit.candidates:
        fields = candidate["fields"]
        faults = {}
        if field_group == "numbers":
            dice = fields.get("dice_candidates", [])
            if not isinstance(dice, list) or any(not isinstance(roll, str) or not DICE.fullmatch(roll) for roll in dice):
                faults["dice_candidates"] = dice
            for path, pair in fields.items():
                if path.startswith("abilities.") and (not isinstance(pair, dict) or type(pair.get("score")) is not int
                        or type(pair.get("modifier")) is not int or pair["modifier"] != (pair["score"] - 10) // 2):
                    faults[path] = pair
            for distance in fields.get("distances", []):
                if not isinstance(distance, dict):
                    faults["distances"] = distance
                    continue
                unit, squares, amount = (distance.get(key) for key in ("unit", "grid_squares", "amount"))
                if (not distance.get("original") or
                        squares is not None and (unit not in ("feet", "meters") or not isinstance(amount, (int, float))
                                                 or abs(squares * (5 if unit == "feet" else 1.5) - amount) > 0.0001)):
                    faults.setdefault("distances", []).append(distance)
        if field_group == "roles":
            action_lists = ("actions", "reactions", "legendary_actions", "bonus_actions")
            for key in action_lists:
                if key in fields and isinstance(fields[key], list):
                    incomplete = [entry for entry in fields[key] if not isinstance(entry, dict)
                                  or not entry.get("name") or not entry.get("text")]
                    if incomplete:
                        faults[key] = incomplete
            passive_attacks = [entry.get("name") for entry in fields.get("special_abilities", [])
                               if isinstance(entry, dict) and ATTACK.search(str(entry.get("text", "")))]
            if passive_attacks:
                faults["attacks_in_passives"] = passive_attacks
            damage = fields.get("damage_type_candidates", []) or []
            if any(not isinstance(kind, str) or kind.casefold() not in DAMAGE for kind in damage):
                faults["damage_type_candidates"] = damage
            mentions = fields.get("semantic_mentions", [])
            only_non_damage = {m["damage_type"] for m in mentions if m.get("role") in ("immunity", "resistance", "vulnerability")
                               and m.get("damage_type")} - {m["damage_type"] for m in mentions if m.get("role") == "damage"
                                                           and m.get("damage_type")}
            if candidate["category"] == "spell" and only_non_damage.intersection(damage):
                faults["damage_role_overlap"] = sorted(only_non_damage.intersection(damage))
        if field_group == "conditions":
            attunement = fields.get("attunement")
            if candidate["category"] == "magic_item" and (
                    attunement not in ("required", "not_required", "pending") or
                    fields.get("attunement_mentioned") is True and attunement == "not_required" or
                    fields.get("attunement_requirements") and attunement != "required"):
                faults["attunement"] = attunement
            prerequisite = fields.get("prerequisite")
            if isinstance(prerequisite, str):
                if re.search(r"beneficios|[•●]|\bpuedes\b", prerequisite, re.I):
                    faults["prerequisite"] = prerequisite
            if "benefits" in fields and (not fields["benefits"] or not isinstance(fields["benefits"], list)):
                faults["benefits"] = fields["benefits"]
            if fields.get("concentration") is False and "concentración" in str(fields.get("duration", "")).casefold():
                faults["concentration"] = fields["duration"]
            for key in ("charge_mentions", "scaling_mentions", "operand_reconstructions", "resources"):
                if key in fields and not fields[key]:
                    faults[key] = fields[key]
        if faults:
            results.append({**loc(candidate), "fields": faults})
    return clear_or_review(results, "Las señales requieren contrastar el alcance del texto o el dato numérico.")


def inspect_tables(audit, group):
    actual = []
    for candidate in audit.candidates:
        if candidate["category"] != "table":
            continue
        fields = candidate["fields"]
        cells = audit.cells[candidate["id"]]
        row_count, col_count = fields.get("row_count"), fields.get("column_count")
        faults = {}
        if group == "geometry":
            if not isinstance(row_count, int) or not isinstance(col_count, int) or min(row_count, col_count) <= 0:
                faults["shape"] = [row_count, col_count]
            else:
                grid = {(r, c) for r in range(row_count) for c in range(col_count)}
                positions = {(cell["row_no"], cell["column_no"]) for cell in cells}
                if grid - positions:
                    faults["missing_positions"] = sorted(grid - positions)
                if positions - grid:
                    faults["outside_grid"] = sorted(positions - grid)
                wrong = []
                limits = fields.get("column_limits", [])
                for cell in cells:
                    r, c = cell["row_no"], cell["column_no"]
                    box = json.loads(cell["bbox"])
                    if (cell["row_span"] < 1 or cell["column_span"] < 1
                            or r + cell["row_span"] > row_count or c + cell["column_span"] > col_count or len(box) != 4):
                        wrong.append([r, c, "span_or_box"])
                    elif cell["status"] in ("observed", "reconstructed") and cell["value"] is None:
                        wrong.append([r, c, "observed_without_value"])
                    elif (len(limits) == col_count + 1 and (r, c) in grid and cell["column_span"] == 1
                          and box != [0, 0, 0, 0] and not fields.get("segment_starts")
                          and not limits[c] - 3 <= (box[0] + box[2]) / 2 <= limits[c+1] + 3):
                        wrong.append([r, c, "cell_center_outside_column"])
                if wrong:
                    faults["geometry"] = wrong
        elif group == "progression":
            if fields.get("observed_levels") is not None or any(key.startswith("slot_") for key in fields.get("column_keys", [])):
                levels = [cell["value"] for cell in cells if cell["column_no"] == 0 and type(cell["value"]) is int]
                wanted = list(range(1, 21)) if candidate["name"].casefold().startswith("progresión") else sorted(set(levels))
                if levels != wanted:
                    faults["levels"] = {"observed": levels, "expected": wanted}
                pending = [[cell["row_no"], cell["column_no"]] for cell in cells
                           if cell["status"] in ("pending_review", "unreadable")]
                if pending:
                    faults["pending_progression"] = pending
            if len({cell["physical"] for cell in cells}) > 1:
                pages = sorted({cell["physical"] for cell in cells})
                if pages != list(range(pages[0], pages[-1] + 1)) or not fields.get("segment_starts"):
                    faults["continuation_pages"] = pages
            if fields.get("table_type") in ("random", "random_table"):
                values = [cell["value"] for cell in cells if cell["column_no"] == 0 and cell["row_no"] > 0]
                intervals = []
                for value in values:
                    match = re.fullmatch(r"(\d+)(?:\s*[-–—]\s*(\d+))?", str(value))
                    if match:
                        start, end = match.groups()
                        intervals.append((int(start), int(end or start)))
                if len(intervals) != len(values) or any(b < a for a, b in intervals) or any(
                        b + 1 != c for (_, b), (c, _) in zip(intervals, intervals[1:])):
                    faults["random_intervals"] = intervals
        else:
            faults = {
                "dimensions": [row_count, col_count], "table_type": fields.get("table_type"),
                "owner": fields.get("documentary_owner"), "owner_status": candidate["provenance"].get("owner_status"),
                "cell_states": dict(Counter(cell["status"] for cell in cells)),
                "physical_pages": sorted({cell["physical"] for cell in cells}),
                "needs_review": [{k: cell[k] for k in ("physical","row_no","column_no","status","value","bbox")}
                                 for cell in cells if cell["status"] in ("pending_review", "unreadable", "reconstructed")],
            }
        if faults:
            actual.append({**loc(candidate), **faults})
    if group == "inventory":
        unresolved = any(row["needs_review"] or row["owner_status"] in (None, "pending", "proposed") for row in actual)
        return Outcome("MANUAL_REVIEW" if unresolved else "PASS", actual,
                       "Hay celdas, reconstrucciones o propiedad pendientes de contraste." if unresolved else "")
    return clear_or_review(actual, "Cotejar geometría, secuencias o valores con la tabla impresa.")


def checks(audit):
    semantic = (
        ("SEM-004", "Dados, características, modificadores y unidades", "numbers"),
        ("SEM-005", "Acciones, rasgos y papeles de daño", "roles"),
        ("SEM-006", "Sintonización, prerrequisitos, beneficios y recursos", "conditions"),
    )
    for key, label, group in semantic:
        yield Check(key, label, "Semántica", "medium", [], "Campos almacenados y reglas independientes",
                    lambda group=group: anomalies(audit, group))
    for index, (label, group) in enumerate((
        ("Propietarios, dimensiones y estados de celda", "inventory"),
        ("Celdas ausentes, extensiones y desplazamientos", "geometry"),
        ("Niveles, progresiones, tablas aleatorias y continuación", "progression"),
    ), 1):
        yield Check(f"TAB-{index:03}", label, "Tablas", "high", "Retícula y propiedad demostrables",
                    "Celdas, coordenadas y páginas de la revisión", lambda group=group: inspect_tables(audit, group))
    yield Check("SEM-007", "Incidencias críticas sin bloqueo", "Semántica", "critical", [],
                "Cruce de incidencias abiertas con estado del candidato",
                lambda: expect(audit.criticals().actual["critical_candidates_without_block"], []))
