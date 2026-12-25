"""State machine, pass rule, guess probabilities, selection order and determinism."""

import itertools
import os
import random
import re
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path
from random import Random
from zoneinfo import ZoneInfo

import pytest

from app.domain import answers, receiver_check as rc
from app.domain.types import FactView, HandoffView, TaskView
from experiments.benchmark.adapter import view_of
from experiments.benchmark.generator import make_clean

from .rich import RICH

ROOT = Path(__file__).resolve().parents[2]


def sample(severity="UNSTABLE", priority="HIGH"):
    return HandoffView(
        id="h1", summary="Synthetic: admitted with pneumonia.", priority=priority,
        illness_severity=severity, allergy_status="HAS_ALLERGIES",
        follow_up_deadline=datetime(2026, 12, 25, 14, 0),
        facts=(
            FactView("a1", "ALLERGY", {"substance": "Penicillin", "reaction": "Rash"}),
            FactView("m1", "MEDICATION", {"drug": "Metformin", "action": "HOLD", "dose": "500 mg",
                                          "route": "oral", "frequency": "twice daily"}),
            FactView("m2", "MEDICATION", {"drug": "Furosemide", "action": "START",
                                          "dose": "40 mg", "route": "IV", "frequency": "OD"}),
            FactView("c1", "CONTINGENCY", {"condition": "lactate keeps rising",
                                           "action": "bleep the night consultant"}),
        ),
        tasks=(TaskView(id="t1", title="Repeat urea and electrolytes", item_type="LAB_TEST",
                        due_date=datetime(2026, 12, 25, 6, 0), owner_label="dr.a@example.test"),),
        staff_labels=("dr.b@example.test", "nurse.c@example.test", "nurse.d@example.test"))


def bare():
    return HandoffView(id="h2", summary="")


def entry(question, right):
    return rc.right_entry(question) if right else rc.wrong_entry(question)


def exact(question):
    return question.answer_type in ("NAME", "DOSE", "TIME") and question.field != "reason"


def every(planned):
    return [q for p in planned for q in (p, p.follow_up) if q]


def run(state, first, follow):
    """first: right/wrong per planned question; follow: right/wrong for any follow-up."""
    plan = [q.id for q in state.questions]
    while (q := rc.next_question(state)) is not None:
        right = follow if q.is_follow_up else first[plan.index(q.id)]
        state, _ = rc.answer(state, q.id, entry(q, right))
    return state


VIEWS = {2: sample("STABLE"), 3: sample("WATCHER"), 4: sample("UNSTABLE")}


@pytest.mark.parametrize("view,expected", [
    (sample("STABLE"), 2), (sample("WATCHER"), 3), (sample("UNSTABLE"), 4),
    (sample("STABLE", "CRITICAL"), 4), (sample(None, "LOW"), 2)])
def test_budget(view, expected):
    assert rc.budget(view) == expected
    assert len(rc.build_check(view, random.Random(1))) == expected


def test_zero_questions_is_impossible():
    assert [f.kind for f in rc.askable_facts(bare())] == [
        "ILLNESS_SEVERITY", "ALLERGY_STATUS", "DEADLINE"]
    for seed in range(50):
        planned = rc.build_check(bare(), random.Random(seed))
        # a deadline has no second field, so it alone goes without a follow-up
        assert len(planned) == 2 and all(q.follow_up or q.kind == "DEADLINE" for q in planned)


def test_two_exact_questions_then_one_of_each_high_risk_kind():
    seen = set()
    for seed in range(60):
        planned = rc.build_check(sample(), random.Random(seed))
        assert all(exact(q) and q.kind in ("ALLERGY", "MEDICATION") for q in planned[:2])
        kinds = [q.kind for q in planned]
        assert "CONTINGENCY" in kinds
        # of the other two, never a second of a kind while another kind is waiting
        assert kinds.count("CONTINGENCY") == 1 and {"ALLERGY", "PENDING_TEST"} & set(kinds)
        seen |= set(kinds)
    assert seen == set(rc.HIGH_RISK_KINDS)


def test_a_repeated_answer_in_a_source_line_does_not_drop_a_high_risk_fact():
    view = HandoffView(
        id="h3", summary="x", illness_severity="STABLE", allergy_status="NONE_KNOWN",
        facts=(FactView("c1", "CONTINGENCY", {"condition": "Zorblax is refused",
                                              "action": "ring pharmacy"}),
               FactView("m1", "MEDICATION", {"drug": "Zorblax", "action": "START"})))
    for seed in range(60):
        planned = rc.build_check(view, random.Random(seed))
        assert {q.kind for q in planned} == {"CONTINGENCY", "MEDICATION"}


def asked(view, field, seeds=300, history=()):
    for seed in range(seeds):
        for p in rc.build_check(view, random.Random(seed), history):
            for q in (p, p.follow_up):
                if q and q.field == field:
                    yield q


def one_fact(kind, **payload):
    return HandoffView(id="h4", summary="x", facts=(FactView("f1", kind, payload),))


def test_allergen_options_mix_drugs_and_other_things():
    from app.domain import check_pools as pools
    for substance in ("Blue surgical skin marker ink", "Synthetic zorblax coating on gloves"):
        wrong = {o.text for q in asked(one_fact("ALLERGY", substance=substance), "substance")
                 for o in q.options[:4]}
        assert wrong & set(pools.NON_DRUG_ALLERGENS) and wrong & set(pools.DRUGS)


