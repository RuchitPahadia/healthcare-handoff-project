"""While a check is open, the lists say nothing about the hidden handoff, however they
are asked: not by its place, its absence, a count or an error."""

from datetime import datetime, timedelta
from itertools import product

import pytest
from sqlalchemy.orm.exc import StaleDataError

from app.models.audit_log import AuditLog
from app.models.handoff import Handoff
from app.models.handoff_item import HandoffItem, ItemTypeEnum
from app.models.handoff_question import HandoffQuestion
from app.models.user import RoleEnum, User
from app.services.handoff_service import HandoffService
from tests import helpers
from tests.integration.common import Ward, ok
from tests.shift import ShiftWard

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


@pytest.mark.parametrize("tasks", [(), ("Ring the family",), ("Ring the family", "Chase the scan")])
@pytest.mark.parametrize("owned", [False, True], ids=["offered", "one is theirs"])
def test_my_tasks_does_not_say_whether_a_hidden_handoff_has_any(client, db_session, tasks, owned):
    """The answer is the same for no task, tasks that are offered, and one they own."""
    ward = Ward(client, db_session)
    url = ward.create(tasks=tasks)
    ward.submit(url)
    if owned and tasks:
        item = next(iter(ward.items(url).values()))
        ok(ward.call("admin", "POST", f"{url}/items/{item['id']}/reassign",
                     {"to": ward.ids["receiver"], "reason": "Cover"}))
    check = ward.start_check(url)

    assert ok(ward.call("receiver", "GET", "/me/tasks")) == {
        "owned": [], "questions": [], "proposed": [{
            "id": url.rsplit("/", 1)[1], "patient_name": "Synthetic Patient",
            "status": "PENDING_REVIEW", "locked": True, "check_id": check["id"]}]}


@pytest.mark.parametrize("on", ["this one", "another one"])
@pytest.mark.parametrize("tasks", [(), ("Ring the family", "Chase the scan")])
def test_an_override_during_a_check_does_not_tell_the_version(client, db_session, on, tasks):
    """It works whatever version is named. Refusing a wrong one would say which is right."""
    ward = Ward(client, db_session)
    checked = ward.create(tasks=())
    ward.submit(checked)
    url = checked
    if on == "another one":
        url = ward.create(tasks=tasks)
        ward.submit(url)
    check = ward.start_check(checked)

    accepted = ok(ward.call("receiver", "POST", f"{url}/accept", {
        "override": True, "reason": "Emergency at the bedside", "expected_version": 1}))

    if on == "another one":
        assert accepted == {
            "id": url.rsplit("/", 1)[1], "patient_name": "Synthetic Patient",
            "status": "ACCEPTED", "locked": True, "check_id": check["id"]}
    else:
        assert accepted["status"] == "ACCEPTED"
    assert ward.handoff(url, "sender")["responsible_id"] == ward.ids["receiver"]


@pytest.mark.parametrize("hidden", [True, False])
def test_an_override_that_loses_a_race_does_not_tell_the_version(client, db_session, monkeypatch, hidden):
    """Another request changed the row first. While a check hides the handoff, the number of its
    changes is nobody's business."""
    ward = Ward(client, db_session)
    checked, url = ward.create(tasks=()), ward.create(tasks=("Ring the family",))
    ward.submit(checked), ward.submit(url)
    if hidden:
        ward.start_check(checked)

    def too_late(*_):
        raise StaleDataError
    monkeypatch.setattr(HandoffService, "accept_handoff", too_late)
    refused = ward.call("receiver", "POST", f"{url}/accept", {
        "override": True, "reason": "Emergency at the bedside"})

    assert refused.status_code == 409 and refused.json()["error"] == "VERSION_CONFLICT"
    version = ward.handoff(url, "sender")["version"]
    assert refused.json()["details"] == {"current_version": None if hidden else version}


def test_an_override_outside_a_check_still_needs_the_right_version(client, db_session):
    ward = Ward(client, db_session)
    url = ward.create(tasks=())
    ward.submit(url)

    refused = ward.call("receiver", "POST", f"{url}/accept", {
        "override": True, "reason": "Emergency at the bedside", "expected_version": 1})

    assert (refused.status_code, refused.json()["error"]) == (409, "VERSION_CONFLICT")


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
    assert tasks["proposed"] == lists["locked"]
    assert not any(e["handoff_id"] == other_id for e in tasks["owned"])
    assert [q["id"] for q in tasks["questions"]] == [shown["id"]]
    assert ward.call("receiver", "GET", f"{other}/items").status_code == 423
    # owning a task does not open the questions at any time
    assert ward.call("receiver", "GET", f"{other}/questions").status_code == (
        403 if part == "task owner" else 423)
    assert ward.call("receiver", "GET", f"{free}/questions").status_code == 200


# ── shift handover ───────────────────────────────────────────────────────────

SECRET = "Only the hidden handoff says this."


