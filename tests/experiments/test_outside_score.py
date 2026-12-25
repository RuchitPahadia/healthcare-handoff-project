"""E4 planting and scoring. Every record written out here is made up; none is from the data."""

import json
import subprocess
from random import Random

import pytest

from experiments.benchmark import gates
from experiments.outside import convert, plant, score

GOAL = "Future_Goal/TaskToBeCompleted/ExpectedOutcome"
DIAGNOSIS = "PatientIntroduction_AdmissionReason/Diagnosis"
MED, DOSE, NAME = ("Medication_Medicine", "Medication_Dosage",
                   "PatientIntroduction_Lastname")


def sentence(*parts) -> list:
    words = []
    for part in parts:
        text, label = (part, "NA") if isinstance(part, str) else part
        words += [(word, label) for word in text.split()]
    return words


def record(number=1, drug="zedamol", other="quillin", illness="sore elbow"):
    built = convert.filled(number, [
        sentence(("Vantry", NAME), "has", (illness, DIAGNOSIS)),
        sentence("started on", (drug, MED), ("5 mg", DOSE)),
        sentence("takes", (other, MED), ("20 mg", DOSE)),
        sentence(("paint the splint", GOAL), "and", ("measure the elbow", GOAL))])
    medicines = [t for p, t in zip(built.pieces, built.texts) if p.heading == MED]
    return {"case": built.case(), "account": built.account(), "medicines": medicines}


DONOR = plant.Donor(record(2, "brillox", "cavorin", "stiff neck")["case"], ["brillox"])


def planted(error, one=None, seed=3):
    one = one or record()
    before = json.dumps(one["case"], sort_keys=True)
    made = plant.plant(error, one["case"], one["medicines"], [DONOR], Random(seed))
    assert json.dumps(one["case"], sort_keys=True) == before  # the case given is kept
    return made


