"""Shift handover: several patients, one session, a handoff and a check for each."""

import pytest
from sqlalchemy import event

from app.models.audit_log import AuditLog
from app.models.handoff import Handoff
from app.models.patient import Patient
from app.models.shift_session import ShiftSession
from tests import helpers
from tests.integration.common import FACTS, ok, refused
from tests.shift import ShiftWard

FORBIDDEN = (403, "INSUFFICIENT_PERMISSIONS")


@pytest.fixture
def ward(client, db_session):
    return ShiftWard(client, db_session)


def nothing_was_made(ward) -> bool:
    ward.db.expire_all()
    return ward.db.query(ShiftSession).count() == 0 and ward.db.query(Handoff).count() == 0


# ── starting ─────────────────────────────────────────────────────────────────

def test_a_session_is_one_empty_draft_for_each_patient(ward):
    page = ok(ward.begin(), 201)

    assert {k: page[k] for k in ("ward_id", "ward_name", "sender_id", "sender_name", "receiver_id",
                                 "receiver_name", "ended_at", "version", "total", "done")} == {
        "ward_id": ward.wards["Ward 4"], "ward_name": "Ward 4", "sender_id": ward.ids["sender"],
        "sender_name": "sender", "receiver_id": ward.ids["receiver"], "receiver_name": "receiver",
        "ended_at": None, "version": 1, "total": 3, "done": 0}
    assert page["started_at"].endswith("Z")
    assert (page["locked"], page["taken_out"]) == ([], [])
    assert {h["patient_id"] for h in page["items"]} == set(ward.patients)
    for entry in page["items"]:
        assert (entry["session_id"], entry["status"], entry["created_by"], entry["assigned_to"]) == (
            page["id"], "DRAFT", ward.ids["sender"], ward.ids["receiver"])
        draft = ward.handoff(f"/handoffs/{entry['id']}")
        assert (draft["diagnosis_summary"], draft["follow_up_deadline"], draft["facts"],
                draft["priority"], draft["illness_severity"], draft["allergy_status"]) == (
            "", None, [], "MEDIUM", None, "UNKNOWN")
        assert ward.items(f"/handoffs/{entry['id']}") == {}


def test_nothing_is_copied_from_an_earlier_handoff(ward):
    ward.patient_id = ward.patients[0]
    earlier = ward.start([ward.patients[0]])
    ward.send(ward.draft_of(earlier, ward.patients[0]))
    ward.override(ward.draft_of(earlier, ward.patients[0]))
    ok(ward.end(earlier))

    draft = ward.handoff(ward.draft_of(ward.start([ward.patients[0]]), ward.patients[0]))

    assert (draft["diagnosis_summary"], draft["facts"], draft["allergy_status"]) == ("", [], "UNKNOWN")


def test_the_gate_stops_an_empty_draft(ward):
    draft = ward.draft_of(ward.start(), ward.patients[0])

    refused(ward.call("sender", "POST", f"{draft}/submit", {}), 409, "HANDOFF_NOT_READY")


def test_the_start_is_recorded_and_so_is_each_draft(ward):
    page = ok(ward.begin(), 201)

    log = ward.db.query(AuditLog).filter(AuditLog.entity_id == page["id"]).one()
    assert (log.entity_type, log.action.value, log.user_id) == (
        "SHIFT_SESSION", "SESSION_START", ward.ids["sender"])
    assert log.new_values["patient_ids"] == ward.patients
    assert set(log.new_values["handoff_ids"]) == {h["id"] for h in page["items"]}
    created = ward.db.query(AuditLog).filter(
        AuditLog.entity_type == "HANDOFF", AuditLog.action == "CREATE")
    assert {c.entity_id for c in created} == {h["id"] for h in page["items"]}