def test_severe_can_be_the_answer():
    view = one_fact("ALLERGY", substance="Penicillin", severity="SEVERE")
    assert any(q.correct_text == "Severe" for q in asked(view, "severity"))


def test_the_right_value_is_evenly_spread_over_the_ranks():
    view = one_fact("CONTINGENCY", condition="SBP < 90", action="ring")
    ranks = [0, 0, 0, 0]
    for q in asked(view, "condition", seeds=800):
        ordered = sorted((o.text for o in q.options[:4]), key=lambda t: float(t.split()[-1]))
        ranks[ordered.index(q.correct_text)] += 1
    assert min(ranks) > sum(ranks) / 6, ranks


@pytest.mark.parametrize("field,view", [
    ("due", HandoffView(id="h", summary="x", follow_up_deadline=datetime(2026, 12, 25, 14))),
    ("dose", one_fact("MEDICATION", drug="Zorblax", action="START", dose="40 mg")),
    ("drug", one_fact("MEDICATION", drug="Zorblax", action="START")),
])
def test_a_typed_question_offers_nothing_to_choose_from(field, view):
    for q in asked(view, field, seeds=40):
        assert q.options == () and q.correct_option_id is None
        assert not rc.contains(q.prompt, q.correct_text)


@pytest.mark.parametrize("field,payload,never", [
    ("frequency", {"frequency": "TDS"}, {"q8h"}),
    ("frequency", {"frequency": "every 6 hours"}, {"four times daily"}),
    ("frequency", {"frequency": "nocte"}, {"once daily"}),
])
def test_overlapping_frequencies_are_never_offered(field, payload, never):
    view = one_fact("MEDICATION", drug="Zorblax", action="START", **payload)
    seen = {o.text for q in asked(view, field) for o in q.options[:4]}
    assert seen and not seen & never


@pytest.mark.parametrize("kind,field,payload,never", [
    ("ALLERGY", "substance", {"substance": "Strong opiates given after surgery"},
     {"Morphine", "Codeine", "Tramadol"}),
    ("ALLERGY", "substance", {"substance": "Penicillins and related broad spectrum antibiotic agents"},
     {"Amoxicillin", "Penicillin"}),
    ("ALLERGY", "reaction", {"substance": "Zorblax", "reaction": "N&V"}, {"Vomiting", "Nausea"}),
    ("ALLERGY", "reaction", {"substance": "Zorblax", "reaction": "Itch"}, {"Itching"}),
    ("CONTINGENCY", "condition", {"condition": "melaena", "action": "ring"},
     {"black stools appear"}),
    ("CONTINGENCY", "condition", {"condition": "fits", "action": "ring"}, {"a seizure occurs"}),
    ("MEDICATION", "drug", {"drug": "Eliquis brand blood thinning agent", "action": "START"},
     {"Apixaban"}),
])
def test_another_name_for_the_answer_is_never_offered(kind, field, payload, never):
    # asked of the builder: a field whose own wording stands out is seldom planned
    view = one_fact(kind, **payload)
    fact = next(f for f in rc.askable_facts(view) if f.ref == "facts[f1]")
    drafts = [rc._build(view, fact, field, random.Random(seed), rc._blob(view))
              for seed in range(100)]
    seen = {o.text for q in drafts if q for o in q.options[:4]}
    assert seen and not seen & never


@pytest.mark.parametrize("condition,allowed", [
    ("temperature goes above 38 degrees", set(range(35, 42))),
    ("urine below 250 ml", set(range(100, 401, 50))),
    ("SBP < 90", set(range(60, 121, 10))),
    ("GCS below 13", set(range(10, 16))),
])
def test_other_thresholds_are_as_plausible_as_the_written_one(condition, allowed):
    view = one_fact("CONTINGENCY", condition=condition, action="ring")
    for q in asked(view, "condition", seeds=100):
        values = {int(x) for o in q.options[:4] for x in o.text.split() if x.isdigit()}
        assert len(values) == 4 and values <= allowed, values


@pytest.mark.parametrize("action", ["transfuse 1 unit", "call 2222"])
def test_a_single_unit_or_a_phone_number_is_not_varied(action):
    for q in asked(one_fact("CONTINGENCY", condition="melaena", action=action), "action", seeds=60):
        word = action.split()[0]
        assert sum(bool(re.match(word + r" \d", o.text)) for o in q.options[:4]) == 1, q.options


def test_a_full_stop_does_not_mark_the_answer():
    view = one_fact("CONTINGENCY", condition="Breathing gets worse.", action="ring")
    for q in asked(view, "condition", seeds=60):
        assert not any(o.text.endswith(".") for o in q.options[:4])


def test_a_stopped_drug_is_not_asked_about_as_to_be_given():
    view = one_fact("MEDICATION", drug="Warfarin", action="STOP", route="oral", frequency="OD")
    for field in ("route", "frequency"):
        prompts = [q.prompt for q in asked(view, field)]
        assert prompts and not any("to be given" in p for p in prompts)


