"""Properties of the planned questions over generated handoffs.

The assertions use their own small text comparison, not the module's helpers.
"""

import random
import re
from datetime import datetime

from hypothesis import HealthCheck, given, settings, strategies as st

from app.domain import receiver_check as rc

from .strategies import views

SETTINGS = settings(max_examples=200, deadline=None,
                    suppress_health_check=[HealthCheck.too_slow])
seeds = st.integers(min_value=0, max_value=2**32)


def words(text):
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.casefold())
    return " " + " ".join(re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+|[%<>+&]", text)) + " "


def has(haystack, needle):
    return bool(words(needle).strip()) and words(needle) in words(haystack)


def grams(text):
    """Dose in mg, or None."""
    m = re.fullmatch(r"\s*([\d.,]+)\s*(mg|mcg|g)\s*", text)
    return None if not m else round(
        float(m[1].replace(",", "")) * {"g": 1000, "mg": 1, "mcg": 0.001}[m[2]], 6)


def every(questions):
    return [q for p in questions for q in (p, p.follow_up) if q]


def answers_of(question):
    """Every text that answers the question."""
    return [a.text for a in question.accepted] or [question.correct_text]


def exact(question):
    return question.answer_type in ("NAME", "DOSE", "TIME") and question.field != "reason"


@SETTINGS
@given(views(), seeds)
def test_shape_and_counts(view, seed):
    planned = rc.build_check(view, random.Random(seed))
    askable = rc.askable_facts(view)
    assert {"illness_severity", "allergy_status", "follow_up_deadline"} <= {f.ref for f in askable}
    # with fewer than two medicines or allergies one more, which may be about the same fact
    short = sum(f.kind in ("MEDICATION", "ALLERGY") for f in askable) < 2
    assert 2 <= len(planned) <= rc.budget(view) + short
    asked = [q.fact_ref for q in planned]
    assert len(set(asked)) == len(asked) or (
        short and len(set(asked[:-1])) == len(asked) - 1 and exact(planned[-1]))
    assert {q.fact_ref for q in planned} <= {f.ref for f in askable}
    all_questions = every(planned)
    ids = [q.id for q in all_questions] + [o.id for q in all_questions for o in q.options]
    assert len(set(ids)) == len(ids)
    for q in all_questions:
        assert q.source_line == rc.source_line(view, q.fact_ref, q.field)
        assert "\n" not in q.source_line
        if q.answer_type != "CHOICE":
            assert q.options == () and q.correct_option_id is None and q.accepted
            assert q.accepted[0].ref == q.fact_ref
            assert q.accepted[0].source_line == q.source_line
            for a in q.accepted:
                assert a.source_line == rc.source_line(view, a.ref, q.field)
            assert q.answer_type == "NAME" or len(q.accepted) == 1
            continue
        assert q.accepted == ()
        texts = [o.text for o in q.options]
        assert len(texts) == 5 and texts[-1] == "I am not sure"
        assert [o.id for o in q.options].count(q.correct_option_id) == 1
        assert q.correct_option_id != q.options[-1].id
        keys = [words(t) for t in texts]
        assert len(set(keys)) == 5 and "  " not in keys
        doses = [grams(t) for t in texts if grams(t) is not None]
        assert len(set(doses)) == len(doses)
    for q in planned:
        if q.follow_up:
            assert q.follow_up.is_follow_up and not q.is_follow_up
            assert q.follow_up.fact_ref == q.fact_ref and q.follow_up.field != q.field


@SETTINGS
@given(views(), seeds)
def test_high_risk_facts_come_first(view, seed):
    """Among those not chosen for being exact."""
    planned = rc.build_check(view, random.Random(seed))
    high = [q.kind in rc.HIGH_RISK_KINDS for q in planned if not exact(q)]
    assert high == sorted(high, reverse=True)


@SETTINGS
@given(views(), seeds)
def test_a_medicine_or_allergy_comes_first_among_exact_questions(view, seed):
    planned = rc.build_check(view, random.Random(seed))
    lead = [q for q in planned if q.kind in ("MEDICATION", "ALLERGY")]
    if any(exact(q) for q in lead):
        assert planned[0] in lead


@SETTINGS
@given(views(), seeds)
def test_no_wrong_option_is_true_for_the_handoff(view, seed):
    free = [view.summary, view.additional_notes or ""]
    free += [str(v) for f in view.facts for v in f.payload.values()]
    free += [t.title for t in view.tasks]
    for q in every(rc.build_check(view, random.Random(seed))):
        wrong = [o.text for o in q.options[:4] if o.id != q.correct_option_id]
        fact = next((f for f in view.facts if q.fact_ref == f"facts[{f.id}]"), None)
        pooled = q.field in ("drug", "substance", "reaction", "condition", "title") or (
            q.field == "action" and q.kind == "CONTINGENCY")
        for text in wrong:
            if pooled:
                assert not any(has(source, text) for source in free), (q.field, text)
        if fact is not None and q.kind == "MEDICATION":
            drug = words(str(fact.payload["drug"]))
            same = [f.payload for f in view.facts if f.kind == "MEDICATION"
                    and words(str(f.payload.get("drug", ""))) == drug]
            for text in wrong:
                if q.field == "action":
                    assert text not in [rc.ACTION_LABELS.get(p.get("action")) for p in same]
                if q.field in ("dose", "route", "frequency"):
                    values = [p.get(q.field, "") for p in same]
                    assert words(text) not in [words(v) for v in values]
                if q.field == "dose" and grams(text) is not None:
                    assert grams(text) not in [grams(v) for v in values]
                if q.field == "frequency" and words(text).strip() in ("bd", "twice daily"):
                    assert not {"BD", "q12h", "twice daily"} & set(values)
                if q.field == "route" and words(text).strip() in ("po", "oral"):
                    assert not {"PO", "oral", "by mouth"} & set(values)


@SETTINGS
@given(views(), seeds)
def test_only_an_active_owner_who_is_not_the_receiver_is_asked_for(view, seed):
    for q in every(rc.build_check(view, random.Random(seed))):
        if q.field != "owner":
            continue
        task = next(t for t in view.tasks if q.fact_ref == f"items[{t.id}]")
        assert q.answer_type == "PERSON" and q.person_id == task.owner_id
        assert task.owner_active and task.owner_id not in (None, view.receiver_id)


def test_a_task_with_two_owners_or_two_times_is_not_asked_about_exactly():
    """Only one answer is accepted, so it must be the only one that could be meant."""
    from app.domain.types import HandoffView, TaskView

    def task(i, owner, hour):
        return TaskView(id=f"t{i}", title="Serum potassium", item_type="LAB_TEST",
                        due_date=datetime(2026, 12, 25, hour), owner_id=owner, owner_label=owner)

    def fields(*tasks):
        view = HandoffView(id="h", summary="x", tasks=tasks)
        return {q.field for seed in range(80)
                for q in every(rc.build_check(view, random.Random(seed))) if q.kind == "PENDING_TEST"}

    assert {"owner", "due_date"} <= fields(task(1, "a", 14), task(2, "a", 14))
    assert "owner" not in fields(task(1, "a", 14), task(2, "b", 14))
    assert "due_date" not in fields(task(1, "a", 14), task(2, "a", 20))


@SETTINGS
@given(views(), seeds)
def test_a_time_question_is_about_the_written_time(view, seed):
    for q in every(rc.build_check(view, random.Random(seed))):
        if q.answer_type == "TIME":
            assert q.correct_text == rc.format_datetime(q.due) and q.correct_text in q.source_line


@SETTINGS
@given(views(), seeds)
def test_no_prompt_gives_an_answer_away(view, seed):
    """A later prompt may name what was typed before, never the other way round."""
    planned = rc.build_check(view, random.Random(seed))
    for i, p in enumerate(planned):
        for j, other in enumerate(planned):
            # other is still to come (or is p), or p is read after options of other were seen
            if j >= i or other.answer_type == "CHOICE":
                for text in answers_of(other):
                    assert not has(p.prompt, text), (p.prompt, text)
    for i, p in enumerate(planned):
        if not p.follow_up:
            continue
        assert not any(has(p.follow_up.prompt, t) for t in answers_of(p.follow_up))
        for j, other in enumerate(planned):
            if j == i or (j < i and other.answer_type != "CHOICE"):
                continue
            left = [t for t in answers_of(other)  # what the miss showed counts no longer
                    if not (other.prompt.startswith("Name another") and has(p.source_line, t))]
            assert not any(has(p.follow_up.prompt, t) for t in left)
    kinds = {q.kind for q in planned}
    assert not {"ALLERGY", "ALLERGY_STATUS"} <= kinds


@SETTINGS
@given(views(), seeds, st.lists(st.booleans(), min_size=12, max_size=12))
def test_right_passes_and_not_sure_fails_in_any_order(view, seed, pattern):
    state = rc.start(view, random.Random(seed))
    turns = iter(pattern)
    given_wrong = False
    while (q := rc.next_question(state)) is not None:
        right = next(turns) or q.is_follow_up
        entry = rc.right_entry(q) if right else rc.wrong_entry(q)
        state, outcome = rc.answer(state, q.id, entry)
        assert outcome.correct == right, (q, entry)
        given_wrong |= not right
        assert rc.restore(rc.records(state)) == state
    assert rc.result(state).passed == (not given_wrong)


@SETTINGS
@given(views(), seeds)
def test_history_is_only_a_preference(view, seed):
    everything = []
    for i in range(4):
        state = rc.start(view, random.Random(seed + i), everything)
        assert len(state.questions) >= 2
        everything += [(q.fact_ref, q.field) for q in every(state.questions)]


@SETTINGS
@given(views(), seeds)
def test_same_seed_same_check(view, seed):
    assert rc.build_check(view, random.Random(seed)) == rc.build_check(view, random.Random(seed))