@pytest.mark.parametrize("refusal", ["other ward", "no ward", "unknown", "held elsewhere", "locked"])
def test_when_the_last_patient_is_refused_nothing_is_made(ward, refusal):
    """One transaction: no session and no draft."""
    good, last = ward.patients[:2], ward.patients[2]
    before = 0
    if refusal == "other ward":
        ward.move_patient(last, "Ward 5")
    elif refusal == "no ward":
        ward.move_patient(last, None)
    elif refusal == "unknown":
        last = "nobody"
    elif refusal == "held elsewhere":
        ward.start([last])
        before = 1
    elif refusal == "locked":
        checked = ward.start([last], who="receiver", to="sender")
        handoff = f"/handoffs/{ward.page(checked)['items'][0]['id']}"
        ok(ward.call("receiver", "PATCH", handoff, {
            "diagnosis_summary": "Pneumonia.", "illness_severity": "WATCHER", "facts": FACTS,
            "allergy_status": "HAS_ALLERGIES", "follow_up_deadline": helpers.future()}))
        ok(helpers.submit(ward.client, handoff, ward.heads["receiver"]))
        ok(ward.call("sender", "POST", f"{handoff}/checks"))
        before = 1

    status, code = {"held elsewhere": (409, "ALREADY_IN_SESSION"),
                    "locked": (423, "CHECK_IN_PROGRESS")}.get(refusal, FORBIDDEN)
    details = refused(ward.begin([*good, last]), status, code)

    if refusal == "held elsewhere":
        assert details == {"patient_ids": [last]}
    ward.db.expire_all()
    assert ward.db.query(ShiftSession).count() == before
    assert ward.db.query(Handoff).count() == before
    assert ward.db.query(AuditLog).filter(AuditLog.action == "SESSION_START").count() == before


@pytest.mark.parametrize("who", ["loose", "stranger", "admin"])
def test_who_may_not_start_one_here(ward, who):
    """Without a ward nobody may, and nobody for the patients of another ward."""
    refused(ward.begin(who=who), *FORBIDDEN)
    assert nothing_was_made(ward)


def test_no_ward_is_no_ward_to_share(ward):
    """Sender, receiver and patient without a ward have nothing in common."""
    ward.move("receiver", None)
    refused(ward.begin(), 422, "INVALID_RECEIVER")
    for patient_id in ward.patients:
        ward.move_patient(patient_id, None)

    refused(ward.begin(who="loose"), *FORBIDDEN)
    refused(ward.call("loose", "GET", "/shift-sessions/candidates"), *FORBIDDEN)
    ward.move("receiver", "Ward 4")
    refused(ward.begin(), *FORBIDDEN)
    assert ok(ward.call("sender", "GET", "/shift-sessions/candidates"))["total"] == 0
    assert nothing_was_made(ward)


@pytest.mark.parametrize("to", ["sender", "stranger", "loose", "admin"])
def test_the_receiver_is_somebody_else_of_the_ward(ward, to):
    refused(ward.begin(to=to), 422, "INVALID_RECEIVER")
    assert nothing_was_made(ward)


def test_the_receiver_is_known_and_active(ward):
    ward.ids["ghost"] = "nobody"
    refused(ward.begin(to="ghost"), 404, "USER_NOT_FOUND")
    ok(ward.call("admin", "PATCH", f"/users/{ward.ids['receiver']}", {"is_active": False}))
    refused(ward.begin(), 422, "INVALID_RECEIVER")
    assert nothing_was_made(ward)


@pytest.mark.parametrize("patient_ids", [[], ["x"] * 2, [str(n) for n in range(61)], None])
def test_one_to_sixty_different_patients(ward, patient_ids):
    body = {"receiver_id": ward.ids["receiver"], "patient_ids": patient_ids}
    assert ward.call("sender", "POST", "/shift-sessions", body).status_code == 422


def test_a_second_click_makes_no_second_session(ward):
    ward.start()

    details = refused(ward.begin(), 409, "ALREADY_IN_SESSION")

    assert details == {"patient_ids": ward.patients}
    assert ward.db.query(ShiftSession).count() == 1
    assert ward.db.query(Handoff).count() == 3
    # another sender may hand the same patient over: it is their own open session that counts
    ok(ward.begin([ward.patients[0]], who="colleague"), 201)


# ── who sees it ──────────────────────────────────────────────────────────────