def test_next_check_prefers_unasked_facts_and_fields():
    """Except that medicines and allergies keep their places among the exact questions."""
    view = sample("STABLE")
    for seed in range(40):
        first = rc.start(view, random.Random(seed))
        history = [(q.fact_ref, q.field) for q in first.questions]
        second = rc.start(view, random.Random(seed + 1000), history)
        again = {q.fact_ref for q in second.questions} & {ref for ref, _ in history}
        assert all(ref.startswith("facts[") for ref in again)
        repeated = {(q.fact_ref, q.field) for q in second.questions} & set(history)
        assert repeated <= {("facts[a1]", "substance")}  # an allergy has one exact field


def test_every_kind_but_the_deadline_asks_two_fields():
    seen = {}
    for seed in range(200):
        for view in (sample(), bare()):
            for p in rc.build_check(view, random.Random(seed)):
                for q in (p, p.follow_up):
                    if q:
                        seen.setdefault(q.kind, set()).add(q.field)
            # allergy status comes last, so it shows once severity and deadline were asked
            for p in rc.build_check(view, random.Random(seed),
                                    [("illness_severity", "priority"),
                                     ("follow_up_deadline", "due")]):
                for q in (p, p.follow_up):
                    if q:
                        seen.setdefault(q.kind, set()).add(q.field)
    assert set(seen) == set(rc.HIGH_RISK_KINDS + rc.ALWAYS_KINDS)
    assert seen.pop("DEADLINE") == {"due"}
    assert all(len(fields) >= 2 for fields in seen.values()), seen


@pytest.mark.parametrize("asked", [2, 3, 4])
@pytest.mark.parametrize("follow", [True, False])
def test_pass_rule_exact(asked, follow):
    state = rc.start(VIEWS[asked], random.Random(5))
    assert len(state.questions) == asked
    for first in itertools.product([True, False], repeat=asked):
        outcome = rc.result(run(state, first, follow))
        wrong = first.count(False)
        assert outcome.passed == (wrong == 0)
        assert (outcome.asked, outcome.first_correct) == (asked, asked - wrong)


def choices_only(severity):
    """Nothing to type: two contingencies, no deadline."""
    return HandoffView(
        id="h6", summary="x", priority="LOW", illness_severity=severity,
        allergy_status="NONE_KNOWN",
        facts=(FactView("c1", "CONTINGENCY", {"condition": "lactate keeps rising",
                                              "action": "bleep the night consultant"}),
               FactView("c2", "CONTINGENCY", {"condition": "the drain stops",
                                              "action": "ring theatre"})))


@pytest.mark.parametrize("severity,asked,probability", [
    ("STABLE", 2, Fraction(1, 16)), ("WATCHER", 3, Fraction(1, 64)),
    ("UNSTABLE", 4, Fraction(1, 256))])
def test_guess_probability_by_enumeration(severity, asked, probability):
    start = rc.start(choices_only(severity), random.Random(11))
    assert len(start.questions) == asked
    passed = total = 0
    for picks in itertools.product(range(4), repeat=asked):
        state = start
        choices = dict(zip((q.id for q in start.questions), picks))
        while (q := rc.next_question(state)) is not None:
            pick = q.options[choices.get(q.id, 0)].id
            state, _ = rc.answer(state, q.id, rc.Entry(option_id=pick))
        passed += rc.result(state).passed
        total += 1
    assert total == 4 ** asked
    assert Fraction(passed, total) == probability


def test_wrong_answer_shows_line_then_follow_up_once():
    state = rc.start(sample(), random.Random(3))
    q = rc.next_question(state)
    state, outcome = rc.answer(state, q.id, rc.wrong_entry(q))  # "I am not sure"
    assert not outcome.correct and outcome.source_line == q.source_line
    follow = rc.next_question(state)
    assert follow.is_follow_up and follow.fact_ref == q.fact_ref and follow.field != q.field
    assert rc.result(state) is None
    state, _ = rc.answer(state, follow.id, rc.wrong_entry(follow))
    assert rc.next_question(state).id == state.questions[1].id
    q2 = rc.next_question(state)
    state, outcome = rc.answer(state, q2.id, rc.right_entry(q2))
    assert outcome == rc.AnswerOutcome(True, None)
    q3 = rc.next_question(state)
    assert not q3.is_follow_up
    assert rc.history_of(state) == (
        (q.fact_ref, q.field), (q2.fact_ref, q2.field), (q3.fact_ref, q3.field),
        (q.fact_ref, follow.field))


def test_a_question_shown_but_not_answered_counts_as_asked():
    view = sample("STABLE")
    for seed in range(40):
        state = rc.start(view, random.Random(seed))
        shown = rc.next_question(state)  # then the receiver reopens to read
        history = rc.history_of(state)
        assert history == ((shown.fact_ref, shown.field),)
        again = rc.start(view, random.Random(seed + 1000), history)
        assert shown.fact_ref not in {q.fact_ref for q in again.questions}


@pytest.mark.parametrize("view", RICH)
def test_pools_do_not_run_out_on_a_long_handoff(view):
    for seed in range(50):
        planned = rc.build_check(view, random.Random(seed))
        assert len(planned) == 4 and sum(map(exact, planned)) >= 2
        assert "CONTINGENCY" in [q.kind for q in planned]
    asked = {(q.fact_ref, q.field) for seed in range(300)
             for p in rc.build_check(view, random.Random(seed))
             for q in (p, p.follow_up) if q}
    for contingency in (f for f in view.facts if f.kind == "CONTINGENCY"):
        ref = f"facts[{contingency.id}]"
        assert {(ref, "condition"), (ref, "action")} <= asked


