"""What the check asks when a name or a dose is written in a way with two readings.

Such a name is not asked by typing (third addition to Amendment 7), and nor is such a dose.
Each handoff here is sent twice, once written plainly and once oddly, and its check is taken 25
times through the API. The check must hold the questions that the protocol asks for (2 for a
stable patient, 4 for an unstable one), and never ask for the odd name or dose by typing.
What it may lose is the extra question of a short handoff, which has to be a typed one
(docs/KNOWN_ISSUES.md). First come typed doses: no other amount may count.
"""

from collections import Counter

from app.domain.answers import askable_dose, same_dose
from audit.repro.common import ok, verdict, ward
from tests.check_api.conftest import right_body


def medicine(drug, dose="5 mg", action="START"):
    return {"kind": "MEDICATION", "payload": {"drug": drug, "action": action, "dose": dose,
                                              "route": "PO", "frequency": "q8h"}}


def allergy(substance):
    return {"kind": "ALLERGY", "payload": {"substance": substance, "reaction": "Rash", "severity": "MILD"}}


KNOWN, NONE = "HAS_ALLERGIES", "NONE_KNOWN"
CASES = (  # what, allergy status, facts written plainly, the same facts written oddly
    ("only a medicine", NONE, [medicine("Digoxin 0.125 mg")], [medicine("Digoxin 0,125 mg")]),
    ("only a medicine, remark", NONE, [medicine("Aspirin")], [medicine("Aspirin (with heparin cover)")]),
    ("only an allergy", KNOWN, [allergy("Penicillin 500 mg")], [allergy("Penicillin .5 g")]),
    ("two medicines, one odd", NONE, [medicine("Digoxin 0.125 mg"), medicine("Warfarin")],
     [medicine("Digoxin 0,125 mg"), medicine("Warfarin")]),
    ("medicine and allergy", KNOWN, [medicine("Warfarin 1.5 mg"), allergy("Latex")],
     [medicine("Warfarin 1,5 mg"), allergy("Latex")]),
    ("name and dose", NONE, [medicine("Digoxin 0.125 mg", "0.125 mg")],
     [medicine("Digoxin 0,125 mg", "0,125 mg")]),
    ("only the dose", NONE, [medicine("Digoxin", "0.125 mg")], [medicine("Digoxin", "0,125 mg")]),
)
# written, typed amount, unit, right
DOSES = (
    ("0,125 mg", "125", "mg", False), ("0,125 mg", "0.125", "mg", True), ("1,5 mg", "15", "mg", False),
    ("1,5 mg", "1.5", "mg", True), ("125 mg", "0,125", "mg", False), ("0.125 mg", "0,125", "mg", True),
    ("5,000 units", "5000", "units", True), ("5,000 units", "5", "units", False),
    ("5000 units", "5,000", "units", True), (".5 mg", "5", "mg", False), (".5 mg", "0.5", "mg", True),
    ("5 mg", ".5", "mg", False), ("1,250 mg", "1250", "mg", True), ("1,250 mg", "1.25", "mg", False),
    ("2,50 mg", "250", "mg", False), ("inj.10 mg", "0.1", "mg", False), ("1/2 tablet", "2", "tablets", False))
TIMES = 25
LEAST = {"STABLE": 2, "UNSTABLE": 4}
PLAN = {"kind": "CONTINGENCY", "payload": {"condition": "Pulse below 50", "action": "Stop and call"}}


def asked(status: str, facts: list, severity: str) -> tuple:
    """(questions in all, {(kind of answer, prompt without the name)}, the fewest in a check)."""
    facts = facts + [PLAN] * (severity == "UNSTABLE")  # the gate asks for one
    names = sorted({str(v) for f in facts for v in f["payload"].values()}, key=len, reverse=True)
    kinds, sizes = Counter(), []
    for _ in range(TIMES):
        with ward() as w:
            url = w.create(tasks=(), illness_severity=severity, allergy_status=status, facts=facts)
            answer = w.submit(url)
            assert answer["status"] == "PENDING_REVIEW", answer
            check, size = w.start_check(url), 0
            while check["question"]:
                question, size = check["question"], size + 1
                prompt = question["prompt"]
                for name in names:
                    prompt = prompt.replace(name, "...")
                kinds[question["answer_type"], prompt] += 1
                check = ok(w.call("receiver", "POST", f"/checks/{check['id']}/answers",
                                  right_body(w.db, question["id"])))["check"]
            assert check["status"] == "PASSED"
            sizes.append(size)
    return sum(sizes), kinds, min(sizes)


if __name__ == "__main__":
    fault = False
    for written, amount, unit, right in DOSES:
        marked, by_typing = same_dose(written, amount, unit), askable_dose(written)
        fault |= marked and not right
        print(f"dose {written!r}, typed {amount!r} {unit}: {'right' if marked else 'wrong'}"
              + ("" if by_typing else " (never asked by typing)")
              + (", but it is right" if right and by_typing and not marked else ""))
    for what, status, plain, odd in CASES:
        for severity in ("STABLE", "UNSTABLE"):
            (_, _, least), (_, kinds, fewest) = (asked(status, facts, severity) for facts in (plain, odd))
            print(f"{what}, {severity}: at least {fewest} questions (written plainly {least})")
            for (kind, prompt), n in sorted(kinds.items()):
                print(f"   {n:3} {kind:7} {prompt}")
                fault |= kind == ("DOSE" if what == "only the dose" else "NAME") and what in (
                    "only a medicine", "only a medicine, remark", "only an allergy", "name and dose",
                    "only the dose")
            fault |= fewest < LEAST[severity]
    verdict(fault)