def test_who_may_open_and_change_it(ward):
    url = ward.start()

    for who in ("sender", "receiver", "admin"):
        assert ward.page(url, who)["total"] == 3
    for who in ("colleague", "stranger", "loose"):
        refused(ward.call(who, "GET", url), *FORBIDDEN)
        refused(ward.end(url, who), *FORBIDDEN)
    for who in ("receiver", "admin", "colleague"):
        refused(ward.call(who, "POST", f"{url}/patients", {"patient_ids": ["x"]}), *FORBIDDEN)
        refused(ward.call(who, "POST", f"{url}/take-out", {"handoff_id": "x"}), *FORBIDDEN)
    refused(ward.call("admin", "GET", "/shift-sessions/none"), 404, "SHIFTSESSION_NOT_FOUND")


def test_the_list_of_sessions(ward):
    first = ward.start(ward.patients[:1])
    ok(ward.call("sender", "POST", f"{first}/take-out",
                 {"handoff_id": ward.draft_of(first, ward.patients[0]).rsplit("/", 1)[1]}))
    ok(ward.end(first))
    second = ward.start(ward.patients[:2])
    ids = [second.rsplit("/", 1)[1], first.rsplit("/", 1)[1]]

    def listed(who, query=""):
        page = ok(ward.call(who, "GET", f"/shift-sessions{query}"))
        assert page["total"] == len(page["items"])
        return [s["id"] for s in page["items"]]

    for who in ("sender", "receiver", "admin"):
        assert listed(who) == ids
        assert listed(who, "?open=true") == ids[:1]
        assert listed(who, "?open=false") == ids[1:]
    assert listed("colleague") == listed("loose") == []
    page = ok(ward.call("sender", "GET", "/shift-sessions?limit=1&offset=1"))
    assert (page["total"], [s["id"] for s in page["items"]]) == (2, ids[1:])
    one = {k: v for k, v in ward.page(second).items() if k not in ("items", "locked", "taken_out")}
    assert ok(ward.call("sender", "GET", "/shift-sessions?limit=1"))["items"] == [one]


# ── candidates ───────────────────────────────────────────────────────────────

def candidates(ward, who="sender", query="") -> dict:
    return ok(ward.call(who, "GET", f"/shift-sessions/candidates{query}"))


def held(ward, who="sender") -> list:
    return [c["id"] for c in candidates(ward, who)["items"] if c["held"]]


def test_candidates_are_the_patients_of_the_ward_with_mine_first(ward):
    ward.move_patient(ward.patients[1], "Ward 5")
    mine = ward.patient(50, by="sender")
    url = ward.start([ward.patients[0]])

    page = candidates(ward)

    assert [c["id"] for c in page["items"]] == [mine, ward.patients[0], ward.patients[2]]
    assert page["items"][0] == {
        "id": mine, "name": "Synthetic Patient 50", "mrn": "MRN-S50", "date_of_birth": None,
        "held": True, "session_id": None}
    assert page["items"][1]["session_id"] == url.rsplit("/", 1)[1]
    assert candidates(ward, "receiver")["items"][1]["session_id"] is None  # it is not theirs
    assert [c["id"] for c in candidates(ward, query="?q=s02")["items"]] == [ward.patients[2]]
    second = candidates(ward, query="?limit=1&offset=1")
    assert (second["total"], [c["id"] for c in second["items"]]) == (3, [ward.patients[0]])
    refused(ward.call("loose", "GET", "/shift-sessions/candidates"), *FORBIDDEN)


def test_who_holds_a_patient_is_who_accepted_last(ward):
    patient_id = ward.patients[0]
    assert patient_id in held(ward, "colleague")  # created it, and nobody accepted anything

    url = ward.start([patient_id])
    handoff = ward.draft_of(url, patient_id)
    ward.send(handoff)
    assert patient_id in held(ward, "colleague")
    ward.take_over(handoff)
    assert held(ward, "receiver") == [patient_id]
    assert patient_id not in held(ward, "colleague")

    # resolving an escalation clears accepted_at, and the receiver stays responsible
    ok(ward.call("sender", "POST", f"{handoff}/escalate", {"reason": "Worse"}))
    ok(ward.call("sender", "POST", f"{handoff}/resolve-escalation", {"action_taken": "Seen"}))
    assert ward.handoff(handoff)["accepted_at"] is None
    assert held(ward, "receiver") == [patient_id]

    ok(ward.call("admin", "POST", f"{handoff}/reassign", {"to": ward.ids["sender"], "reason": "Cover"}))
    assert held(ward, "sender") == [patient_id]
    assert held(ward, "receiver") == []