def differences(a, b, path="") -> list:
    """The paths at which two cases differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted(set(a) | set(b))
                for d in differences(a.get(k), b.get(k), f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b))
                for d in differences(x, y, f"{path}[{i}]")]
    return [] if a == b else [path]


@pytest.mark.parametrize("error, changed", [
    ("summary gone", r"\.handoff\.summary"),
    ("receiver is the sender", r"\.handoff\.(receiver|tasks\[\d\]\.proposed_to)"),
    ("receiver switched off", r"\.staff\[1\]\.active"),
    ("task to the sender", r"\.handoff\.tasks\[\d\]\.proposed_to"),
    ("task due in the past", r"\.handoff\.tasks\[\d\]\.due_date"),
    ("task says nothing", r"\.handoff\.tasks\[\d\]\.title"),
    ("start and stop", r"\.handoff\.facts"),
    ("dose ten times too high", r"\.handoff\.(facts\[0\]\.payload\.dose|medication_notes)"),
    ("medicine swapped", r"\.handoff\.facts\[0\]\.payload\.drug"),
    ("other patient's summary", r"\.handoff\.summary"),
    ("task gone", r"\.handoff\.tasks"),
])
def test_each_error_changes_its_place_and_nothing_else(error, changed):
    case, place = planted(error)
    paths = differences(record()["case"], case)
    assert paths and all(__import__("re").fullmatch(changed, p) for p in paths), paths
    assert place["fields"]


def test_every_error_of_the_protocol_has_a_rule_for_matching():
    assert len(plant.ERRORS) == 11 and set(score.RIGHT) == set(plant.ERRORS)


def test_what_is_planted():
    case, place = planted("task due in the past")
    assert [t["due_date"] for t in case["handoff"]["tasks"] if t["due_date"]] == [
        "2026-07-01T04:00:00Z"]
    assert place["fields"][0].endswith(".due_date")
    doses = set()
    for seed in range(8):
        case, place = planted("dose ten times too high", seed=seed)
        handoff = case["handoff"]
        doses.add((place["place"], handoff["facts"][0]["payload"]["dose"],
                   handoff["medication_notes"]))
    assert doses == {("entry", "50 mg", "quillin (20 mg)"),
                     ("notes", "5 mg", "quillin (200 mg)")}
    assert planted("medicine swapped")[0]["handoff"]["facts"][0]["payload"]["drug"] == "brillox"
    assert "stiff neck" in planted("other patient's summary")[0]["handoff"]["summary"]


@pytest.mark.parametrize("seed", range(6))
def test_start_and_stop_adds_only_what_is_missing(seed):
    case, place = planted("start and stop", seed=seed)
    by_drug = {}
    for fact in case["handoff"]["facts"]:
        by_drug.setdefault(fact["payload"]["drug"], []).append(fact["payload"]["action"])
    assert sorted(max(by_drug.values(), key=len)) == ["START", "STOP"]
    assert len(place["entries"]) == 2
    assert all(f["payload"].keys() <= {"drug", "action", "dose"} for f in case["handoff"]["facts"])


def test_a_dose_with_a_thousands_separator_is_read_whole():
    one = record()
    one["case"]["handoff"]["facts"][0]["payload"]["dose"] = "1,000 units"
    one["case"]["handoff"]["medication_notes"] = None
    case, _ = planted("dose ten times too high", one)
    assert case["handoff"]["facts"][0]["payload"]["dose"] == "10000 units"


def test_an_error_needs_what_it_changes():
    bare = convert.filled(4, [sentence(("sore elbow", DIAGNOSIS))])
    one = {"case": bare.case(), "medicines": []}
    for error in ("task to the sender", "task gone", "start and stop", "medicine swapped",
                  "dose ten times too high"):
        assert planted(error, one) is None


# ------------------------------------------------------------- matching

def finding(code, field, level="BLOCK"):
    return {"code": code, "field": field, "level": level}


PLACE = {"fields": ["items[t1].due_date"], "entries": ["items[t1]"]}


def test_a_right_finding_counts_and_one_that_was_there_before_does_not():
    right = [finding("TASK_DUE_PAST", "items[t1].due_date")]
    assert score.found("task due in the past", PLACE, right, [])
    assert not score.found("task due in the past", PLACE, right, right)


def test_the_wrong_kind_or_the_wrong_place_does_not_count():
    for wrong in (finding("LAB_NO_DUE_DATE", "items[t1].due_date"),
                  finding("TASK_DUE_PAST", "items[t2].due_date")):
        assert not score.found("task due in the past", PLACE, [wrong], [])
    assert score.found("receiver switched off", {"fields": ["receiver"]},
                       [finding("RECEIVER_INACTIVE", "receiver_id")], [])
    assert score.found("task gone", {"fields": ["tasks"]}, [finding("NO_TASKS", "items")], [])


def test_the_present_gate_finds_what_it_has_a_rule_for():
    for error in ("summary gone", "receiver switched off", "task due in the past",
                  "start and stop"):
        case, place = planted(error)
        assert score.found(error, place, gates.present_gate(case),
                           gates.present_gate(record()["case"])), error


def test_every_code_that_counts_or_is_missing_is_one_a_gate_has():
    source = (score.ROOT / gates.GATE_FILE).read_text(encoding="utf-8")
    original = (score.ROOT / "experiments/benchmark/gates.py").read_text(encoding="utf-8")
    for code in set().union(score.MISSING, *score.RIGHT.values()):
        assert f'Rule("{code}"' in source or f'"{code}"' in original, code


def test_an_alarm_about_something_missing_is_no_false_alarm():
    found = [finding("NO_SEVERITY", "illness_severity"), finding("ITEMS_OPEN", "", "WARN")]
    assert score.false_alarms(found) == found[1:]


# ------------------------------------------------------------- the frozen rules

def test_the_guard_refuses_changed_rules_and_uncommitted_files(tmp_path):
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org",
                               *args], cwd=tmp_path, check=True, capture_output=True,
                              text=True).stdout.strip()

    git("init", "-q")
    for name in (*score.FROZEN_FILES, "app/domain/gate.py"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("one\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "frozen")
    frozen = git("rev-parse", "HEAD")
    score.guard(tmp_path, frozen)

    extra = tmp_path / "experiments/outside/extra.py"
    extra.write_text("new\n", encoding="utf-8")
    with pytest.raises(score.NotFrozen, match="uncommitted"):
        score.guard(tmp_path, frozen)
    extra.unlink()

    (tmp_path / score.FROZEN_FILES[0]).write_text("two\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "changed")  # committed, and still not the frozen rules
    with pytest.raises(score.NotFrozen, match="differ"):
        score.guard(tmp_path, frozen)


# ------------------------------------------------------------- the whole run

def test_the_output_holds_no_text_of_any_record(tmp_path, monkeypatch):
    words = ["Vantry", "zedamol", "quillin", "brillox", "splint", "elbow"]
    for half in (score.HELD_OUT, score.DEVELOPMENT):
        folder = tmp_path / "data" / half
        folder.mkdir(parents=True)
        for number in range(4):
            lines = [f"{word}\tx\t{label}\tNA" for word, label in
                     sentence(("Vantry", NAME), "has", ("sore elbow", DIAGNOSIS), ".")
                     + sentence("started on", ("zedamol brillox"[:7 + number % 2 * 8], MED),
                                ("5 mg", DOSE), "takes", ("quillin", MED), ".",
                                ("paint the splint", GOAL))]
            (folder / f"{number}.labels.txt").write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setenv("OUTSIDE_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(score, "guard", lambda: None)
    score.main(["--out", str(tmp_path / "out")])
    written = [(tmp_path / "out" / f"outside.{kind}").read_text(encoding="utf-8")
               for kind in ("json", "md")]
    for word in words:
        assert all(word.lower() not in text.lower() for text in written), word
    data = json.loads(written[0])
    assert list(data["halves"]) == ["held-out", "development"]
    assert data["halves"]["held-out"]["main"]["planted_in"] == 2
    # the caveats come before any number
    head = written[1].split("### ")[0]
    assert head.index("cannot cover") < head.index("Set 3") < head.index("Intervals")