@pytest.mark.parametrize("dose,amount,unit", [
    ("1 tablet", "1", "tablets"), ("2 tablets", "2", "tablets"), ("1 unit", "1", "units"),
    ("10 units", "10", "units"), ("2 puffs", "2", "puffs"), ("1,000 mg", "1", "g")])
def test_a_dose_is_typed_and_its_unit_may_be_written_either_way(dose, amount, unit):
    view = one_fact("MEDICATION", drug="Zorblax", action="START", dose=dose)
    q = next(asked(view, "dose", history=[("facts[f1]", "drug")]))
    state = rc.CheckState((q,))
    for given in (rc.right_entry(q), rc.Entry(amount=amount, unit=unit)):
        assert rc.answer(state, q.id, given)[1].correct, given
    assert not rc.answer(state, q.id, rc.Entry(amount=amount + "0", unit=unit))[1].correct


def test_rejected_answers():
    state = rc.start(sample(), random.Random(3))
    q, later = state.questions[0], state.questions[1]
    for bad_question, bad_entry, code in (
            (later.id, rc.right_entry(later), "NOT_CURRENT_QUESTION"),
            (q.id, rc.Entry(option_id="nope"), "WRONG_ANSWER_FORM")):
        with pytest.raises(rc.CheckError) as error:
            rc.answer(state, bad_question, bad_entry)
        assert error.value.code == code
    after, _ = rc.answer(state, q.id, rc.right_entry(q))
    with pytest.raises(rc.CheckError):
        rc.answer(after, q.id, rc.right_entry(q))
    assert state.questions[0].entry is None  # immutable


def test_stored_records_rebuild_the_state_at_every_step():
    state = rc.start(sample(), random.Random(9))
    while True:
        assert rc.restore(rc.records(state)) == state
        q = rc.next_question(state)
        if q is None:
            break
        state, _ = rc.answer(state, q.id, rc.wrong_entry(q))
    assert rc.result(state) == rc.Result(False, 4, 0)


def test_source_line_wording():
    view = sample()
    assert rc.source_line(view, "facts[m1]") == (
        "Medication: Hold Metformin, 500 mg, oral, twice daily")
    assert rc.source_line(view, "facts[a1]") == "Allergy: Penicillin; reaction: Rash"
    assert rc.source_line(view, "items[t1]") == (
        "Pending test: Repeat urea and electrolytes; due: 25 Dec 2026, 06:00 UTC; "
        "owner: dr.a@example.test")
    assert rc.source_line(view, "follow_up_deadline") == (
        "Follow-up deadline: 25 Dec 2026, 14:00 UTC")


_DUMP = """
import random
import re
from app.domain import receiver_check as rc
from tests.check.test_rules import sample
print([rc.build_check(sample(), random.Random(20261224), [("facts[m1]", "dose")])])
"""


def test_fixed_seed_is_identical_across_processes():
    def dump(hash_seed):
        env = dict(os.environ, PYTHONHASHSEED=hash_seed)
        return subprocess.run([sys.executable, "-c", _DUMP], cwd=ROOT, env=env,
                              capture_output=True, text=True, check=True).stdout

    first = dump("1")
    assert "Question(" in first
    assert first == dump("2") == dump("31337")


# ---------------------------------------------------------------- earlier checks on this content

def _shown_view():
    return sample()


def _asked(view, shown, seed):
    return rc.build_check(view, Random(seed), shown=shown)


@pytest.mark.parametrize("seed", range(20))
def test_what_earlier_checks_showed_is_not_asked_while_something_else_can_be(seed):
    view = _shown_view()
    shown = "What dose of Ceftriaxone is written? | In the contingency plan, what should be done " \
            "if \"temperature above 38.5 C\"?"
    for question in _asked(view, shown, seed):
        for text in [a.text for a in question.accepted] or [question.correct_text]:
            assert not rc.contains(shown, text)


@pytest.mark.parametrize("seed", range(20))
def test_a_handoff_shown_in_full_can_still_be_checked(seed):
    view = _shown_view()
    everything = " | ".join(q.correct_text for s in range(60) for planned in
                            [rc.build_check(view, Random(s))]
                            for q in (*planned, *(p.follow_up for p in planned if p.follow_up)))
    assert len(_asked(view, everything, seed)) == rc.budget(view)


# ---------------------------------------------------------------- a sender's own wording

def _own_wording():
    """A drug, an allergen and a contingency that no pool holds."""
    return HandoffView(
        id="own", summary="Synthetic.", priority="HIGH", illness_severity="UNSTABLE",
        allergy_status="HAS_ALLERGIES", follow_up_deadline=datetime(2026, 12, 25, 14, 0),
        facts=(
            FactView("m", "MEDICATION", {"drug": "Dalteparin", "action": "START",
                                         "dose": "40 mg", "frequency": "twice daily"}),
            FactView("a", "ALLERGY", {"substance": "Hair dye", "reaction": "scalp burning",
                                      "severity": "MILD"}),
            FactView("c", "CONTINGENCY", {"condition": "the cast feels tight",
                                          "action": "split the cast and elevate"}),
        ))


def test_own_wording_is_typed_and_cannot_stand_out():
    view = _own_wording()
    for seed in range(100):
        fields = {q.fact_ref: (q.field, q.answer_type)
                  for q in rc.build_check(view, Random(seed))}
        assert fields["facts[a]"] == ("substance", "NAME")
        assert fields["facts[m]"][1] == "NAME"
        # both its fields stand out: the plan is still asked about
        assert fields["facts[c]"][0] in ("condition", "action")