# ── adding and taking out ────────────────────────────────────────────────────

def test_a_patient_is_added_late(ward):
    url = ward.start(ward.patients[:2])

    page = ok(ward.call("sender", "POST", f"{url}/patients",
                        {"patient_ids": ward.patients[2:], "expected_version": 1}))

    assert (page["total"], page["version"]) == (3, 2)
    assert ward.page(url, "receiver")["total"] == 3
    log = ward.db.query(AuditLog).filter(AuditLog.action == "SESSION_ADD").one()
    assert log.new_values["patient_ids"] == ward.patients[2:]
    refused(ward.call("sender", "POST", f"{url}/patients", {"patient_ids": ward.patients[:1]}),
            409, "ALREADY_IN_SESSION")
    refused(ward.call("sender", "POST", f"{url}/patients",
                      {"patient_ids": ward.patients[:1], "expected_version": 1}),
            409, "VERSION_CONFLICT")
    assert ward.page(url)["version"] == 2  # a refused change leaves the version alone


def test_adding_follows_the_rules_of_starting(ward):
    url = ward.start(ward.patients[:1])
    add = lambda: ward.call("sender", "POST", f"{url}/patients", {"patient_ids": ward.patients[1:2]})

    ward.move_patient(ward.patients[1], "Ward 5")
    refused(add(), *FORBIDDEN)
    ward.move_patient(ward.patients[1], "Ward 4")
    ward.move("receiver", "Ward 5")
    refused(add(), 422, "INVALID_RECEIVER")
    ward.move("receiver", "Ward 4")
    ward.move("sender", "Ward 5")
    refused(add(), *FORBIDDEN)
    ward.move("sender", None)
    refused(add(), *FORBIDDEN)
    assert ward.page(url)["total"] == 1
    ward.move("sender", "Ward 4")
    assert ok(add())["total"] == 2


def test_every_entry_says_the_mrn_of_its_patient(ward):
    url = ward.start()
    mrns = dict(ward.db.query(Patient.id, Patient.mrn).all())
    for path in (url, "/handoffs"):
        items = ward.page(path)["items"]
        assert len(items) == 3
        assert [h["patient_mrn"] for h in items] == [mrns[h["patient_id"]] for h in items]


def test_a_draft_is_taken_out_and_stays_a_draft(ward):
    url = ward.start()
    draft = ward.draft_of(url, ward.patients[0])
    draft_id = draft.rsplit("/", 1)[1]
    to_colleague = {"assigned_to": ward.ids["colleague"]}
    refused(ward.call("sender", "PATCH", draft, to_colleague), 409, "HANDOFF_IN_SESSION")
    # the same receiver is no change
    ok(ward.call("sender", "PATCH", draft, {"assigned_to": ward.ids["receiver"]}))

    page = ok(ward.call("sender", "POST", f"{url}/take-out", {"handoff_id": draft_id}))

    mrns = dict(ward.db.query(Patient.id, Patient.mrn).all())
    assert page["taken_out"] == [{"handoff_id": draft_id, "patient_name": "Synthetic Patient 00",
                                  "patient_mrn": mrns[ward.patients[0]]}]
    assert (page["total"], page["version"]) == (2, 2)
    assert draft_id not in {h["id"] for h in page["items"]}
    alone = ward.handoff(draft)
    assert (alone["status"], alone["session_id"], alone["responsible_id"]) == (
        "DRAFT", None, ward.ids["sender"])
    ok(ward.call("sender", "PATCH", draft, to_colleague))
    log = ward.db.query(AuditLog).filter(AuditLog.action == "SESSION_TAKE_OUT").one()
    assert log.new_values == {"patient_ids": ward.patients[:1], "handoff_ids": [draft_id]}
    # twice is once, and the patient can come back with a new draft
    refused(ward.call("sender", "POST", f"{url}/take-out", {"handoff_id": draft_id}),
            404, "HANDOFF_NOT_FOUND")
    again = ok(ward.call("sender", "POST", f"{url}/patients", {"patient_ids": ward.patients[:1]}))
    assert (again["total"], len(again["taken_out"])) == (3, 1)


