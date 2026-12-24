"""Asking the sender: who may, in which status, what is kept and what it changes."""

import time
from datetime import datetime

import pytest

from app.models.audit_log import AuditLog
from app.models.handoff_question import HandoffQuestion
from tests import helpers
from tests.check_api.test_races import both_at_once
from tests.integration.common import Ward, ok, refused

REASON = "The answer to a question changes the handoff."


@pytest.fixture
def ward(client, db_session):
    return Ward(client, db_session)


def sent(ward) -> str:
    url = ward.create(tasks=())
    ward.submit(url)
    return url


def ask(ward, url, who="receiver", text="Which dose?", **body):
    return ward.call(who, "POST", f"{url}/questions", {"text": text, **body})


def answer(ward, url, question_id, who="sender", text="The morning one.", **body):
    return ward.call(who, "POST", f"{url}/questions/{question_id}/answer", {"text": text, **body})


def waiting(ward, who="sender") -> list:
    return ok(ward.call(who, "GET", "/me/tasks"))["questions"]


def test_a_question_about_a_fact_and_its_answer(ward):
    url = sent(ward)
    before = ward.handoff(url)
    fact = before["facts"][0]["id"]
    line = ("Medication: Start Amoxicillin, 500 mg, PO, q8h; "
            "reason: Community acquired pneumonia")

    asked = ok(ask(ward, url, fact_id=fact), 201)

    assert asked == {
        "id": asked["id"], "fact_id": fact, "about": line, "text": "Which dose?",
        "asked_by_name": "receiver", "asked_at": asked["asked_at"],
        "answer": None, "answered_by_name": None, "answered_at": None}
    assert waiting(ward) == [{
        "id": asked["id"], "handoff_id": before["id"], "patient_name": "Synthetic Patient",
        "about": line, "text": "Which dose?", "asked_by_name": "receiver",
        "asked_at": asked["asked_at"]}]
    assert waiting(ward, "receiver") == []

    answered = ok(answer(ward, url, asked["id"]))

    assert (answered["answer"], answered["answered_by_name"]) == ("The morning one.", "sender")
    assert waiting(ward) == []
    refused(answer(ward, url, asked["id"], text="Again"), 409, "ALREADY_ANSWERED")
    after = ward.handoff(url)
    assert {k: after[k] for k in ("status", "version", "content_version", "updated_at")} == {
        k: before[k] for k in ("status", "version", "content_version", "updated_at")}


def test_those_without_an_answer_come_first(ward):
    url = sent(ward)
    ids = [ok(ask(ward, url, text=f"Question {n}"), 201)["id"] for n in range(4)]
    ok(answer(ward, url, ids[0]))
    ok(answer(ward, url, ids[2]))
    # the clock of Windows is coarse: give every question and answer a time of its own
    for n, question_id in enumerate(ids):
        row = ward.db.get(HandoffQuestion, question_id)
        row.asked_at = datetime(2026, 1, 1, 9, n)
        if row.answered_at:
            row.answered_at = datetime(2026, 1, 1, 10, n)
    ward.db.commit()

    for who in ("sender", "receiver", "admin"):
        items = ok(ward.call(who, "GET", f"{url}/questions"))["items"]
        assert [q["id"] for q in items] == [ids[1], ids[3], ids[2], ids[0]]
    assert [q["id"] for q in waiting(ward)] == [ids[1], ids[3]]


def test_the_line_stays_when_the_fact_is_changed(ward):
    url = sent(ward)
    fact = ward.handoff(url)["facts"][1]["id"]
    asked = ok(ask(ward, url, fact_id=fact), 201)
    ok(answer(ward, url, asked["id"], changes_content=True))
    ok(ward.call("sender", "PATCH", url, {"facts": [], "allergy_status": "NONE_KNOWN"}))

    kept = ok(ward.call("sender", "GET", f"{url}/questions"))["items"][0]

    assert (kept["fact_id"], kept["about"]) == (fact, asked["about"])


def test_an_answer_that_changes_the_handoff_sends_it_back(ward):
    url = sent(ward)
    first, second = (ok(ask(ward, url), 201)["id"] for _ in range(2))

    ok(answer(ward, url, first, changes_content=True))

    handoff = ward.handoff(url)
    assert (handoff["status"], handoff["returned"]["reason"]) == ("DRAFT", REASON)
    assert handoff["is_ready"] is False
    # in a draft nothing more happens; a later moment, so that the history has one order
    time.sleep(0.05)
    ok(answer(ward, url, second, changes_content=True))
    assert ward.handoff(url)["version"] == handoff["version"]
    assert [e["event"] for e in ok(ward.call("sender", "GET", f"{url}/history"))["items"]] == [
        "CREATED", "SENT", "QUESTION_ASKED", "QUESTION_ASKED", "QUESTION_ANSWERED",
        "RETURNED", "QUESTION_ANSWERED"]