def test_a_field_whose_own_wording_stands_out_is_asked_only_as_a_last_resort():
    view = one_fact("ALLERGY", substance="Dye used to colour the hair",
                    reaction="scalp burning", severity="MILD")
    for seed in range(100):
        fields = {q.fact_ref: q.field for q in rc.build_check(view, Random(seed))}
        assert fields["facts[f1]"] == "severity"


def test_a_pool_drug_is_still_asked_by_name():
    view = replace(_own_wording(), facts=(
        FactView("m", "MEDICATION", {"drug": "Warfarin", "action": "START", "dose": "5 mg"}),
        FactView("c", "CONTINGENCY", {"condition": "the cast feels tight",
                                      "action": "split the cast and elevate"})))
    asked = {q.field for seed in range(100) for q in rc.build_check(view, Random(seed))
             if q.fact_ref == "facts[m]"}
    assert "drug" in asked


@pytest.mark.parametrize("owner,active,asked", [
    ("r", True, False), ("s", True, True), ("s", False, False), (None, True, False)])
def test_only_another_active_owner_is_asked_for(owner, active, asked):
    view = replace(sample(), receiver_id="r")
    view = replace(view, tasks=(replace(view.tasks[0], owner_id=owner, owner_active=active),))
    fields = set()
    for seed in range(200):
        for q in rc.build_check(view, random.Random(seed)):
            fields |= {(p.kind, p.field) for p in (q, q.follow_up) if p}
    assert (("PENDING_TEST", "owner") in fields) is asked
    assert ("PENDING_TEST", "due_date") in fields


# ---------------------------------------------------------------- several true answers

def meds(*drugs, reasons=(), severity="STABLE", **extra):
    """Medicines to be started, and nothing else to type unless asked for."""
    reasons = reasons or ("",) * len(drugs)
    return HandoffView(
        id="two", summary="x", priority="LOW", illness_severity=severity,
        allergy_status="NONE_KNOWN", facts=tuple(
            FactView(f"m{i}", "MEDICATION",
                     {"drug": drug, "action": "START", **({"reason": why} if why else {})})
            for i, (drug, why) in enumerate(zip(drugs, reasons))), **extra)


FIRST = "Which medication is to be started?"
ANOTHER = "Name another medication that is to be started."


def two_names(*drugs, seed=1):
    state = rc.start(meds(*drugs), random.Random(seed))
    assert [q.prompt for q in state.questions] == [FIRST, ANOTHER]
    return state


def say(state, text):
    q = rc.next_question(state)
    return rc.answer(state, q.id, rc.Entry(text=text))


@pytest.mark.parametrize("first,second", [
    ("Zorblax", "Vexamab"), ("Vexamab", "Zorblax")])
def test_either_name_answers_the_first_and_the_other_the_second(first, second):
    state, outcome = say(two_names("Zorblax", "Vexamab"), first)
    assert outcome.correct
    after, outcome = say(state, second)
    assert outcome.correct and rc.result(after).passed
    again, outcome = say(state, first)  # the same name twice
    assert not outcome.correct and second in outcome.source_line
    assert rc.restore(rc.records(again)) == again


def test_after_a_miss_the_line_shown_no_longer_counts():
    state = two_names("Zorblax", "Vexamab")
    q = rc.next_question(state)
    state, outcome = say(state, "Warfarin")
    assert outcome.source_line == q.source_line
    follow = rc.next_question(state)
    if follow.is_follow_up:
        state, _ = rc.answer(state, follow.id, rc.wrong_entry(follow))
    shown, other = (a.text for a in q.accepted)
    assert not say(state, shown)[1].correct
    assert say(state, other)[1].correct
    assert other in rc.right_entry(rc.next_question(state)).text


def test_two_names_of_one_thing_are_not_two_names():
    for seed in range(40):
        prompts = [q.prompt for q in rc.build_check(
            meds("Furosemide", "Frusemide"), random.Random(seed))]
        assert not any(p.startswith("Name another") for p in prompts)


@pytest.mark.parametrize("kind,key,plain,another", [
    ("ALLERGY", "substance", "What is this patient recorded as allergic to?",
     "Name another allergy recorded for this patient."),
    ("LAB_TEST", "title", "Which test is still pending?",
     "Name another test that is still pending.")])
def test_a_second_allergy_or_test_is_asked_for_as_another(kind, key, plain, another):
    names = ("Latex", "Penicillin") if kind == "ALLERGY" else ("Serum ferritin", "CT head")
    if kind == "ALLERGY":
        view = replace(meds(), allergy_status="HAS_ALLERGIES", facts=tuple(
            FactView(f"a{i}", kind, {key: name}) for i, name in enumerate(names)))
    else:
        view = replace(meds(), tasks=tuple(
            TaskView(id=f"t{i}", title=name, item_type=kind) for i, name in enumerate(names)))
    state = rc.start(view, random.Random(2))
    assert [q.prompt for q in state.questions] == [plain, another]
    state, outcome = say(state, names[1])
    assert outcome.correct and say(state, names[0])[1].correct