def test_only_a_draft_of_this_session_is_taken_out(ward):
    url = ward.start(ward.patients[:1])
    other = ward.start(ward.patients[1:2])
    sent = ward.draft_of(url, ward.patients[0])
    ward.send(sent)
    take = lambda handoff: ward.call(
        "sender", "POST", f"{url}/take-out", {"handoff_id": handoff.rsplit("/", 1)[1]})

    refused(take(sent), 409, "INVALID_STATE_TRANSITION")
    refused(take(ward.draft_of(other, ward.patients[1])), 404, "HANDOFF_NOT_FOUND")
    ward.send_back(sent)
    assert ok(take(sent))["total"] == 0


# ── ending ───────────────────────────────────────────────────────────────────

def test_what_counts_as_done(ward):
    url = ward.start()
    accepted, overridden, returned = (ward.draft_of(url, p) for p in ward.patients)
    done = lambda: ward.page(url)["done"]
    unfinished = lambda: refused(ward.end(url), 409, "SESSION_NOT_FINISHED")["handoff_ids"]
    ids = lambda *urls: sorted(u.rsplit("/", 1)[1] for u in urls)

    assert (done(), unfinished()) == (0, ids(accepted, overridden, returned))
    for handoff in (accepted, overridden, returned):
        ward.send(handoff)
    assert (done(), unfinished()) == (0, ids(accepted, overridden, returned))

    ward.take_over(accepted)
    assert (done(), unfinished()) == (1, ids(overridden, returned))
    ok(ward.call("sender", "POST", f"{overridden}/escalate", {"reason": "Worse"}))
    assert done() == 1
    ward.override(overridden)
    ward.send_back(returned)
    assert done() == 3

    # sent again, it waits again
    ward.submit(returned)
    assert (done(), unfinished()) == (2, ids(returned))
    ward.send_back(returned)
    ok(ward.call("receiver", "POST", f"{accepted}/complete"))
    page = ok(ward.end(url, "receiver", expected_version=1))
    assert (page["done"], page["total"], page["version"]) == (3, 3, 2)
    assert page["ended_at"].endswith("Z")
    by_patient = {h["patient_id"]: h["responsible_name"] for h in page["items"]}
    assert by_patient == dict(zip(ward.patients, ("receiver", "receiver", "sender")))
    log = ward.db.query(AuditLog).filter(AuditLog.action == "SESSION_END").one()
    assert (log.user_id, set(log.new_values["patient_ids"])) == (
        ward.ids["receiver"], set(ward.patients))


def test_an_ended_session_does_not_change(ward):
    url = ward.start(ward.patients[:1])
    draft = ward.draft_of(url, ward.patients[0])
    ward.send(draft)
    ward.send_back(draft)
    ok(ward.end(url))

    for path, body in (("patients", {"patient_ids": ward.patients[1:]}), ("end", {}),
                       ("end", {"expected_version": 1}),
                       ("take-out", {"handoff_id": draft.rsplit("/", 1)[1]})):
        refused(ward.call("sender", "POST", f"{url}/{path}", body), 409, "SESSION_ENDED")

    # the handoff goes on as usual, and says where it was written
    ward.submit(draft)
    assert ward.page(url)["done"] == 0
    assert ward.handoff(draft)["session_id"] == url.rsplit("/", 1)[1]
    ok(ward.begin(ward.patients[:1]), 201)


def test_a_new_receiver_after_the_end_is_no_way_back_in(ward):
    """The old receiver of a returned draft may not open it any more, here either."""
    url = ward.start(ward.patients[:2])
    kept, moved = (ward.draft_of(url, p) for p in ward.patients[:2])
    for handoff in (kept, moved):
        ward.send(handoff)
    ward.take_over(kept)
    ward.send_back(moved)
    ok(ward.end(url))
    ward.fill(moved, diagnosis_summary="Written for somebody else.",
              assigned_to=ward.ids["colleague"])

    refused(ward.call("receiver", "GET", moved), *FORBIDDEN)
    page = ward.page(url, "receiver")
    assert [f"/handoffs/{h['id']}" for h in page["items"]] == [kept]
    assert (page["total"], page["done"]) == (1, 1)
    assert "somebody else" not in str(page)
    for who in ("sender", "admin"):
        assert (ward.page(url, who)["total"], len(ward.page(url, who)["items"])) == (2, 2)


