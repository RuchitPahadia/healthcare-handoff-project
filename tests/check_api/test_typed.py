"""Typed answers through the API: how each kind is marked, refused, stored and kept quiet."""

import json
import logging
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.domain import answers, receiver_check
from app.main import app
from app.models.audit_log import AuditLog
from app.models.handoff import Handoff
from app.models.handoff_fact import FactKindEnum, HandoffFact
from app.models.receiver_check import ReceiverCheck, ReceiverCheckQuestion
from app.models.user import User
from tests import helpers
from tests.check_api.conftest import right_body

DUE = datetime(2027, 1, 5, 9, 0)
LINE = "Medication: Start Furosemide, 40 mg; the line of this test"


def rows(db, check_id):
    db.expire_all()
    return db.query(ReceiverCheckQuestion).filter_by(check_id=check_id).order_by(
        ReceiverCheckQuestion.position).all()


def planted(api, answer_type, *, written="Furosemide", due=DUE, person_id=None, zone=None):
    """A check whose question on screen is of this type and has this right answer.

    What a real check asks is random; marking it must not be. Returns (check, question id).
    """
    handoff_id = api.handoff()
    body = None if zone is None else {"timezone": zone}
    check = api.client.post(f"/handoffs/{handoff_id}/checks", json=body,
                            headers=api.receiver).json()
    row = api.db.get(ReceiverCheckQuestion, check["question"]["id"])
    row.answer_type, row.kind = answer_type, "MEDICATION"
    row.field = {"NAME": "drug", "DOSE": "dose", "TIME": "due", "PERSON": "owner"}[answer_type]
    row.prompt = f"A planted {answer_type} question?"
    row.options, row.correct_option_id = [], None
    row.source_line = LINE
    row.expected = {
        "accepted": [{"ref": row.fact_ref, "text": written, "source_line": LINE}],
        "due": due.isoformat() if answer_type == "TIME" else None,
        "person_id": person_id if answer_type == "PERSON" else None}
    api.db.commit()
    return api.get(check["id"]).json(), row.id


def send(api, check, question_id, **entry):
    return api.answer(check["id"], {"question_id": question_id, **entry})


def assert_nothing_recorded(api, check_id, response, code):
    assert (response.status_code, response.json()["error"]) == (422, code), response.text
    assert all(r.answered_at is None and r.is_correct is None and r.given is None
               and r.selected_option_id is None for r in rows(api.db, check_id))


# what to plant, what is right, what is wrong
TYPES = {
    "NAME": ({}, {"text": "frusemide"}, {"text": "Bumetanide"}),
    "DOSE": ({"written": "500 mg"}, {"amount": "0.5", "unit": "g"}, {"amount": "50", "unit": "mg"}),
    "TIME": ({}, {"local_time": "2027-01-05T09:10"}, {"local_time": "2027-01-06T09:00"}),
    "PERSON": ({"person_id": "sender"}, {"user_id": "sender"}, {"user_id": "receiver"}),
}


def typed_case(api, answer_type):
    plant, right, wrong = TYPES[answer_type]
    who = {"sender": api.sender_id, "receiver": api.receiver_id}
    plant, right, wrong = ({k: who.get(v, v) for k, v in d.items()} for d in (plant, right, wrong))
    check, question_id = planted(api, answer_type, **plant)
    return check, question_id, right, wrong


@pytest.mark.parametrize("answer_type", TYPES)
def test_the_question_says_what_to_enter(api, answer_type):
    check, *_ = typed_case(api, answer_type)
    question = check["question"]
    assert question["answer_type"] == answer_type and question["options"] == []
    assert question["units"] == (list(answers.UNITS) if answer_type == "DOSE" else [])
    assert question["timezone"] == ("UTC" if answer_type == "TIME" else None)


@pytest.mark.parametrize("given", ["right", "wrong", "not sure"])
@pytest.mark.parametrize("answer_type", TYPES)
def test_marking_and_storing(api, answer_type, given):
    check, question_id, right, wrong = typed_case(api, answer_type)
    entry = {"right": right, "wrong": wrong, "not sure": {"not_sure": True}}[given]
    response = send(api, check, question_id, **entry)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"correct", "source_line", "check"}
    assert body["correct"] is (given == "right")
    assert body["source_line"] == (None if given == "right" else LINE)
    row = rows(api.db, check["id"])[0]
    assert (row.given, row.selected_option_id) == (entry, None)
    assert row.is_correct is (given == "right") and row.answered_at is not None
    assert row.source_line == LINE
    again = send(api, check, question_id, **right)
    assert (again.status_code, again.json()["error"]) == (409, "NOT_CURRENT_QUESTION")


