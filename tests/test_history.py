"""GET /handoffs/{id}/history: who did what and when, and never why."""

import uuid
from datetime import datetime

import pytest
from sqlalchemy import event

from app.models.audit_log import AuditActionEnum, AuditLog
from tests import helpers
from tests.integration.common import Ward, ok, refused

# words that occur nowhere else, so that any of them in an answer is a leak
DRUG = "Zebramycin"
REASONS = ("Quokka count rising", "Narwhal chart missing", "Ocelot reviewed the plan",
           "Pangolin cover tonight", "Axolotl cannot wait", "Wombat culture changed")
WORDS = ("zebramycin", "quokka", "narwhal", "ocelot", "pangolin", "axolotl", "wombat",
         "tapir", "civet", "marmoset", "dugong")


@pytest.fixture
def ward(client, db_session):
    return Ward(client, db_session)


def create(ward) -> str:
    facts = [
        {"kind": "MEDICATION", "payload": {
            "drug": DRUG, "action": "START", "dose": "437 mg", "route": "PO",
            "frequency": "q8h", "reason": "Civet fever"}},
        {"kind": "CONTINGENCY", "payload": {
            "condition": "Marmoset alarm", "action": "Call the dugong desk"}},
    ]
    return ward.create(tasks=(), facts=facts, allergy_status="NONE_KNOWN",
                       diagnosis_summary="Tapir ward pneumonia.")


def history(ward, url, who="sender") -> list:
    return ok(ward.call(who, "GET", f"{url}/history"))["items"]


def told(entries) -> list:
    return [(e["event"], e["by_name"], e["to_name"]) for e in entries]


def test_the_whole_life_of_a_handoff_in_order_and_nothing_of_its_text(ward):
    url = create(ward)
    ok(ward.call("sender", "POST", f"{url}/items", helpers.item_body(
        title="Chase the civet", description="Ask the tapir desk")), 201)
    ward.submit(url)
    ward.decide(url, "Chase the civet", "QUERY", "Which marmoset?")
    ok(ward.call("receiver", "POST", f"{url}/return", {"reason": REASONS[0]}))
    ok(ward.call("sender", "PATCH", url, {"additional_notes": REASONS[5]}))
    ward.submit(url)
    missed = ward.answer(ward.start_check(url), right=False)["check"]
    ok(ward.call("receiver", "POST", f"/checks/{missed['id']}/reopen"))
    ward.pass_check(url)
    ward.decide(url, "Chase the civet", "ACCEPT")
    ok(ward.accept(url))
    ok(ward.call("sender", "POST", f"{url}/escalate", {"reason": REASONS[1]}))
    ok(ward.call("sender", "POST", f"{url}/resolve-escalation", {"action_taken": REASONS[2]}))
    ok(ward.call("receiver", "POST", f"{url}/accept",
                 {"override": True, "reason": REASONS[4]}))
    ok(ward.call("admin", "POST", f"{url}/reassign",
                 {"to": ward.ids["colleague"], "reason": REASONS[3]}))
    ward.complete_tasks(url)
    ok(ward.call("receiver", "POST", f"{url}/complete"))

    response = ward.call("sender", "GET", f"{url}/history")

    entries = ok(response)["items"]
    assert told(entries) == [
        ("CREATED", "sender", None),
        ("SENT", "sender", None),
        ("RETURNED", "receiver", None),
        ("SENT", "sender", None),
        ("CHECK_FAILED", "receiver", None),
        ("CHECK_PASSED", "receiver", None),
        ("ACCEPTED", "receiver", None),
        ("ESCALATED", "sender", None),
        ("ESCALATION_RESOLVED", "sender", None),
        ("ACCEPTED_BY_OVERRIDE", "receiver", None),
        ("REASSIGNED", "admin", "colleague"),
        ("COMPLETED", "receiver", None),
    ]
    assert [e["at"] for e in entries] == sorted(e["at"] for e in entries)
    assert all(e["at"].endswith("Z") for e in entries)
    assert all(set(e) == {"at", "event", "by_name", "to_name", "seconds"} for e in entries)
    # the check that was reopened after a miss has no time, the one answered to the end has
    assert [e["event"] for e in entries if e["seconds"] is not None] == [
        "CHECK_PASSED"]
    seen = response.text.casefold()
    assert not [word for word in WORDS if word in seen]


