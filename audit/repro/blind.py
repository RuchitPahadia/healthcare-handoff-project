"""The 195 answers an auditor wrote and labelled before reading the marking rules or their list."""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.domain import answers

FIELDS = {"drug": "MEDICATION", "substance": "ALLERGY", "title": "TEST"}
CASES = Path(__file__).with_name("blind_cases.json")


def marked(case: dict):
    """True or False as the check would mark it, None if it would not ask for it like this."""
    written, entered = case["written"], case["entered"]
    if case["kind"] == "DOSE":
        if not answers.askable_dose(written):
            return None
        return answers.same_dose(written, entered["amount"], entered["unit"])
    if case["kind"] == "TIME":
        try:
            moment = datetime.fromisoformat(entered)
        except ValueError:
            return False
        due = datetime.fromisoformat(written.replace("Z", "+00:00")).replace(tzinfo=None)
        return answers.same_time(due, moment, ZoneInfo(case["zone"]))
    field = FIELDS[case["field"]]
    return answers.same_name(field, written, entered) if answers.askable_name(field, written) else None


if __name__ == "__main__":
    results = [(c, marked(c)) for c in json.loads(CASES.read_text(encoding="utf-8"))]
    print(Counter((c["kind"], "right" if c["right"] else "wrong",
                   {True: "accepted", False: "refused", None: "not asked"}[m]) for c, m in results))
    for case, mark in results:
        if mark is not None and mark != case["right"]:
            print("ACCEPTED" if mark else "refused ", case["n"], case["field"], case["written"], "|",
                  case["entered"], "|", case["why"])