FORMS = [{"option_id": "x"}, {"text": "x"}, {"amount": "1", "unit": "mg"},
         {"local_time": "2027-01-05T09:00"}, {"user_id": "x"}]
FORM_OF = {"NAME": 1, "DOSE": 2, "TIME": 3, "PERSON": 4}


@pytest.mark.parametrize("answer_type", TYPES)
def test_any_other_form_is_refused(api, answer_type):
    check, question_id, right, _wrong = typed_case(api, answer_type)
    others = [form for i, form in enumerate(FORMS) if i != FORM_OF[answer_type]]
    mixed = [{}, {**right, "not_sure": True}, {**right, "option_id": "x"}]
    half = [{"amount": "1"}, {"unit": "mg"}] if answer_type == "DOSE" else []
    for entry in others + mixed + half:
        assert_nothing_recorded(api, check["id"], send(api, check, question_id, **entry),
                                "WRONG_ANSWER_FORM")
    assert send(api, check, question_id, **right).json()["correct"] is True


def test_a_typed_form_does_not_answer_a_choice(api):
    check = api.start(api.handoff(4)).json()
    while check["question"]["answer_type"] != "CHOICE":  # two of the four questions are
        check = api.answer(check["id"], right_body(api.db, check["question"]["id"])).json()["check"]
    question_id = check["question"]["id"]
    for entry in ({"text": "x"}, {"not_sure": True}, {"option_id": "x", "text": "x"}):
        response = send(api, check, question_id, **entry)
        assert response.json()["error"] == "WRONG_ANSWER_FORM", response.text
    # an option of no question, and one of another check's question
    other = api.start(api.handoff(4)).json()
    while other["question"]["answer_type"] != "CHOICE":
        other = api.answer(other["id"], right_body(api.db, other["question"]["id"])).json()["check"]
    for option_id in ("x", other["question"]["options"][0]["id"]):
        response = send(api, check, question_id, option_id=option_id)
        assert (response.status_code, response.json()["error"]) == (422, "UNKNOWN_OPTION")
    row = api.db.get(ReceiverCheckQuestion, question_id)
    assert row.answered_at is None and row.selected_option_id is None


@pytest.mark.parametrize("answer_type, entry, code", [
    *(("DOSE", {"amount": amount, "unit": "mg"}, "UNREADABLE_AMOUNT")
      for amount in ("", "many", "0", "-1", "1-2", "0,5", "1e3", "1" * 40)),
    ("DOSE", {"amount": "1", "unit": "buckets"}, "UNKNOWN_OPTION"),
    ("DOSE", {"amount": "1", "unit": ""}, "UNKNOWN_OPTION"),
    *(("TIME", {"local_time": when}, "UNKNOWN_OPTION") for when in (
        "", "soon", "2027-01-05", "2027-01-05T09:00:00", "2027-01-05T09:00Z",
        "2027-01-05T09:00+05:30", "2027-13-05T09:00", "1799000000")),
    ("PERSON", {"user_id": "nobody"}, "UNKNOWN_OPTION"),
])
def test_what_cannot_be_read_is_refused(api, answer_type, entry, code):
    check, question_id, *_ = typed_case(api, answer_type)
    assert_nothing_recorded(api, check["id"], send(api, check, question_id, **entry), code)


@pytest.mark.parametrize("entry", [
    {"text": ""}, {"text": "   "}, {"text": "x" * 201}, {"text": 5}, {"not_sure": False},
    {"amount": 500, "unit": "mg"}, {"local_time": 0},
])
def test_a_body_out_of_shape_is_refused(api, entry):
    check, question_id, *_ = typed_case(api, "NAME")
    assert_nothing_recorded(api, check["id"], send(api, check, question_id, **entry),
                            "VALIDATION_ERROR")


@pytest.mark.parametrize("minutes, correct", [
    (-31, False), (-30, True), (0, True), (30, True), (31, False)])