def test_a_medicine_is_asked_by_reason_only_if_the_reason_names_none():
    def reason(why):
        view = meds("Zorblax", "Vexamab", reasons=(why, "Vexamab is short"))
        fact = next(f for f in rc.askable_facts(view) if f.ref == "facts[m0]")
        return rc._build(view, fact, "reason", random.Random(1), "")

    q = reason("clot prevention")
    assert q.prompt == 'Which medication is to be started because of "clot prevention"?'
    assert (q.answer_type, q.correct_text) == ("NAME", "Zorblax")
    assert reason("Zorblax level low") is None and reason("instead of vexamab") is None


FLUID = "sodium chloride 0.9% with potassium chloride 20 mmol"  # too long to be typed


@pytest.mark.parametrize("facts", [
    (("MEDICATION", {"drug": "Aspirin", "action": "START", "dose": "75 mg", "reason": "clots"}),
     ("MEDICATION", {"drug": FLUID, "action": "START", "dose": "1 g", "reason": "clots"})),
    (("ALLERGY", {"substance": "Penicillin", "reaction": "Rash"}),
     ("ALLERGY", {"substance": "Any plaster with zinc oxide glue on it", "reaction": "Rash"})),
])
def test_a_name_is_not_asked_for_if_another_true_one_cannot_be_typed(facts):
    view = replace(sample("STABLE"), tasks=(), facts=tuple(
        FactView(f"f{i}", kind, payload) for i, (kind, payload) in enumerate(facts)))
    for seed in range(40):
        for question in every(rc.build_check(view, Random(seed))):
            assert question.answer_type != "NAME", question.prompt


def test_the_reason_is_asked_where_the_plain_form_will_not_do():
    """Both plain forms are used up, and there is a third medicine."""
    view = meds("Zorblax", "Vexamab", "Quorin", severity="UNSTABLE",
                reasons=("", "", "clot prevention"))
    prompts = set()
    for seed in range(60):
        planned = rc.build_check(view, random.Random(seed))
        prompts |= {q.prompt for q in planned}
    assert 'Which medication is to be started because of "clot prevention"?' in prompts


def test_a_line_that_names_a_drug_comes_after_the_question_for_it():
    view = replace(meds("Zorblax", severity="WATCHER"), facts=meds("Zorblax").facts + (
        FactView("c", "CONTINGENCY", {"condition": "rash appears", "action": "stop Zorblax"}),))
    for seed in range(60):
        planned = rc.build_check(view, random.Random(seed))
        assert planned[0].prompt == FIRST


@pytest.mark.parametrize("dose,line", [("500 mg", "give 0.5 g again"),
                                       ("0.5 g", "give 500 mg again")])
def test_the_same_dose_in_another_unit_is_known_as_shown(monkeypatch, dose, line):
    # one more question would have nothing else to ask here
    monkeypatch.setattr(rc, "EXTRA_WHEN_SHORT", 0)
    view = one_fact("MEDICATION", drug="Zorblax", action="START", dose=dose)
    named = [("facts[f1]", "drug")]  # so that the dose would be asked

    def types(shown):
        return {q.answer_type for seed in range(40) for q in
                rc.build_check(view, random.Random(seed), named, shown=shown)}

    assert "DOSE" in types("") and "DOSE" not in types(line)


def test_a_time_within_the_tolerance_is_known_as_shown():
    view = meds("Zorblax", "Vexamab", severity="WATCHER",
                follow_up_deadline=datetime(2026, 12, 25, 14, 20))

    def times(shown):
        return [q for seed in range(40)
                for q in rc.build_check(view, random.Random(seed), shown=shown)
                if q.answer_type == "TIME"]

    assert times("25 Dec 2026, 09:00 UTC")
    assert not times("25 Dec 2026, 14:00 UTC")


def test_a_shown_line_is_known_in_the_zone_of_a_later_check():
    view = meds("Zorblax", "Vexamab", severity="UNSTABLE", tasks=(TaskView(
        id="t", title="CT head", item_type="LAB_TEST", due_date=datetime(2026, 12, 25, 14)),))
    q = next(q for seed in range(40)
             for q in rc.build_check(view, random.Random(seed)) if q.answer_type == "TIME")
    missed = replace(q, entry=rc.Entry(not_sure=True), is_correct=False)
    zone = ZoneInfo("Asia/Kolkata")
    assert "19:30 UTC+05:30" in rc.shown_text([missed], view, zone)


# ---------------------------------------------------------------- entries

def typed(answer_type):
    """A check state holding one question of this type."""
    view = replace(meds("Zorblax"), follow_up_deadline=datetime(2026, 12, 25, 14), tasks=(
        TaskView(id="t", title="CT head", item_type="LAB_TEST", owner_id="s",
                 owner_label="Sam"),),
        facts=(FactView("m", "MEDICATION",
                        {"drug": "Zorblax", "action": "START", "dose": "5 mg"}),),
        illness_severity="UNSTABLE")
    history = [("facts[m]", "drug")] if answer_type == "DOSE" else []
    for seed in range(200):
        for q in every(rc.build_check(view, random.Random(seed), history)):
            if q.answer_type == answer_type:
                return rc.CheckState((replace(q, follow_up=None),)), q
    raise AssertionError(answer_type)


