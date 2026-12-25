"""A whole session through the API, and that nobody can leave the present step."""

from datetime import datetime, timedelta

import pytest

from app.models.handoff import Handoff
from app.models.receiver_check import CheckStatusEnum, ReceiverCheck
from app.study.models import StudyAnswer, StudyInfo, StudyRatings, StudyStep
from tests.study.conftest import REASON, ZONE, participant


def refused(response, status: int, code: str) -> None:
    assert (response.status_code, response.json()["error"]) == (status, code), response.text


def scored(seat, number=1):
    seat.db.expire_all()
    return seat.db.query(StudyStep).filter(
        StudyStep.participant == number, StudyStep.kind == "CASE").order_by(StudyStep.position)


# ---------------------------------------------------------------- a whole session

def test_a_whole_session(either):
    cases = 2 * either.conditions
    assert either.now() == {**either.now(), "screen": "START", "participant": None}

    now = either.start(5, year_of_study=2)
    assert (now["screen"], now["practice"], now["step"]) == ("READY", True, 1)
    assert now["steps"] == 1 + cases + 1 + cases + 1

    seen = []
    while (now := either.now())["screen"] == "READY":
        seen.append(now["condition"])
        assert (now["number"], now["of"]) == (
            (1, 1) if now["practice"] else (len(seen) - 1, cases))
        either.case()
    assert seen[1:] == [c for _, c in either.plan.orders[5]]

    assert now["screen"] == "BREAK" and 295 <= now["seconds_left"] <= 300
    now = either.wait_out_the_break()
    for number in range(1, cases + 1):
        case = either.plan.case(either.row(now["step"], 5).case_id)
        assert (now["screen"], now["number"], now["of"]) == ("RECALL", number, cases)
        assert now["patient_name"] == case.patient["name"]
        now = either.ok("recall", step=now["step"], answers=[f.sent for f in case.facts])
    assert now["screen"] == "RATINGS"
    now = either.ok("ratings", step=now["step"], demanding=6, annoying=None, would_use=2)
    assert (now["screen"], now["stopped"], len(now["slips"])) == ("END", False, cases)
    assert all(s["sent"] != s["record"] for s in now["slips"])
    assert either.now() == now
    assert either.ok("close")["screen"] == "START"

    assert [s.case_id for s in scored(either, 5)] == [c for c, _ in either.plan.orders[5]]
    for step in scored(either, 5):
        assert step.finished_at > step.opened_at
        assert 1 <= len(step.asked) <= 4 and set(step.asked) <= set(step.came_up)
        assert step.said_back == (step.condition == "R")
        assert (step.checks_answered is None) == (step.condition != "C")
        assert step.override_reason is None
    assert either.db.query(StudyAnswer).count() == 8 * cases
    rated = either.db.get(StudyRatings, 5)
    assert (rated.demanding, rated.annoying, rated.would_use) == (6, None, 2)
    person = participant(either.db, 5)
    assert person.consent_at <= person.started_at < person.finished_at <= person.closed_at
    assert (person.conditions, person.year_of_study) == (either.conditions, 2)


def test_the_check_is_the_apps_own_and_so_is_the_acceptance(two):
    two.start()
    two.cases()

    for step in scored(two):
        handoff = two.db.get(Handoff, step.handoff_id)
        [check] = two.db.query(ReceiverCheck).filter(ReceiverCheck.handoff_id == handoff.id)
        if step.condition == "C":
            assert (handoff.status.value, check.status) == ("ACCEPTED", CheckStatusEnum.CONSUMED)
            assert handoff.responsible_id == handoff.assigned_to and handoff.override is None
        else:  # built, never shown, and closed
            assert (handoff.status.value, check.status) == ("PENDING_REVIEW", CheckStatusEnum.VOID)


def test_misses_failures_and_restarts_are_counted(two):
    two.start()
    failed = two.answer_check(two.open_check(), miss_first=True)
    assert failed["status"] == "FAILED"
    assert two.now()["attempts_left"] == 2
    check = two.open_check()
    assert two.ok("check/reopen", step=1)["status"] == "VOID"
    assert check["status"] == "OPEN" and two.now()["screen"] == "READ"
    assert two.answer_check(two.open_check())["status"] == "PASSED"
    two.ok("accept", step=1)

    row = two.row(1)
    assert (row.first_missed, row.checks_failed, row.restarts) == (1, 1, 1)
    assert row.checks_answered >= 4


