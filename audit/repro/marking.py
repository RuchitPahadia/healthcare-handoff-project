"""Typed names the check marks right although they are another thing.

Each row: what the sender wrote, what was typed, and why it is not the same. All rows go through
the marking function; three of them also through the whole API, up to a changed responsibility.
"""

from audit.repro.common import ok, verdict, ward  # first: it sets the test database
from app.domain.answers import ALLERGY, MEDICATION, TEST, same_name
from tests.check_api.conftest import right_body

WRONG = [
    ("strength", MEDICATION, "Digoxin 0.125", "digoxin 125 mg", "1000 times the strength"),
    ("strength", MEDICATION, "Bisoprolol 1.25", "bisoprolol 25 mg", "20 times the strength"),
    ("strength", MEDICATION, "Morphine 10 mg/5 ml", "morphine 10 mg/ml", "5 times the concentration"),
    ("strength", MEDICATION, "Heparin 5000 units", "heparin 5000 mg", "another unit"),
    ("strength", MEDICATION, "Morphine 10 mg", "morphine 10 ml", "another unit"),
    ("saline", MEDICATION, "Sodium chloride 3%", "normal saline", "normal saline is 0.9%"),
    ("saline", MEDICATION, "Sodium chloride 0.45%", "normal saline", "normal saline is 0.9%"),
    ("combination", MEDICATION, "Paracetamol (with codeine)", "paracetamol", "the codeine is gone"),
    ("combination", MEDICATION, "Piperacillin (with tazobactam)", "piperacillin", "one half of it"),
    ("route", MEDICATION, "Oral vancomycin", "IV vancomycin", "another route, another use"),
    ("route", MEDICATION, "Nebulised colistin", "IV colistin", "another route"),
    ("letter A", TEST, "Vitamin A level", "vitamin", "which vitamin"),
    ("letter A", TEST, "Hepatitis A IgM", "hepatitis IgM", "which hepatitis"),
    ("one letter", TEST, "Ureteroscopy", "urethroscopy", "another procedure"),
    ("one letter", TEST, "Myelogram", "pyelogram", "another test"),
    ("one letter", TEST, "MRI ileum", "MRI ilium", "bowel or bone"),
    ("one letter", ALLERGY, "Mustard", "custard", "another allergen"),
    ("known", MEDICATION, "OxyContin", "OxyNorm", "in docs/KNOWN_ISSUES.md already"),
    ("known", TEST, "24 hour ECG", "12 lead ECG", "in docs/KNOWN_ISSUES.md already"),
]
RIGHT = [
    (TEST, "INR", "international normalised ratio"),
    (ALLERGY, "Iodinated contrast", "iodinated contrast media"),
    (MEDICATION, "Paracetamol PRN", "paracetamol"),
    (MEDICATION, "Amoxicillin TDS", "amoxicillin"),
    (ALLERGY, "Penicillin - anaphylaxis", "penicillin"),
]



def through_the_api(drug: str, typed: str) -> str:
    """One handoff with this medicine: the name is typed wrong, everything else is right."""
    fact = {"kind": "MEDICATION", "payload": {"drug": drug, "action": "START", "dose": "5 mg",
                                              "route": "PO", "frequency": "q8h"}}
    for _ in range(40):  # until the check happens to ask for the name
        with ward() as w:
            url = w.create(tasks=(), illness_severity="STABLE", allergy_status="NONE_KNOWN",
                           facts=[fact])
            w.submit(url)
            check, used = w.start_check(url), False
            while check["question"]:
                question = check["question"]
                body = right_body(w.db, question["id"])
                if question["answer_type"] == "NAME":
                    body, used = {"question_id": question["id"], "text": typed}, True
                check = ok(w.call("receiver", "POST", f"/checks/{check['id']}/answers", body))["check"]
            if used:
                return f"check {check['status']}, accept {w.accept(url).status_code}, handoff {w.handoff(url)['status']}"
    return "the name was never asked"


if __name__ == "__main__":
    accepted = [row for row in WRONG if same_name(row[1], row[2], row[3])]
    for kind, _, written, typed, why in WRONG:
        mark = "ACCEPTED" if any(row[2:4] == (written, typed) for row in accepted) else "refused"
        print(f"{mark:9} {kind:12} written {written!r}, typed {typed!r}: {why}")
    for field, written, typed in RIGHT:
        print(f"{'accepted' if same_name(field, written, typed) else 'REFUSED':9} right answer {typed!r} for {written!r}")
    for written, typed in (("Digoxin 0.125", "digoxin 125 mg"), ("Sodium chloride 3%", "normal saline"),
                           ("Piperacillin (with tazobactam)", "piperacillin")):
        print(f"through the API, written {written!r}, typed {typed!r}: {through_the_api(written, typed)}")
    verdict(any(row[0] != "known" for row in accepted))