def test_the_rows_of_another_handoff_never_appear(ward):
    other = create(ward)
    ward.submit(other)
    ward.pass_check(other)
    ok(ward.accept(other))
    url = create(ward)

    assert told(history(ward, url)) == [("CREATED", "sender", None)]


def add_row(db, url, action, entity="HANDOFF", at=datetime(2026, 1, 1), user=None, **new):
    db.add(AuditLog(id=str(uuid.uuid4()), user_id=user, entity_type=entity,
                    entity_id=url.rsplit("/", 1)[1], action=action, new_values=new or None,
                    reason=REASONS[0], created_at=at))


def test_rows_of_one_moment_keep_the_order_of_the_handoffs_life(ward):
    url = create(ward)
    ward.submit(url)
    ward.pass_check(url)
    ok(ward.accept(url))
    ward.db.query(AuditLog).update({"created_at": datetime(2026, 3, 1, 9, 0)})
    ward.db.commit()

    assert [e["event"] for e in history(ward, url)] == [
        "CREATED", "SENT", "CHECK_PASSED", "ACCEPTED"]


def test_an_override_during_a_check_fails_it_and_then_accepts(ward):
    url = create(ward)
    ward.submit(url)
    ward.start_check(url)
    ok(ward.accept(url, override=True, reason=REASONS[4]))
    ward.db.query(AuditLog).update({"created_at": datetime(2026, 3, 1, 9, 0)})
    ward.db.commit()

    assert [e["event"] for e in history(ward, url)] == [
        "CREATED", "SENT", "CHECK_FAILED", "ACCEPTED_BY_OVERRIDE"]


def test_an_action_that_is_not_listed_never_appears(ward):
    url = create(ward)
    for action in AuditActionEnum:
        for entity in ("HANDOFF", "HANDOFF_ITEM", "USER"):
            add_row(ward.db, url, action, entity)
    ward.db.commit()

    events = [e["event"] for e in history(ward, url)]

    assert sorted(events) == sorted([
        "CREATED", "CREATED", "SENT", "RETURNED", "ACCEPTED", "ACCEPTED_BY_OVERRIDE",
        "ESCALATED", "ESCALATION_RESOLVED", "REASSIGNED", "COMPLETED"])


def test_an_escalation_by_the_system_names_nobody(ward):
    url = create(ward)
    add_row(ward.db, url, AuditActionEnum.ESCALATE, at=datetime(2030, 1, 1))
    add_row(ward.db, url, AuditActionEnum.REASSIGN, at=datetime(2030, 1, 2),
            responsible_id="Quokka")
    ward.db.commit()

    assert told(history(ward, url))[1:] == [
        ("ESCALATED", None, None), ("REASSIGNED", None, None)]


def test_who_may_read_it(client, ward):
    url = create(ward)

    assert client.get(f"{url}/history").status_code == 401
    refused(ward.call("colleague", "GET", f"{url}/history"), 403, "INSUFFICIENT_PERMISSIONS")
    refused(ward.call("sender", "GET", "/handoffs/nothing/history"), 404, "HANDOFF_NOT_FOUND")
    assert history(ward, url, "receiver") and history(ward, url, "admin")


def test_an_open_check_locks_the_receiver_out_but_not_the_sender(ward):
    url = create(ward)
    ward.submit(url)
    check = ward.start_check(url)

    details = refused(ward.call("receiver", "GET", f"{url}/history"), 423, "CHECK_IN_PROGRESS")

    assert details == {"check_id": check["id"]}
    assert [e["event"] for e in history(ward, url)] == ["CREATED", "SENT"]


def test_the_number_of_queries_does_not_grow_with_the_history(ward, db_engine):
    url = create(ward)

    def queries() -> int:
        seen = []

        def count(*_):
            seen.append(1)

        event.listen(db_engine, "before_cursor_execute", count)
        try:
            history(ward, url)
        finally:
            event.remove(db_engine, "before_cursor_execute", count)
        return len(seen)

    before = queries()
    for _ in range(20):
        ward.submit(url)
        ok(ward.call("sender", "POST", f"{url}/return", {"reason": "Again"}))

    assert queries() == before