def test_an_empty_session_can_end(ward):
    url = ward.start(ward.patients[:1])
    ok(ward.call("sender", "POST", f"{url}/take-out", {
        "handoff_id": ward.draft_of(url, ward.patients[0]).rsplit("/", 1)[1]}))

    page = ok(ward.end(url, "admin"))

    assert (page["total"], page["done"], page["items"]) == (0, 0, [])


def test_an_old_version_is_refused(ward):
    url = ward.start(ward.patients[:2])
    draft_id = ward.page(url)["items"][0]["id"]
    ok(ward.call("sender", "POST", f"{url}/patients", {"patient_ids": ward.patients[2:]}))

    for path, body in (("patients", {"patient_ids": ward.patients[2:]}), ("end", {}),
                       ("take-out", {"handoff_id": draft_id})):
        details = refused(ward.call("sender", "POST", f"{url}/{path}", {**body, "expected_version": 1}),
                          409, "VERSION_CONFLICT")
        assert details["current_version"] == 2


# ── a whole ward ─────────────────────────────────────────────────────────────

def test_a_shift_of_twenty_patients(client, db_session):
    """19 at the start and one added late; one override, one return, 18 passed checks."""
    ward = ShiftWard(client, db_session, patients=20)
    url = ward.start(ward.patients[:19])
    handoffs = {}

    def same_order() -> dict:
        """The page is in the order of sort=urgent, for both of them."""
        pages = [ward.page(url, who) for who in ("sender", "receiver")]
        for who, page in zip(("sender", "receiver"), pages):
            listed = ok(ward.call(who, "GET", "/handoffs?sort=urgent&limit=100"))
            assert [h["id"] for h in page["items"]] == [h["id"] for h in listed["items"]]
        assert [h["id"] for h in pages[0]["items"]] == [h["id"] for h in pages[1]["items"]]
        return pages[0]

    severities = ("STABLE", "UNSTABLE", "WATCHER")
    for number, patient_id in enumerate(ward.patients[:19]):
        handoffs[patient_id] = ward.draft_of(url, patient_id)
        ward.send(handoffs[patient_id], severities[number % 3], days=1 + number % 5)
    page = same_order()
    assert [h["illness_severity"] for h in page["items"]] == (
        ["UNSTABLE"] * 6 + ["WATCHER"] * 6 + ["STABLE"] * 7)

    overridden, returned, late = ward.patients[4], ward.patients[7], ward.patients[19]
    for patient_id in ward.patients[:4]:
        ward.take_over(handoffs[patient_id])
    ward.override(handoffs[overridden])
    assert same_order()["done"] == 5
    ward.send_back(handoffs[returned])
    assert same_order()["done"] == 6

    ok(ward.call("sender", "POST", f"{url}/patients", {"patient_ids": [late]}))
    page = same_order()
    assert (page["total"], page["done"], page["items"][-1]["patient_id"]) == (20, 6, late)
    handoffs[late] = ward.draft_of(url, late)
    ward.send(handoffs[late], "UNSTABLE", days=1)
    # a severity that is set moves the patient
    assert late in {h["patient_id"] for h in same_order()["items"][:7]}

    for patient_id in ward.patients:
        if patient_id in (*ward.patients[:5], returned):
            continue
        assert "handoff_ids" in refused(ward.end(url), 409, "SESSION_NOT_FINISHED")
        ward.take_over(handoffs[patient_id])
    assert same_order()["done"] == 20

    page = ok(ward.end(url))
    assert (page["total"], page["done"], len(page["items"])) == (20, 20, 20)
    responsible = {h["patient_id"]: h["responsible_name"] for h in page["items"]}
    assert responsible == {p: "sender" if p == returned else "receiver" for p in ward.patients}
    overrides = [h["patient_id"] for h in page["items"] if h["override"]]
    assert overrides == [overridden]
    assert [h["patient_id"] for h in page["items"] if h["returned"]] == [returned]


