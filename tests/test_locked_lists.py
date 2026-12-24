"""While a check is open, the lists say nothing about the hidden handoff, however they
are asked: not by its place, its absence, a count or an error."""

from datetime import datetime, timedelta
from itertools import product

import pytest

from app.models.handoff import Handoff
from app.models.handoff_item import HandoffItem, ItemTypeEnum
from app.models.handoff_question import HandoffQuestion
from app.models.user import RoleEnum, User
from tests import helpers
from tests.integration.common import Ward, ok

STATUSES = ((), ("PENDING_REVIEW",), ("ESCALATED",), ("PENDING_REVIEW", "ESCALATED"),
            ("DRAFT", "COMPLETED"))
ROLES = (None, "receiver", "sender")
SORTS = ("newest", "urgent")
SEARCHES = (None, "Synthetic", "MRN-I1", "nothing at all")
OFFSETS = (0, 1, 50)


def patient(ward, mrn: str, by: str = "sender") -> str:
    return ok(ward.call(by, "POST", "/patients", helpers.patient_body(mrn)), 201)["id"]


def sibling(ward) -> str:
    """Another handoff of the checked patient, with a task. Returns its id."""
    url = ward.create(tasks=("Ring the family",), illness_severity="UNSTABLE")
    ward.submit(url)
    return url.rsplit("/", 1)[1]


def scene(client, db, role: str):
    """A receiver with an open check on one handoff, among others of every severity.

    Each of the others has a patient of its own: the patient's handoffs are all hidden.
    """
    ward = Ward(client, db)
    if role == "admin":
        db.get(User, ward.ids["receiver"]).role = RoleEnum.ADMIN
        db.commit()
        ward.heads["receiver"] = helpers.login(client, "receiver@example.com")
    urls = []
    for days, severity in ((1, "UNSTABLE"), (3, "WATCHER"), (5, "STABLE"), (2, "WATCHER")):
        others = {} if len(urls) == 1 else {"patient_id": patient(ward, f"MRN-J{len(urls)}")}
        url = ward.create(
            tasks=("Ring the family",), illness_severity=severity,
            follow_up_deadline=helpers.future(days), **others)
        ward.submit(url)
        urls.append(url)
    hidden = urls[1]
    check = ward.start_check(hidden)
    return ward, hidden.rsplit("/", 1)[1], check["id"]


def every_answer(ward):
    """{call: JSON} of every list, however it is asked."""
    seen = {}

    def ask(path, params):
        response = ward.client.get(path, params=params, headers=ward.heads["receiver"])
        assert response.status_code == 200, response.text
        seen[str(response.request.url)] = response.json()

    patients = (None, ward.patient_id)
    for statuses, role, sort, q, patient, offset in product(
            STATUSES, ROLES, SORTS, SEARCHES, patients, OFFSETS):
        params = {"status": list(statuses), "role": role, "sort": sort, "q": q,
                  "patient_id": patient, "offset": offset, "limit": 2}
        ask("/handoffs", {k: v for k, v in params.items() if v not in (None, [])})
    for q, offset in product(SEARCHES, OFFSETS):
        ask("/patients", {"offset": offset, **({"q": q} if q else {})})
    ask("/me/tasks", {})
    return seen


@pytest.mark.parametrize("role", ["doctor", "admin"])
def test_the_lists_do_not_change_with_the_hidden_handoff(client, db_session, role):
    ward, checked, check_id = scene(client, db_session, role)
    hidden = sorted([checked, sibling(ward)])
    stubs = [{"id": i, "patient_name": "Synthetic Patient", "status": "PENDING_REVIEW",
              "locked": True, "check_id": check_id} for i in hidden]

    before = every_answer(ward)

    db_session.query(Handoff).filter(Handoff.id.in_(hidden)).update({
        "illness_severity": "UNSTABLE", "priority": "CRITICAL",
        "follow_up_deadline": datetime.utcnow() - timedelta(days=400),
        "diagnosis_summary": "Something else entirely.",
    }, synchronize_session=False)
    db_session.commit()

    assert every_answer(ward) == before
    lists = {url: body for url, body in before.items() if "/handoffs" in url}
    assert len(lists) == 720
    assert all(body["locked"] == stubs for body in lists.values())
    assert not any(entry["id"] in hidden
                   for body in lists.values() for entry in body["items"])
    # nor is it counted
    assert ok(ward.call("receiver", "GET", "/handoffs"))["total"] == 3
    # the calls do reach the other handoffs, so their pages could have moved
    assert any(body["items"] and body["offset"] == 1 for body in lists.values())