@pytest.mark.parametrize("answer_type,given,code", [
    ("CHOICE", {"not_sure": True}, "WRONG_ANSWER_FORM"),
    ("CHOICE", {"option_id": "nope"}, "UNKNOWN_OPTION"),
    ("NAME", {}, "WRONG_ANSWER_FORM"),
    ("NAME", {"option_id": "x"}, "WRONG_ANSWER_FORM"),
    ("NAME", {"text": "Zorblax", "not_sure": True}, "WRONG_ANSWER_FORM"),
    ("DOSE", {"amount": "5"}, "WRONG_ANSWER_FORM"),
    ("DOSE", {"amount": "five", "unit": "mg"}, "UNREADABLE_AMOUNT"),
    ("DOSE", {"amount": "5", "unit": "MG"}, "UNKNOWN_OPTION"),
    ("TIME", {"local_time": "2026-12-25"}, "UNKNOWN_OPTION"),
    ("TIME", {"local_time": "2026-12-25T14:00+00:00"}, "UNKNOWN_OPTION"),
    ("TIME", {"local_time": "2026-12-25T14:00", "text": "x"}, "WRONG_ANSWER_FORM"),
    ("PERSON", {"text": "Sam"}, "WRONG_ANSWER_FORM"),
])
def test_an_entry_that_cannot_be_marked_is_refused(answer_type, given, code):
    state, q = typed(answer_type)
    with pytest.raises(rc.CheckError) as error:
        rc.answer(state, q.id, rc.Entry(**given))
    assert error.value.code == code


def test_a_time_and_a_person_are_marked():
    state, q = typed("TIME")
    assert rc.answer(state, q.id, rc.Entry(local_time="2026-12-25T14:30"))[1].correct
    assert not rc.answer(state, q.id, rc.Entry(local_time="2026-12-25T14:31"))[1].correct
    zone = ZoneInfo("Asia/Kolkata")
    local = rc.right_entry(q, zone)
    assert local.local_time == datetime(2026, 12, 25, 19, 30)
    assert rc.answer(state, q.id, local, zone)[1].correct
    assert not rc.answer(state, q.id, rc.right_entry(q), zone)[1].correct
    state, q = typed("PERSON")
    assert rc.answer(state, q.id, rc.Entry(user_id="s"))[1].correct
    assert not rc.answer(state, q.id, rc.Entry(user_id="Sam"))[1].correct


# ---------------------------------------------------------------- short handoffs

@pytest.mark.parametrize("extra", [0, 1])
def test_a_short_handoff_gets_one_more_exact_question_when_switched_on(monkeypatch, extra):
    monkeypatch.setattr(rc, "EXTRA_WHEN_SHORT", extra)
    short = meds("Zorblax", follow_up_deadline=datetime(2026, 12, 25, 14))
    dosed = replace(short, facts=(FactView(
        "m", "MEDICATION", {"drug": "Zorblax", "action": "START", "dose": "5 mg"}),))
    for seed in range(40):
        # the deadline is taken, so the further question is the dose after the name
        state = rc.start(dosed, random.Random(seed))
        fields = [q.field for q in state.questions]
        assert len(fields) == 2 + extra
        if extra:
            assert fields.index("drug") < fields.index("dose")
            assert not state.questions[fields.index("dose")].follow_up
            assert rc.restore(rc.records(state)) == state
        assert len(run(state, [True] * len(fields), True).questions) == rc.budget(dosed) + extra
        assert len(rc.build_check(sample("STABLE"), random.Random(seed))) == 2


def test_a_fact_not_asked_yet_comes_before_another_field(monkeypatch):
    monkeypatch.setattr(rc, "EXTRA_WHEN_SHORT", 1)
    view = meds("Zorblax", follow_up_deadline=datetime(2026, 12, 25, 14), tasks=(TaskView(
        id="t", title="CT head", item_type="LAB_TEST"),))
    for seed in range(40):
        planned = rc.build_check(view, random.Random(seed))
        assert len(planned) == 3 and len({q.fact_ref for q in planned}) == 3


# ---------------------------------------------------------------- the benchmark's handoffs

def exact_facts(view):
    """How many facts of a handoff allow an exact question, going by what is written."""
    def name(field, text):
        return answers.askable_name(field, text or "")

    found = sum(
        name(answers.ALLERGY, f.payload.get("substance")) if f.kind == "ALLERGY"
        else name(answers.MEDICATION, f.payload.get("drug"))
        or answers.askable_dose(f.payload.get("dose")) if f.kind == "MEDICATION"
        else False for f in view.facts)
    found += sum(t.item_type == "LAB_TEST" and not t.done
                 and (name(answers.TEST, t.title) or t.due_date is not None) for t in view.tasks)
    return found + (view.follow_up_deadline is not None)


def test_a_single_exact_question_does_not_hold_its_own_answer():
    """The drug is written with its strength, so the dose question would name the dose."""
    view = one_fact("MEDICATION", drug="Enoxaparin 40 mg", action="START", dose="40 mg")
    for seed in range(40):
        for q in rc.build_check(view, Random(seed), [("facts[f1]", "drug")]):
            assert q.answer_type != "DOSE", q.prompt


