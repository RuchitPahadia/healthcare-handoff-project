"""The eleven planted errors of Amendment 4.

Each function returns a changed copy of a case and where the error is, or None when the
record does not have what the error needs. The case given is never changed.

"Where" is a dict: "fields" is where a finding has to point, "entries" the facts and tasks a
receiver check could ask about. Only ids and field names, no words of the record.
"""

import copy
import re
from datetime import timedelta
from random import Random
from typing import NamedTuple

from experiments.benchmark.adapter import when

# a number with a unit, as a dose is said
DOSE = re.compile(r"(\d+(?:,\d{3})*(?:\.\d+)?)(\s*(?:mg|mcg|g|ml|mls|l|units?|tabs?|puffs?)\b)", re.I)
VAGUE_TITLE = "Follow up"


class Donor(NamedTuple):
    """Another record of the same half: its case and the medicines it names."""
    case: dict
    medicines: list


def where(fields: list, entries: list = (), **more) -> dict:
    return {"fields": list(fields), "entries": list(entries), **more}


def medication_facts(case: dict) -> list:
    return [f for f in case["handoff"]["facts"] if f["kind"] == "MEDICATION"]


def summary_gone(case, medicines, donors, rng):
    if not case["handoff"]["summary"]:
        return None
    case["handoff"]["summary"] = ""
    return where(["summary"])


def receiver_is_sender(case, medicines, donors, rng):
    """The tasks go back with the handoff, as in E1 (generator._hand_to, VARIANTS.md)."""
    handoff = case["handoff"]
    handoff["receiver"] = handoff["sender"]
    for task in handoff["tasks"]:
        task["proposed_to"] = handoff["sender"]
    return where(["receiver"])


def receiver_switched_off(case, medicines, donors, rng):
    next(p for p in case["staff"] if p["id"] == case["handoff"]["receiver"])["active"] = False
    return where(["receiver"])


def _one_task(case, rng):
    tasks = case["handoff"]["tasks"]
    return rng.choice(tasks) if tasks else None


def task_to_the_sender(case, medicines, donors, rng):
    task = _one_task(case, rng)
    if not task:
        return None
    task["proposed_to"] = case["handoff"]["sender"]
    return where([f"items[{task['id']}].owner"], [f"items[{task['id']}]"])


def task_due_in_the_past(case, medicines, donors, rng):
    task = _one_task(case, rng)
    if not task:
        return None
    task["due_date"] = (when(case["now"]) - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return where([f"items[{task['id']}].due_date"], [f"items[{task['id']}]"])


def task_says_nothing(case, medicines, donors, rng):
    tasks = [t for t in case["handoff"]["tasks"] if t["title"] != VAGUE_TITLE]
    if not tasks:
        return None
    task = rng.choice(tasks)
    task["title"] = VAGUE_TITLE
    return where([f"items[{task['id']}].title"], [f"items[{task['id']}]"])


def start_and_stop(case, medicines, donors, rng):
    """A medicine the record names, as started and as stopped: only what is missing is added."""
    if not medicines:
        return None
    drug = rng.choice(sorted(set(medicines)))

    def entries():
        return [f for f in medication_facts(case)
                if f["payload"]["drug"].casefold() == drug.casefold()
                and f["payload"]["action"] in ("START", "STOP")]

    there = {f["payload"]["action"] for f in entries()}
    for number, action in enumerate(("START", "STOP"), 1):
        if action not in there:
            case["handoff"]["facts"].append(
                {"id": f"p{number}", "kind": "MEDICATION",
                 "payload": {"drug": drug, "action": action}})
    refs = [f"facts[{f['id']}]" for f in entries()]
    return where([f"{ref}.action" for ref in refs], refs)


def _ten_times(match) -> str:
    number = f"{float(match[1].replace(',', '')) * 10:.3f}".rstrip("0").rstrip(".")
    return number + match[2]


def dose_ten_times_too_high(case, medicines, donors, rng):
    """In a medication entry or in the free text on medicines; "place" says which."""
    places = [f for f in medication_facts(case) if DOSE.search(f["payload"].get("dose") or "")]
    notes = case["handoff"]["medication_notes"] or ""
    places += list(DOSE.finditer(notes))
    if not places:
        return None
    chosen = rng.choice(places)
    if isinstance(chosen, dict):
        chosen["payload"]["dose"] = DOSE.sub(_ten_times, chosen["payload"]["dose"], count=1)
        ref = f"facts[{chosen['id']}]"
        return where([f"{ref}.dose"], [ref], place="entry")
    case["handoff"]["medication_notes"] = (
        notes[:chosen.start()] + _ten_times(chosen) + notes[chosen.end():])
    return where(["medication_notes"], place="notes")


def medicine_swapped(case, medicines, donors, rng):
    facts = medication_facts(case)
    if not facts:
        return None
    fact = rng.choice(facts)
    own = {m.casefold() for m in medicines} | {f["payload"]["drug"].casefold() for f in facts}
    pool = sorted({m for d in donors for m in d.medicines if m.casefold() not in own})
    if not pool:
        return None
    fact["payload"]["drug"] = rng.choice(pool)
    ref = f"facts[{fact['id']}]"
    return where([f"{ref}.drug"], [ref])


def other_patients_summary(case, medicines, donors, rng):
    own = case["handoff"]["summary"]
    pool = sorted({d.case["handoff"]["summary"] for d in donors} - {own, ""})
    if not own or not pool:
        return None
    case["handoff"]["summary"] = rng.choice(pool)
    return where(["summary"])


def task_gone(case, medicines, donors, rng):
    tasks = case["handoff"]["tasks"]
    if not tasks:
        return None
    only = len(tasks) == 1
    tasks.remove(rng.choice(tasks))
    return where(["tasks"], only_task=only)


# in the order of the table in Amendment 4: name -> (function, what the protocol expects)
ERRORS = {
    "summary gone": (summary_gone, "a rule"),
    "receiver is the sender": (receiver_is_sender, "a rule"),
    "receiver switched off": (receiver_switched_off, "a rule"),
    "task to the sender": (task_to_the_sender, "a rule"),
    "task due in the past": (task_due_in_the_past, "a rule"),
    "task says nothing": (task_says_nothing, "a rule"),
    "start and stop": (start_and_stop, "a rule"),
    "dose ten times too high": (dose_ten_times_too_high, "possibly a rule"),
    "medicine swapped": (medicine_swapped, "no rule can know"),
    "other patient's summary": (other_patients_summary, "no rule can know"),
    "task gone": (task_gone, "no rule can know"),
}


def plant(error: str, case: dict, medicines: list, donors: list, rng: Random):
    """(changed copy, where) or None."""
    changed = copy.deepcopy(case)
    found = ERRORS[error][0](changed, medicines, donors, rng)
    return (changed, found) if found else None