def shift_with_a_check(client, db, who: str):
    """A session of three patients. An open check of `who` hides the first of them, whose
    handoff is a returned draft for the sender and waits for the receiver."""
    ward = ShiftWard(client, db, patients=5)
    url = ward.start(ward.patients[:3])
    hidden, *others = (ward.draft_of(url, p) for p in ward.patients[:3])
    ward.fill(hidden, "UNSTABLE", days=1, diagnosis_summary=SECRET)
    ward.submit(hidden)
    ward.send(others[0], "STABLE")
    checked = hidden
    if who == "sender":
        ward.send_back(hidden)
        # a colleague hands the same patient to the sender, who opens the check on that one
        body = helpers.handoff_body(ward.patients[0], ward.ids["sender"])
        checked = f"/handoffs/{ok(ward.call('colleague', 'POST', '/handoffs', body), 201)['id']}"
        ok(helpers.submit(client, checked, ward.heads["colleague"]))
    check = ok(ward.call(who, "POST", f"{checked}/checks"))
    stub = {"id": hidden.rsplit("/", 1)[1], "patient_name": "Synthetic Patient 00",
            "status": "DRAFT" if who == "sender" else "PENDING_REVIEW", "locked": True,
            "check_id": check["id"]}
    return ward, url, stub, others


@pytest.mark.parametrize("who", ["sender", "receiver"])
def test_a_shift_handover_does_not_change_with_the_hidden_handoff(client, db_session, who):
    ward, url, stub, others = shift_with_a_check(client, db_session, who)
    hidden = db_session.get(Handoff, stub["id"])

    def answers():
        return [ok(ward.call(who, "GET", path)) for path in (
            url, "/shift-sessions", "/shift-sessions?open=true&limit=1",
            "/shift-sessions/candidates", "/shift-sessions/candidates?limit=2&offset=1",
            "/shift-sessions/candidates?q=patient")]

    before = answers()

    page = before[0]
    assert page["locked"] == [stub]
    assert {f"/handoffs/{h['id']}" for h in page["items"]} == set(others)
    # a locked draft does not say that it was returned, so it is not counted as done
    assert (page["total"], page["done"]) == (3, 0)
    assert SECRET not in str(before)
    # whoever holds the patient, the list of candidates does not say it now
    assert not next(c for c in before[3]["items"] if c["id"] == ward.patients[0])["held"]

    returned = db_session.query(AuditLog).filter(
        AuditLog.entity_id == hidden.id, AuditLog.action == "RETURN")
    if who == "sender":
        assert returned.delete(synchronize_session=False) == 1
    else:
        db_session.add(AuditLog(id="r", entity_type="HANDOFF", entity_id=hidden.id, action="RETURN"))
    db_session.add(AuditLog(id="a", entity_type="HANDOFF", entity_id=hidden.id, action="ACCEPT"))
    db_session.query(Handoff).filter(Handoff.id == hidden.id).update({
        "illness_severity": None, "priority": "CRITICAL", "responsible_id": ward.ids[who],
        "follow_up_deadline": datetime.utcnow() + timedelta(days=400),
        "diagnosis_summary": "Something else entirely.", "accepted_at": datetime.utcnow(),
    }, synchronize_session=False)
    db_session.commit()

    assert answers() == before


def test_every_change_of_a_shift_handover_hides_it_too(client, db_session):
    ward, url, stub, others = shift_with_a_check(client, db_session, "sender")
    call = lambda path, body: ward.call("sender", "POST", f"/shift-sessions{path}", body)
    inside = url.removeprefix("/shift-sessions")
    receiver = {"receiver_id": ward.ids["receiver"]}

    pages = [ok(call(f"{inside}/patients", {"patient_ids": ward.patients[3:4]})),
             ok(call(f"{inside}/take-out", {"handoff_id": others[1].rsplit("/", 1)[1]})),
             ok(call("", {**receiver, "patient_ids": ward.patients[4:]}), 201)]
    assert [p["locked"] for p in pages] == [[stub], [stub], []]
    assert SECRET not in str(pages)

    for path, body in (
            (f"{inside}/take-out", {"handoff_id": stub["id"]}), (f"{inside}/end", {}),
            (f"{inside}/patients", {"patient_ids": ward.patients[:1]}),
            ("", {**receiver, "patient_ids": [ward.patients[0]]})):
        response = call(path, body)
        assert (response.status_code, response.json()["details"]) == (
            423, {"check_id": stub["check_id"]}), response.text

    # the other one reads on, and an answer to the check gives the page back
    assert ward.page(url, "receiver")["locked"] == []
    assert ward.page(url, "receiver")["done"] == 1
    ok(ward.call("sender", "POST", f"/checks/{stub['check_id']}/reopen"))
    page = ward.page(url)
    assert (page["locked"], page["done"]) == ([], 1)
    assert SECRET in str(page)


def test_the_receiver_cannot_end_what_a_check_hides(client, db_session):
    ward, url, stub, others = shift_with_a_check(client, db_session, "receiver")

    response = ward.end(url, "receiver")

    assert (response.status_code, response.json()["details"]) == (423, {"check_id": stub["check_id"]})
    # the sender is told who is left, as always
    left = ward.end(url).json()
    assert left["error"] == "SESSION_NOT_FINISHED" and stub["id"] in left["details"]["handoff_ids"]


def test_several_locked_handoffs_of_a_shift_are_ordered_by_id(client, db_session):
    ward, url, stub, others = shift_with_a_check(client, db_session, "receiver")
    ok(ward.call("receiver", "POST", f"{others[0]}/checks"))

    page = ward.page(url, "receiver")

    assert [e["id"] for e in page["locked"]] == sorted([stub["id"], others[0].rsplit("/", 1)[1]])
    assert [f"/handoffs/{h['id']}" for h in page["items"]] == others[1:]