def test_locked_entries_are_ordered_by_id(client, db_session):
    ward, first, _ = scene(client, db_session, "doctor")
    others = [h.id for h in db_session.query(Handoff).filter(Handoff.id != first)]
    for handoff_id in others:
        ward.start_check(f"/handoffs/{handoff_id}")

    page = ok(ward.call("receiver", "GET", "/handoffs?limit=1&offset=7&role=sender"))

    assert [e["id"] for e in page["locked"]] == sorted([first, *others])
    assert (page["total"], page["items"]) == (0, [])
    # nobody else is locked
    assert ok(ward.call("sender", "GET", "/handoffs"))["locked"] == []


def made(ward, sender: str, receiver: str, patient_id: str) -> str:
    """A submitted handoff with one task, from `sender` to `receiver`."""
    body = helpers.handoff_body(patient_id, ward.ids[receiver])
    url = f"/handoffs/{ok(ward.call(sender, 'POST', '/handoffs', body), 201)['id']}"
    ok(ward.call(sender, "POST", f"{url}/items", helpers.item_body()), 201)
    ok(helpers.submit(ward.client, url, ward.heads[sender]))
    return url


@pytest.mark.parametrize("part", ["receiver", "sender", "task owner", "admin"])
def test_another_handoff_of_the_patient_is_hidden_with_all_it_has(client, db_session, part):
    ward = Ward(client, db_session)
    if part == "admin":
        db_session.get(User, ward.ids["receiver"]).role = RoleEnum.ADMIN
        db_session.commit()
        ward.heads["receiver"] = helpers.login(client, "receiver@example.com")
    checked = made(ward, "sender", "receiver", ward.patient_id)
    sender = "receiver" if part == "sender" else "sender"
    receiver = "receiver" if part == "receiver" else "colleague"
    other = made(ward, sender, receiver, ward.patient_id)
    other_id = other.rsplit("/", 1)[1]
    item = next(iter(ward.items(other, sender).values()))
    if part == "task owner":
        ok(ward.call("admin", "POST", f"{other}/items/{item['id']}/reassign",
                     {"to": ward.ids["receiver"], "reason": "Cover"}))
    # one the check taker sent, about another patient
    free = made(ward, "receiver", "colleague", patient(ward, "MRN-J1", "receiver"))
    shown = ok(ward.call("colleague", "POST", f"{free}/questions", {"text": "Shown?"}), 201)
    check = ward.start_check(checked)

    def answers():
        return [ok(ward.call("receiver", "GET", path))
                for path in ("/handoffs", "/handoffs?role=sender&limit=1", "/me/tasks")]

    before = answers()
    for n in range(3):
        db_session.add(HandoffQuestion(
            id=f"q{n}", handoff_id=other_id, text="Hidden?", content_version=1,
            asked_by=ward.ids[receiver]))
        db_session.add(HandoffItem(
            id=f"i{n}", handoff_id=other_id, title="Hidden", item_type=ItemTypeEnum.OTHER,
            owner_id=ward.ids["receiver" if part == "task owner" else sender]))
    db_session.commit()

    assert answers() == before
    lists, _, tasks = before
    assert [e["id"] for e in lists["items"]] == [free.rsplit("/", 1)[1]]
    stub = {"id": other_id, "patient_name": "Synthetic Patient", "status": "PENDING_REVIEW",
            "locked": True, "check_id": check["id"]}
    assert stub in lists["locked"] and len(lists["locked"]) == 2
    assert [e for e in tasks["owned"] + tasks["proposed"] if e["id"] == other_id] == (
        [stub] if part != "admin" else [])
    assert [q["id"] for q in tasks["questions"]] == [shown["id"]]
    assert ward.call("receiver", "GET", f"{other}/items").status_code == 423
    # owning a task does not open the questions at any time
    assert ward.call("receiver", "GET", f"{other}/questions").status_code == (
        403 if part == "task owner" else 423)
    assert ward.call("receiver", "GET", f"{free}/questions").status_code == 200