def first_with(seat, condition: str) -> dict:
    """Play up to the first scored handoff with this condition, which is then open."""
    seat.start()
    seat.case()
    while seat.now()["condition"] != condition:
        seat.case()
    return seat.ok("open", step=seat.now()["step"])


def test_a_later_check_adds_to_what_came_up_and_not_to_what_was_asked(two):
    now = first_with(two, "C")
    two.answer_check(two.open_check(), miss_first=True)
    asked = two.row(now["step"]).asked
    two.answer_check(two.open_check())
    two.ok("accept", step=now["step"])

    row = two.row(now["step"])
    assert row.asked == asked
    assert set(row.came_up) >= set(asked)


@pytest.mark.parametrize("inside", [False, True])
def test_the_override_works_from_the_page_and_from_within_the_check(two, inside):
    now = first_with(two, "C")
    if inside:
        two.open_check()
    refused(two.post("override", step=now["step"], reason="short"), 422, "VALIDATION_ERROR")

    two.ok("override", step=now["step"], reason=REASON)

    row = two.row(now["step"])
    assert row.override_reason == REASON and row.finished_at is not None
    assert row.asked  # known also when no check was ever opened
    assert (row.checks_failed, row.checks_answered) == (0, 0)
    assert two.db.get(Handoff, row.handoff_id).override["reason"] == REASON


def test_three_failed_checks_leave_only_the_override(two):
    now = first_with(two, "C")
    for _ in range(3):
        assert two.answer_check(two.open_check(), miss_first=True)["status"] == "FAILED"

    assert two.now()["attempts_left"] == 0
    refused(two.post("check", step=now["step"]), 409, "CHECK_ATTEMPTS_USED")
    refused(two.post("accept", step=now["step"]), 409, "CHECK_REQUIRED")
    two.ok("override", step=now["step"], reason=REASON)
    assert two.row(now["step"]).checks_failed == 3


def test_accepting_needs_the_check_or_the_saying_back(three):
    now = first_with(three, "C")
    refused(three.post("accept", step=now["step"]), 409, "CHECK_REQUIRED")
    three.answer_check(three.open_check())
    three.ok("accept", step=now["step"])
    while three.now()["condition"] != "R":
        three.case()
    now = three.ok("open", step=three.now()["step"])
    assert now["shown"]  # in view while it is said back
    refused(three.post("accept", step=now["step"]), 409, "NOT_SAID_BACK")
    refused(three.post("check", step=now["step"]), 409, "NOT_THIS_STEP")
    refused(three.post("override", step=now["step"], reason=REASON), 409, "NOT_THIS_STEP")
    three.ok("accept", step=now["step"], said_back=True)


# ---------------------------------------------------------------- numbers and consent

def test_only_numbers_of_the_list_and_each_once(two):
    body = {"consent": True, "timezone": ZONE}
    for number in (0, 49, -1, 1000):
        refused(two.post("start", participant=number, **body), 422, "NUMBER_NOT_ON_LIST")
    two.start(7)
    refused(two.post("start", participant=8, **body), 409, "SESSION_RUNNING")
    two.ok("stop", reason="NOT_GIVEN")
    refused(two.post("start", participant=8, **body), 409, "SESSION_RUNNING")
    two.ok("close")
    refused(two.post("start", participant=7, **body), 409, "NUMBER_USED")
    two.start(8)


@pytest.mark.parametrize("extra", [
    {"consent": False}, {"consent": None}, {"year_of_study": 0}, {"year_of_study": 8},
    {"timezone": "Nowhere"}, {"name": "Somebody"}, {"email": "a@example.com"}])
def test_no_start_without_consent_and_no_name_is_taken(two, extra):
    body = {"participant": 1, "consent": True, "timezone": ZONE, **extra}

    assert two.post("start", **body).status_code == 422
    assert two.now()["screen"] == "START"


# ---------------------------------------------------------------- only forwards