def test_asking_and_answering_in_each_status(ward):
    url = ward.create(tasks=())
    refused(ask(ward, url), 409, "INVALID_STATE_TRANSITION")

    ward.submit(url)
    first = ok(ask(ward, url), 201)["id"]
    ward.pass_check(url)
    second = ok(ask(ward, url), 201)["id"]
    ok(answer(ward, url, second))
    ok(ward.accept(url))  # the open question holds nothing up
    third = ok(ask(ward, url), 201)["id"]
    ok(ward.call("sender", "POST", f"{url}/escalate", {"reason": "Worse"}))
    ok(ask(ward, url), 201)
    refused(answer(ward, url, first, changes_content=True), 409, "INVALID_STATE_TRANSITION")
    ok(ward.call("sender", "POST", f"{url}/resolve-escalation", {"action_taken": "Seen"}))
    ok(ward.accept(url, override=True, reason="Patient cannot wait"))
    refused(answer(ward, url, third, changes_content=True), 409, "INVALID_STATE_TRANSITION")
    ok(ward.call("receiver", "POST", f"{url}/complete"))
    ok(ask(ward, url), 201)
    refused(answer(ward, url, first, changes_content=True), 409, "INVALID_STATE_TRANSITION")

    # a refused answer was not saved, so it can be given without the box
    assert first in [q["id"] for q in waiting(ward)]
    assert ward.handoff(url)["status"] == "COMPLETED"
    ok(answer(ward, url, first))


def test_who_may_ask_answer_and_read(client, ward):
    url = ward.create(tasks=("Follow up",))
    ward.submit(url)
    question = ok(ask(ward, url), 201)["id"]
    item = ward.items(url)["Follow up"]["id"]
    ok(ward.call("admin", "POST", f"{url}/items/{item}/reassign",
                 {"to": ward.ids["colleague"], "reason": "Cover"}))

    assert client.get(f"{url}/questions").status_code == 401
    # a task owner who is not a participant is a stranger here
    for who in ("colleague", "sender", "admin"):
        refused(ask(ward, url, who), 403, "INSUFFICIENT_PERMISSIONS")
    for who in ("colleague", "receiver", "admin"):
        refused(answer(ward, url, question, who), 403, "INSUFFICIENT_PERMISSIONS")
    refused(ward.call("colleague", "GET", f"{url}/questions"), 403, "INSUFFICIENT_PERMISSIONS")

    ok(ward.call("admin", "PATCH", f"/users/{ward.ids['receiver']}", {"is_active": False}))
    assert ask(ward, url).status_code == 401


def test_what_is_refused(ward):
    url, other = sent(ward), sent(ward)
    elsewhere = ward.handoff(other)["facts"][0]["id"]
    question = ok(ask(ward, url), 201)["id"]

    for fact in (elsewhere, "nothing"):
        refused(ask(ward, url, fact_id=fact), 422, "UNKNOWN_FACT")
    refused(answer(ward, other, question), 404, "QUESTION_NOT_FOUND")
    refused(answer(ward, url, "nothing"), 404, "QUESTION_NOT_FOUND")
    for text in ("", "   ", "x" * 501):
        assert ask(ward, url, text=text).status_code == 422
        assert answer(ward, url, question, text=text).status_code == 422
    ok(ask(ward, url, text="x" * 500), 201)
    ok(answer(ward, url, question, text="x" * 500))


def test_the_audit_holds_the_text_and_the_history_does_not(ward):
    url = sent(ward)
    question = ok(ask(ward, url, text="Is it quokka fever?"), 201)["id"]
    ok(answer(ward, url, question, text="No, narwhal."))

    rows = ward.db.query(AuditLog).filter(AuditLog.entity_type == "HANDOFF_QUESTION").all()
    assert {(r.action.value, r.entity_id, r.new_values["text"]) for r in rows} == {
        ("QUESTION_ASK", question, "Is it quokka fever?"),
        ("QUESTION_ANSWER", question, "No, narwhal.")}
    history = ward.call("sender", "GET", f"{url}/history")
    assert "quokka" not in history.text and "narwhal" not in history.text
    assert [(e["event"], e["by_name"]) for e in ok(history)["items"]][2:] == [
        ("QUESTION_ASKED", "receiver"), ("QUESTION_ANSWERED", "sender")]


def test_two_answers_at_once_store_one(file_client):
    world = helpers.World(file_client)
    world.submit()
    url = f"{world.url}/questions"
    question = ok(file_client.post(url, json={"text": "Which?"}, headers=world.receiver), 201)["id"]

    out = both_at_once(*(
        lambda text=text: file_client.post(
            f"{url}/{question}/answer", json={"text": text}, headers=world.sender)
        for text in ("One", "Two")))

    assert sorted(r.status_code for r in out) == [200, 409], [r.text for r in out]
    winner = next(r for r in out if r.status_code == 200).json()["answer"]
    assert file_client.get(url, headers=world.sender).json()["items"][0]["answer"] == winner
