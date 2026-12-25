import json

from audit.repro import blind
from experiments.receiver import marking


def case(number, field, written, entered, right, group="g"):
    return {"id": number, "field": field, "written": written, "entered": entered,
            "right": right, "group": group, "why": "test"}


DOSE = {"amount": "1000", "unit": "mg"}
CASES = [case("a", "MEDICATION", "Warfarin", "warfarin", True),
         case("b", "MEDICATION", "Warfarin", "heparin", True),          # counts as refused
         case("c", "MEDICATION", "Warfarin", "warfarin", False, "h"),   # counts as accepted
         case("d", "DOSE", "1 g", DOSE, True, "h"),
         case("e", "DOSE", "a lot", DOSE, True, "h"),
         case("f", "MEDICATION", "500 mg", "500 mg", False, "h")]


def test_counts_refused_accepted_and_not_askable():
    total = marking.marking(CASES)["total"]
    right, wrong = total["right"], total["wrong"]
    assert total["cases"] == 6
    assert (right["total"], right["askable"], right["ids"], right["not_askable_ids"]) == (
        4, 3, ["b"], ["e"])
    assert (wrong["total"], wrong["askable"], wrong["ids"], wrong["not_askable_ids"]) == (
        2, 1, ["c"], ["f"])
    assert (right["right_refused"]["k"], wrong["wrong_accepted"]["k"]) == (1, 1)


def test_writes_both_files_and_every_case_is_counted(tmp_path):
    marking.main(["--out", str(tmp_path)])
    report = json.loads((tmp_path / "marking.json").read_text(encoding="utf-8"))
    total = report["total"]
    assert total["right"]["total"] + total["wrong"]["total"] == total["cases"]
    assert sum(g["cases"] for g in report["groups"].values()) == total["cases"]
    assert "## Marking of typed answers" in (tmp_path / "marking.md").read_text(encoding="utf-8")


def test_the_auditors_list_is_marked_as_the_check_marks_it(tmp_path):
    marking.main(["--out", str(tmp_path), "--name", "blind_audit"])
    report = json.loads((tmp_path / "blind_audit.json").read_text(encoding="utf-8"))
    cases = json.loads(blind.CASES.read_text(encoding="utf-8"))
    marks = {f"b{c['n']:03}": blind.marked(c) for c in cases}

    assert report["total"]["cases"] == len(cases) == 195
    assert set(report["groups"]) == {"names", "doses", "times"}
    for label, bad, mark in (("right", "ids", False), ("wrong", "ids", True)):
        here = [f"b{c['n']:03}" for c in cases if c["right"] is (label == "right")]
        assert report["total"][label][bad] == [i for i in here if marks[i] is mark]
        assert report["total"][label]["not_askable_ids"] == [i for i in here if marks[i] is None]
    assert "An auditor wrote" in (tmp_path / "blind_audit.md").read_text(encoding="utf-8")