def test_every_write_is_refused_outside_its_step(two):
    """Each call with the right body, at a step it does not belong to."""
    writes = {
        "open": {}, "accept": {}, "override": {"reason": REASON}, "check": {},
        "check/reopen": {}, "end-break": {}, "recall": {"answers": ["x"] * 8},
        "ratings": {"demanding": 1}}
    fits = {"READY": {"open"}, "READ": {"open", "check", "override"},
            "CHECK": {"open", "check", "check/reopen", "override"}, "BREAK": {"end-break"},
            "RECALL": {"recall"}, "RATINGS": {"ratings"}, "END": set(), "START": set()}

    def all_but(screen: str):
        step = two.now()["step"] or 1
        for path, body in writes.items():
            if path not in fits[screen] and (screen, path) != ("READ", "accept"):
                response = two.post(path, step=step, **body)
                assert response.status_code == 409, (screen, path, response.text)
            for other in {1, step - 1, step + 1, 99} - {step}:
                refused(two.post(path, step=other, **body), 409, "NOT_THIS_STEP")
        assert (two.now()["step"] or 1) == step

    all_but("START")
    two.start()
    all_but("READY")
    two.ok("open", step=1)
    all_but("READ")
    check = two.open_check()
    refused(two.post("accept", step=1), 409, "CHECK_REQUIRED")
    all_but("CHECK")
    two.answer_check(check)
    two.ok("accept", step=1)
    two.cases()
    all_but("BREAK")
    two.wait_out_the_break()
    all_but("RECALL")
    two.recall()
    all_but("RATINGS")
    two.ok("ratings", step=two.now()["step"])
    all_but("END")
    refused(two.post("stop", reason="TIME"), 409, "NOT_THIS_STEP")


def test_a_second_click_does_nothing(two):
    two.start()
    first = two.ok("open", step=1)
    opened = two.row(1).opened_at
    assert two.ok("open", step=1)["shown"]["handoff"]["id"] == first["shown"]["handoff"]["id"]
    assert two.row(1).opened_at == opened
    two.answer_check(two.open_check())
    two.ok("accept", step=1)
    refused(two.post("accept", step=1), 409, "NOT_THIS_STEP")
    assert two.now()["step"] == 2


def test_the_break_lasts_five_minutes_by_the_servers_clock(two):
    two.start()
    now = two.cases()
    response = two.post("end-break", step=now["step"])
    refused(response, 409, "BREAK_NOT_OVER")
    assert 295 <= response.json()["details"]["seconds_left"] <= 300

    two.row(now["step"]).opened_at = datetime.utcnow() - timedelta(minutes=4, seconds=50)
    two.db.commit()
    refused(two.post("end-break", step=now["step"]), 409, "BREAK_NOT_OVER")
    assert 1 <= two.now()["seconds_left"] <= 10
    assert two.wait_out_the_break()["screen"] == "RECALL"


def test_recall_takes_eight_answers_of_a_sensible_length(two):
    two.start()
    two.cases()
    step = two.wait_out_the_break()["step"]
    for answers in ([], ["x"] * 7, ["x"] * 9, ["x" * 501] + ["x"] * 7):
        assert two.post("recall", step=step, answers=answers).status_code == 422
    two.ok("recall", step=step, answers=["  40 mg ", "", *["x"] * 6])

    rows = two.db.query(StudyAnswer).order_by(StudyAnswer.question).all()
    assert [r.answer for r in rows[:2]] == ["40 mg", ""]
    assert len({r.id for r in rows}) == 8 and all(r.id.isalpha() for r in rows)


@pytest.mark.parametrize("value", [0, 8, "x"])
def test_ratings_go_from_one_to_seven(two, value):
    assert two.post("ratings", step=1, demanding=value).status_code == 422


# ---------------------------------------------------------------- stopping

def test_stopping_during_a_check_keeps_what_was_recorded(two):
    two.start()
    two.case()
    now = two.ok("open", step=2)
    while now["condition"] != "C":
        two.case()
        now = two.ok("open", step=two.now()["step"])
    two.open_check()

    end = two.ok("stop", reason="PARTICIPANT")

    assert (end["screen"], end["stopped"]) == ("END", True)
    assert len(end["slips"]) == now["step"] - 1  # of the handoffs they saw, and no other
    assert two.db.query(ReceiverCheck).filter(
        ReceiverCheck.status == CheckStatusEnum.OPEN).count() == 0
    person = participant(two.db)
    assert (person.stop_reason, person.finished_at) == ("PARTICIPANT", None)
    assert two.row(now["step"]).opened_at and not two.row(now["step"]).finished_at
    two.ok("close")
    two.session(2)  # the same patients again: nothing of the stopped session is in the way


def test_the_reason_for_stopping_is_a_choice(two):
    two.start()

    assert two.post("stop", reason="They felt ill").status_code == 422
    assert two.now()["screen"] == "READY"


def test_the_marker_row_is_there(two):
    assert two.db.query(StudyInfo).one().conditions == 2