def words(text):
    """This file's own comparison, not the module's."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.casefold())
    return " " + " ".join(re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", text)) + " "


def answers_by(text, question, zone):
    """Whether somebody who has read ``text`` can enter a right answer."""
    if question.answer_type == "TIME":
        near = (question.due + timedelta(minutes=m) for m in range(-30, 31))
        return any(words(rc.format_datetime(t, zone)) in words(text) for t in near)
    if question.answer_type == "DOSE":
        written = re.findall(r"([\d.,]*\d)\s*([^\W\d_]+)", text)
        return any(answers.same_dose(question.correct_text, amount, unit)
                   for amount, unit in written)
    return any(words(t) in words(text)
               for t in [a.text for a in question.accepted] or [question.correct_text])


def leaks(planned, zone):
    """(what was read, the later question it answers)"""
    found = []
    for i, later in enumerate(planned):
        for earlier in (None, *planned[:i]):
            if earlier is None:  # its own prompt
                if answers_by(later.prompt, later, zone):
                    found.append((later.prompt, later.prompt))
                continue
            # two times half an hour apart give each other away, in either order
            if (earlier.answer_type == later.answer_type == "TIME"
                    and abs(earlier.due - later.due) <= timedelta(minutes=30)):
                continue
            # the one more question of a short handoff: its line comes only after a miss on
            # the first one about this fact, and then the check has failed already
            if later.fact_ref == earlier.fact_ref and later is planned[-1] and exact(earlier):
                assert not answers_by(earlier.prompt, later, zone)
                continue
            another = later.prompt.startswith("Name another") and earlier.answer_type == "NAME"
            lines = [a.source_line for a in earlier.accepted] \
                if earlier.prompt.startswith("Name another") else [earlier.source_line]
            for text in [earlier.prompt] + lines:
                # a name already shown no longer counts, if another one is left
                if answers_by(text, later, zone) and not (
                        another and text != earlier.prompt
                        and any(words(a.text) not in words(text) for a in later.accepted)):
                    found.append((text, later.prompt))
    return found


@pytest.mark.parametrize("zone", [timezone.utc, ZoneInfo("Asia/Kolkata")])
def test_later_checks_keep_every_rule(zone):
    """Four checks in a row on each handoff, with misses, passed on as the service does."""
    for seed in range(100):
        view = view_of(make_clean(Random(f"{seed}:typed-rules"), short=seed % 2 == 0)[0])
        rng, history, seen = Random(seed), [], []
        for number in range(4):
            state = rc.start(view, rng, history, shown=rc.shown_text(seen, view, zone),
                             zone=zone)
            planned = state.questions
            if exact_facts(view) >= 2:
                assert sum(map(exact, planned)) >= 2, (seed, number)
            lead = [q.kind in ("MEDICATION", "ALLERGY") for q in planned]
            # later, two exact questions not yet answered on screen may leave no place, and
            # the one more question of a short handoff comes last
            if number == 0 or any(lead[:rc.budget(view)]):
                assert lead[0], (seed, number)
            assert not leaks(planned, zone), (seed, number)
            while (q := rc.next_question(state)) is not None:
                right = rng.random() < 0.6
                entry = rc.right_entry(q, zone) if right else rc.wrong_entry(q)
                state, outcome = rc.answer(state, q.id, entry, zone)
                assert outcome.correct == right, (seed, number, q)
                if q.answer_type == "TIME" and zone is not timezone.utc:
                    assert "UTC+05:30" in q.source_line
            history += rc.history_of(state)
            seen += [q for q in rc.records(state) if q.answered]


def test_the_benchmark_handoffs_are_asked_as_registered():
    for seed in range(100):
        view = view_of(make_clean(Random(f"{seed}:typed-rules"), short=seed % 2 == 0)[0])
        state = rc.start(view, Random(seed))
        if exact_facts(view) >= 2:
            assert sum(map(exact, state.questions)) >= 2, seed
        if any(f.kind in ("MEDICATION", "ALLERGY") for f in view.facts):
            assert state.questions[0].kind in ("MEDICATION", "ALLERGY"), seed
        assert rc.result(run(state, [True] * 9, True)).passed, seed
        for q in every(state.questions):
            one = rc.CheckState((replace(q, follow_up=None),))
            assert rc.answer(one, q.id, rc.right_entry(q))[1].correct, (seed, q)
            assert not rc.answer(one, q.id, rc.wrong_entry(q))[1].correct, (seed, q)


def test_no_option_names_what_a_later_question_asks_for():
    """Amendment 3: "Give furosemide and call the registrar" stood among the options before
    "Name another medication that is to be started."."""
    def medicine(ref, drug, action):
        return FactView(ref, "MEDICATION", {"drug": drug, "action": action, "dose": "5 mg",
                                            "route": "oral", "frequency": "twice daily"})
    view = HandoffView(
        id="h", summary="s", illness_severity="UNSTABLE", allergy_status="NONE_KNOWN",
        follow_up_deadline=datetime(2026, 12, 25, 14, 0),
        facts=(medicine("m1", "Apixaban", "STOP"), medicine("m2", "Bisoprolol", "START"),
               medicine("m3", "Furosemide", "START"),
               FactView("c1", "CONTINGENCY", {"condition": "The left calf becomes tense",
                                              "action": "Give furosemide and call the registrar"})))
    plans = 0
    for seed in range(300):
        planned = rc.build_check(view, Random(seed))
        assert len(planned) == 4
        for i, question in enumerate(planned):
            shown = " | ".join(o.text for q in planned[:i] for o in q.options).lower()
            if question.answer_type == "NAME":
                assert not any(a.text.lower() in shown for a in question.accepted), seed
            plans += question.kind == "CONTINGENCY"
    assert plans  # the plan is still asked about
