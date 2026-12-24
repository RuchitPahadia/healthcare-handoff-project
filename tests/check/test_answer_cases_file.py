"""Checks the answer cases file itself, not the rules that mark answers."""

import json
from collections import Counter
from pathlib import Path

CASES = json.loads(Path(__file__).with_name("answer_cases.json").read_text(encoding="utf-8"))
FIELDS = {"MEDICATION", "ALLERGY", "TEST", "DOSE"}
UNITS = {"mg", "mcg", "g", "units", "ml", "mmol", "puffs", "tablets"}
NAMES = [c for c in CASES if c["field"] != "DOSE"]
DOSES = [c for c in CASES if c["field"] == "DOSE"]


def _text(value):
    return isinstance(value, str) and value.strip() != ""


def test_every_case_has_valid_fields():
    for case in CASES:
        assert set(case) == {"id", "field", "written", "entered", "right", "group", "why"}, case
        assert case["field"] in FIELDS, case
        assert isinstance(case["right"], bool), case
        assert all(_text(case[k]) for k in ("id", "written", "group", "why")), case
        entered = case["entered"]
        if case["field"] == "DOSE":
            assert set(entered) == {"amount", "unit"}, case
            assert _text(entered["amount"]) and entered["unit"] in UNITS, case
        else:
            assert _text(entered), case


def test_no_duplicate_ids_or_cases():
    assert len({c["id"] for c in CASES}) == len(CASES)
    keys = Counter((c["field"], c["written"], json.dumps(c["entered"], sort_keys=True)) for c in CASES)
    assert [k for k, n in keys.items() if n > 1] == []


def test_right_cases_meet_the_minimum_counts():
    right = [c for c in CASES if c["right"]]
    assert len(right) >= 140
    misspelt = [c for c in NAMES if c["right"] and c["group"].startswith("misspelling")]
    assert len(misspelt) >= 60
    assert len({c["written"].lower() for c in misspelt}) >= 40
    assert sum(c["right"] for c in DOSES) >= 25


def test_wrong_cases_meet_the_minimum_counts():
    assert sum(not c["right"] for c in CASES) >= 80
    similar = [c for c in NAMES
               if c["field"] == "MEDICATION" and not c["right"] and c["group"] == "similar_name"]
    assert len(similar) >= 35
    wrong_doses = [c for c in DOSES if not c["right"]]
    assert len(wrong_doses) >= 20
    assert any(c["group"] == "factor_ten" for c in wrong_doses)
    assert any(c["entered"]["unit"] == "mcg" and c["written"].endswith(" mg") for c in wrong_doses)
    assert any(c["entered"]["unit"] == "mg" and c["written"].endswith(" mcg") for c in wrong_doses)