def test_half_an_hour_either_side(api, minutes, correct):
    check, question_id = planted(api, "TIME")
    when = (DUE + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M")
    assert send(api, check, question_id, local_time=when).json()["correct"] is correct


@pytest.mark.parametrize("when, correct", [("2027-01-05T14:30", True), ("2027-01-05T09:00", False)])
def test_a_time_is_read_in_the_zone_of_the_check(api, when, correct):
    check, question_id = planted(api, "TIME", zone="Asia/Kolkata")
    assert check["question"]["timezone"] == "Asia/Kolkata"
    # a check that is open keeps its zone, whatever the client sends later
    later = api.client.post(f"/handoffs/{check['handoff_id']}/checks", json={"timezone": "UTC"},
                            headers=api.receiver).json()
    assert later == check and api.check_row(check["id"]).timezone == "Asia/Kolkata"
    assert send(api, check, question_id, local_time=when).json()["correct"] is correct


@pytest.mark.parametrize("due, when, correct", [
    # the clocks in London went back at 01:00 UTC on 25 October 2026: 01:30 happens twice
    (datetime(2026, 10, 25, 0, 30), "2026-10-25T01:30", True),
    (datetime(2026, 10, 25, 1, 30), "2026-10-25T01:30", True),
    (datetime(2026, 10, 25, 2, 30), "2026-10-25T01:30", False),
    # and forward at 01:00 UTC on 28 March 2027: after it 02:30 is 01:30 UTC
    (datetime(2027, 3, 28, 1, 30), "2027-03-28T02:30", True),
    (datetime(2027, 3, 28, 3, 0), "2027-03-28T02:30", False),
    # 01:30 was skipped that night: it is read as before the change, never as an hour earlier
    (datetime(2027, 3, 28, 1, 30), "2027-03-28T01:30", True),
    (datetime(2027, 3, 28, 0, 30), "2027-03-28T01:30", False),
])
def test_a_clock_change(api, due, when, correct):
    check, question_id = planted(api, "TIME", due=due, zone="Europe/London")
    assert send(api, check, question_id, local_time=when).json()["correct"] is correct


# ---------------------------------------------------------------- "Name another ..."

DRUGS = ("Furosemide", "Ceftriaxone")


def two_names(api):
    """Two medicines to be started and no other exact fact but the deadline."""
    handoff_id = api.handoff()
    api.db.query(HandoffFact).filter_by(handoff_id=handoff_id).delete()
    api.db.add_all(HandoffFact(
        id=f"{handoff_id[:30]}-{i}", handoff_id=handoff_id, kind=FactKindEnum.MEDICATION,
        payload={"drug": drug, "action": "START"}, position=i) for i, drug in enumerate(DRUGS))
    api.db.get(Handoff, handoff_id).allergy_status = "NONE_KNOWN"
    api.db.commit()
    check = api.start(handoff_id).json()
    assert check["question"]["prompt"] == "Which medication is to be started?"
    return check


def then_another(api, check, **first):
    response = send(api, check, check["question"]["id"], **first).json()
    check = response["check"]
    while not check["question"]["prompt"].startswith("Name another "):  # a follow-up
        check = api.answer(check["id"], right_body(api.db, check["question"]["id"])).json()["check"]
    assert check["question"]["answer_type"] == "NAME"
    return response, check


@pytest.mark.parametrize("first", DRUGS)
@pytest.mark.parametrize("again", [True, False], ids=["the same one", "the other"])
def test_another_accepts_any_true_one_not_named(api, first, again):
    check = two_names(api)
    response, check = then_another(api, check, text=first)
    assert response["correct"] is True
    other = next(d for d in DRUGS if d != first)
    answer = send(api, check, check["question"]["id"], text=first if again else other).json()
    assert answer["correct"] is not again
    if again:  # the line shown is that of the one still to be named
        assert other in answer["source_line"]


def test_another_does_not_accept_the_one_shown_after_a_miss(api):
    check = two_names(api)
    response, check = then_another(api, check, not_sure=True)
    shown = next(d for d in DRUGS if d in response["source_line"])
    stored = rows(api.db, check["id"])[0]
    assert stored.source_line == response["source_line"]
    answer = send(api, check, check["question"]["id"], text=shown).json()
    assert answer["correct"] is False and shown not in answer["source_line"]


def test_the_line_of_a_typed_miss_counts_as_read_in_later_checks(api, monkeypatch):
    check = two_names(api)
    missed = send(api, check, check["question"]["id"], not_sure=True).json()
    api.reopen(check["id"])
    seen, start = [], receiver_check.start

    def watching(view, rng, history, option_rng, shown, zone):
        seen.append(shown)
        return start(view, rng, history, option_rng, shown, zone)

    monkeypatch.setattr(receiver_check, "start", watching)
    api.start(check["handoff_id"])
    assert missed["source_line"] in seen[0]


# ---------------------------------------------------------------- a person who has left

def test_a_deactivated_account_is_no_answer(api):
    owner, _ = helpers.user(api.client, "owner@example.com")
    gone, _ = helpers.user(api.client, "gone@example.com")
    check, question_id = planted(api, "PERSON", person_id=owner)
    for user_id in (owner, gone):
        api.db.get(User, user_id).is_active = False
    api.db.commit()
    # the same refusal for the right person and a wrong one
    replies = [send(api, check, question_id, user_id=user_id) for user_id in (owner, gone)]
    for response in replies:
        assert_nothing_recorded(api, check["id"], response, "UNKNOWN_OPTION")
    assert replies[0].json() == replies[1].json()
    assert send(api, check, question_id, user_id=api.sender_id).json()["correct"] is False


# ---------------------------------------------------------------- what was entered stays put

ENTERED = "Zzyzxomab"
EXPECTED = "Qwyjibumab"


def assert_quiet(api, caplog, response=None):
    """Neither the answer expected nor anything entered, except where it belongs."""
    seen = [] if response is None else [response.text]
    seen += [record.getMessage() + str(record.exc_text) for record in caplog.records]
    seen += [json.dumps(log.to_dict()) for log in api.db.query(AuditLog)]
    for where in seen:
        assert ENTERED.lower() not in where.lower() and EXPECTED not in where, where[:800]


@pytest.mark.parametrize("body", [
    {"text": ENTERED},
    {"text": ENTERED, "option_id": ENTERED[:30]},
    {"text": ENTERED * 30},
    {"text": [ENTERED]},
    {"amount": ENTERED, "unit": "mg"},
    {"local_time": ENTERED},
    {"user_id": ENTERED},
    {"not_sure": ENTERED},
    {"option_id": {"value": ENTERED}},
    {"text": ENTERED, "surprise": ENTERED},
], ids=lambda body: "+".join(body))
def test_no_response_log_or_audit_row_holds_an_answer(api, caplog, body):
    caplog.set_level(logging.DEBUG)
    check, question_id = planted(api, "NAME", written=EXPECTED)
    row = api.db.get(ReceiverCheckQuestion, question_id)
    row.source_line = "A line that names nothing"
    row.expected = {**row.expected, "accepted": [
        {**row.expected["accepted"][0], "source_line": row.source_line}]}
    api.db.commit()
    for response in (send(api, check, question_id, **body), api.get(check["id"]),
                     api.client.post(f"/checks/{check['id']}/answers", content=f'{{"{ENTERED}',
                                     headers={**api.receiver, "Content-Type": "application/json"}),
                     api.reopen(check["id"]),
                     api.client.get(f"/handoffs/{check['handoff_id']}/history",
                                    headers=api.sender),
                     api.client.get("/me/missed-facts", headers=api.sender)):
        assert_quiet(api, caplog, response)


@pytest.mark.parametrize("when", ["INSERT", "UPDATE"])
def test_a_database_error_logs_no_answer(api, caplog, when):
    """An error message of the database library would hold the values bound to the query, and
    PostgreSQL puts values into its own words too: the log names the kind of error and the place.
    """
    caplog.set_level(logging.DEBUG)
    handoff_id = api.handoff()
    api.db.query(HandoffFact).filter_by(handoff_id=handoff_id,
                                        kind=FactKindEnum.MEDICATION).one().payload = {
        "drug": EXPECTED, "action": "START"}
    api.db.commit()
    if when == "UPDATE":
        check, question_id = planted(api, "NAME", written=EXPECTED)
    api.db.execute(text(f"CREATE TRIGGER broken BEFORE {when} ON receiver_check_questions "
                        "BEGIN SELECT RAISE(ABORT, 'broken'); END"))
    api.db.commit()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = (client.post(f"/handoffs/{handoff_id}/checks", headers=api.receiver)
                    if when == "INSERT" else client.post(
                        f"/checks/{check['id']}/answers", headers=api.receiver,
                        json={"question_id": question_id, "text": ENTERED}))
    assert response.status_code == 500
    assert "Unhandled exception" in caplog.text and "IntegrityError" in caplog.text
    assert "check_service.py" in caplog.text
    assert "broken" not in caplog.text
    assert_quiet(api, caplog, response)