def test_reading_takes_as_many_queries_for_five_patients_as_for_twenty(client, db_session, db_engine):
    ward = ShiftWard(client, db_session, patients=25)
    small, large = ward.start(ward.patients[:5]), ward.start(ward.patients[5:])
    for url in (small, large):  # the same mix in both, and something taken out
        page = ward.page(url)
        waiting, returned, escalated, accepted, *rest = (f"/handoffs/{h['id']}" for h in page["items"])
        for handoff in (waiting, returned, escalated, accepted, *rest[1:]):
            ward.send(handoff)
        ward.send_back(returned)
        ok(ward.call("sender", "POST", f"{escalated}/escalate", {"reason": "Worse"}))
        ward.override(accepted)
        extra = ward.patient(80 if url == small else 81)
        ok(ward.call("sender", "POST", f"{url}/patients", {"patient_ids": [extra]}))
        ok(ward.call("sender", "POST", f"{url}/take-out",
                     {"handoff_id": ward.draft_of(url, extra).rsplit("/", 1)[1]}))

    def queries(path):
        statements = []
        record = lambda *args: statements.append(args[2])
        db_session.expire_all()
        event.listen(db_engine, "before_cursor_execute", record)
        try:
            page = ok(ward.call("sender", "GET", path))
        finally:
            event.remove(db_engine, "before_cursor_execute", record)
        return page, len(statements)

    five, few = queries(small)
    twenty, many = queries(large)
    assert (five["total"], twenty["total"]) == (5, 20)
    assert few == many

    # the list: one session of five, one of twenty, both, and more of them
    counts = {queries(f"/shift-sessions?limit={n}&offset={o}")[1] for n, o in ((1, 0), (1, 1), (2, 0))}
    assert len(counts) == 1
    assert queries("/shift-sessions/candidates?limit=5")[1] == queries(
        "/shift-sessions/candidates?limit=20")[1]


def test_the_sender_cannot_finish_alone(ward):
    """Done is what the receiver decided. A handoff its sender pulled back is waiting again."""
    url = ward.start(ward.patients[:1])
    draft = ward.draft_of(url, ward.patients[0])
    pull_back = lambda: ok(ward.call("sender", "POST", f"{draft}/return", {"reason": "Not ready"}))
    waiting = {"handoff_ids": [draft.rsplit("/", 1)[1]]}

    ward.send(draft)
    pull_back()
    assert ward.page(url)["done"] == 0
    assert refused(ward.end(url), 409, "SESSION_NOT_FINISHED") == waiting

    # the last return counts, not an earlier one of the receiver
    ward.submit(draft)
    ward.send_back(draft)
    assert ward.page(url)["done"] == 1
    ward.submit(draft)
    pull_back()
    assert ward.page(url)["done"] == 0
    assert refused(ward.end(url), 409, "SESSION_NOT_FINISHED") == waiting


def test_sixty_patients_are_the_limit_of_a_session_and_not_of_a_call(ward, monkeypatch):
    monkeypatch.setattr("app.services.shift_service.MAX_PATIENTS", 2)
    url = ward.start(ward.patients[:1])
    add = lambda *ids: ward.call("sender", "POST", f"{url}/patients", {"patient_ids": list(ids)})

    assert refused(add(*ward.patients[1:]), 409, "SESSION_FULL") == {"limit": 2, "total": 1}
    assert ward.page(url)["total"] == 1
    ok(add(ward.patients[1]))
    refused(add(ward.patients[2]), 409, "SESSION_FULL")


def test_what_was_taken_out_is_named_only_to_who_may_still_see_it(ward):
    url = ward.start(ward.patients[:2])
    moved = ward.draft_of(url, ward.patients[0])
    ok(ward.call("sender", "POST", f"{url}/take-out", {"handoff_id": moved.rsplit("/", 1)[1]}))
    assert len(ward.page(url, "receiver")["taken_out"]) == 1
    ward.fill(moved, assigned_to=ward.ids["colleague"])

    refused(ward.call("receiver", "GET", moved), *FORBIDDEN)
    assert ward.page(url, "receiver")["taken_out"] == []
    assert len(ward.page(url)["taken_out"]) == 1
