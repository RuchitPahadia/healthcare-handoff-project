"""The invented cases: alike in length and facts, one slip each, and nothing gives it away."""

import json
from collections import Counter
from dataclasses import replace
from datetime import datetime
from random import Random
from zoneinfo import ZoneInfo

import pytest

from app.domain import gate, receiver_check
from app.schemas.handoff import HandoffCreate
from app.services.views import handoff_view
from app.study import cases
from app.study.cases import load_cases
from app.study.place import CASES
from app.study.session import _ANSWERED
from tests.study.conftest import ZONE

PRACTICE, SCORED = load_cases()
EVERY = [PRACTICE, *SCORED]
KOLKATA = ZoneInfo(ZONE)
BUILDS = 300


def by_id(case):
    return case.id


def texts(case) -> list:
    """Every text of the handoff that a reader sees, without the labels of the page."""
    written = case.handoff
    found = [written["diagnosis_summary"], written["additional_notes"]]
    found += [v for f in written["facts"] for k, v in f["payload"].items()
              if k not in ("action", "severity") or f["kind"] == "CONTINGENCY"]
    return found + [t["title"] for t in written["tasks"]] + [t["due"]["time"]
                                                             for t in written["tasks"]]


def written_at(case, fact) -> str:
    """What stands in the handoff where the key fact points to."""
    if fact.kind == "SUMMARY":
        return case.handoff[fact.field]
    if fact.kind == "PENDING_TEST":
        task = next(t for t in case.handoff["tasks"] if t["entry"] == fact.entry)
        assert task["item_type"] == "LAB_TEST"
        return task["due"]["time"] if fact.field == "due_date" else task[fact.field]
    entry = next(f for f in case.handoff["facts"] if f["entry"] == fact.entry)
    assert entry["kind"] == fact.kind
    return entry["payload"][fact.field]


def test_one_practice_and_six_scored_cases_half_of_them_unstable():
    assert [c.id for c in SCORED] == [f"case{n}" for n in range(1, 7)]
    severities = [c.handoff["illness_severity"] for c in SCORED]
    assert severities == ["STABLE", "UNSTABLE"] * 3  # so the first four are balanced too
    assert not PRACTICE.facts
    names = [c.patient["name"] for c in EVERY] + [c.sender["name"] for c in EVERY]
    assert len(set(names)) == len(names)
    assert len({c.patient["mrn"] for c in EVERY}) == len(EVERY)


def test_the_cases_are_about_equally_long():
    words = {c.id: sum(len(t.split()) for t in texts(c)) for c in EVERY}
    middle = sorted(words.values())[len(words) // 2]
    assert all(abs(n - middle) <= 0.1 * middle for n in words.values()), words


@pytest.mark.parametrize("case", SCORED, ids=by_id)
def test_eight_key_facts_and_one_slip(case):
    assert len(case.facts) == 8
    assert sum(f.is_slip for f in case.facts) == 1
    for fact in case.facts:
        there = written_at(case, fact)
        assert fact.sent in there if fact.kind == "SUMMARY" else fact.sent == there
        assert fact.record.strip() and fact.question.endswith("?")


def test_the_slips_are_of_different_kinds():
    assert len({(c.slip.entry, c.slip.field) for c in SCORED}) == len(SCORED)


@pytest.mark.parametrize("case", SCORED, ids=by_id)
def test_a_reader_cannot_find_the_slip(case):
    """Nothing in the handoff says what is right, nor does a question of the recall test."""
    everything = " | ".join([*texts(case), *(f.question for f in case.facts)])

    assert not receiver_check.contains(everything, case.slip.record)


@pytest.mark.parametrize("case", SCORED, ids=by_id)
def test_no_question_gives_an_answer_away(case):
    questions = " | ".join(f.question for f in case.facts)

    for fact in case.facts:
        assert not receiver_check.contains(questions, fact.record)
        assert not receiver_check.contains(questions, fact.sent)


def test_every_case_asks_the_same_eight_questions():
    assert len({tuple(f.question for f in c.facts) for c in SCORED}) == 1


@pytest.mark.parametrize("case", EVERY, ids=by_id)
def test_the_api_would_take_the_handoff(case):
    now = datetime.utcnow()
    HandoffCreate(
        patient_id="p", assigned_to="r",
        facts=[{"kind": f["kind"], "payload": f["payload"]} for f in case.handoff["facts"]],
        follow_up_deadline=cases.at(case.handoff["follow_up_deadline"], now, KOLKATA),
        **{k: case.handoff[k] for k in ("priority", "illness_severity", "allergy_status",
                                        "diagnosis_summary", "additional_notes")})


@pytest.mark.parametrize("case", EVERY, ids=by_id)
def test_the_gate_finds_nothing_at_any_hour(three, case):
    """Not even a warning: the slip is the gate's to miss."""
    view = handoff_view(three.db, cases.send(three.db, case, datetime.utcnow(), KOLKATA))
    due = {task["title"]: task["due"] for task in case.handoff["tasks"]}
    for hour in (0, 6, 12, 18, 23):  # in UTC, so the local day changes on the way
        now = datetime(2027, 1, 14, hour, 45)
        then = replace(
            view, follow_up_deadline=cases.at(case.handoff["follow_up_deadline"], now, KOLKATA),
            tasks=tuple(replace(t, due_date=cases.at(due[t.title], now, KOLKATA))
                        for t in view.tasks))
        assert gate.evaluate(then, now) == []


@pytest.mark.parametrize("case", SCORED, ids=by_id)
def test_the_check_asks_some_key_facts_and_leaves_most(three, case):
    """Asked and unasked facts exist in every handoff, or the main comparison has a gap."""
    handoff = cases.send(three.db, case, datetime.utcnow(), KOLKATA)
    view = handoff_view(three.db, handoff)
    entries = cases.entries(three.db, case, handoff.id)
    counts = Counter()
    for seed in range(BUILDS):
        planned = receiver_check.build_check(view, Random(seed), zone=KOLKATA)
        wanted = {(entries.get(q.fact_ref), _ANSWERED.get((q.kind, q.field), q.field))
                  for q in planned}
        counts[sum((f.entry, f.field) in wanted for f in case.facts)] += 1
    assert min(counts) >= 1
    assert max(counts) <= 4


def test_the_file_says_that_the_patients_are_invented():
    raw = json.loads(CASES.read_text(encoding="utf-8"))

    assert "Invented patients" in raw["note"]
