"""Shift handovers and wards with a second writer between any two statements of a request."""

import json

import pytest

from app.dependencies import CurrentUser
from app.models.handoff import Handoff
from app.models.patient import Patient
from app.services.check_service import CheckService
from app.services.escalation_service import EscalationService
from app.services.handoff_service import HandoffService
from app.services.shift_service import ShiftService
from app.services.user_service import UserService
from tests import helpers
from tests.integration.common import ok
from tests.shift import ShiftWard
from tests.test_race_regressions import attempt, lab  # noqa: F401

OVERRIDE = {"override": True, "reason": "Race test override"}


@pytest.fixture
def ward(lab):
    db = lab.sessions()
    yield ShiftWard(lab.client, db)
    db.close()


def every_moment(lab, request, other):
    """`request` once for each statement it runs, with `other` from a second session just before
    that statement. Yields (response, whether the other one was saved)."""
    template = lab.save()
    for at in range(1, 400):
        lab.restore(template)
        saved = []
        lab.arm(at, lambda: saved.append(attempt(lab.sessions, other)))
        response = request()
        if lab.before is not None:  # the request ran fewer statements than that
            lab.before = None
            break
        yield response, saved[0]
    lab.restore(template)


def outcomes(pairs) -> set:
    return {(response.status_code, saved) for response, saved in pairs}


def me(ward, name: str) -> CurrentUser:
    return CurrentUser(ward.ids[name], f"{name}@example.com", "nurse", ward.wards["Ward 4"])


def test_two_starts_at_once_make_one_session(lab, ward):
    patients = ward.patients[:2]
    again = lambda db: ShiftService(db).start(me(ward, "sender"), ward.ids["receiver"], patients[1:])
    seen = set()

    for response, saved in every_moment(lab, lambda: ward.begin(patients), again):
        seen.add((response.status_code, saved))
        assert lab.sql("SELECT count(*) FROM shift_sessions") == [(1,)]
        drafts = lab.sql("SELECT count(*) FROM handoffs WHERE patient_id = ?", patients[1])
        assert drafts == [(1,)]
        if saved:
            assert response.json()["details"] == {"patient_ids": patients[1:]}
            # nothing is left of the refused start, not even for the patient that was free
            assert lab.sql("SELECT count(*) FROM handoffs") == [(1,)]

    assert seen == {(409, True), (201, False)}


def test_two_adds_at_once_make_one_draft(lab, ward):
    url = ward.start(ward.patients[:1])
    session_id, late = url.rsplit("/", 1)[1], ward.patients[2:]

    def again(db):
        service = ShiftService(db)
        service.add(service.require_session(session_id), late)

    request = lambda: ward.call("sender", "POST", f"{url}/patients", {"patient_ids": late})
    seen = set()
    for response, saved in every_moment(lab, request, again):
        seen.add((response.status_code, saved))
        assert lab.sql("SELECT count(*) FROM handoffs WHERE patient_id = ?", late[0]) == [(1,)]
    assert seen == {(409, True), (200, False)}


def unfinished(lab) -> list:
    """Handoffs in an ended session that are not accepted, overridden or returned."""
    return lab.sql(
        "SELECT h.id, h.status FROM handoffs h JOIN shift_sessions s ON s.id = h.session_id "
        "WHERE s.ended_at IS NOT NULL AND h.status NOT IN ('ACCEPTED', 'COMPLETED') AND NOT "
        "(h.status = 'DRAFT' AND EXISTS (SELECT 1 FROM audit_logs a WHERE a.entity_id = h.id "
        "AND a.action = 'RETURN'))")


@pytest.mark.parametrize("change", ["accept", "return", "send again", "escalate", "add"])
def test_ending_while_somebody_acts(lab, ward, change):
    """Whatever comes first, an ended session holds no patient who is still waiting."""
    url = ward.start(ward.patients[:2])
    session_id = url.rsplit("/", 1)[1]
    first, second = (ward.draft_of(url, p) for p in ward.patients[:2])
    for handoff in (first, second):
        ward.send(handoff)
    ward.override(first)
    if change not in ("accept", "return"):
        ward.send_back(second)
    first_id, second_id = (h.rsplit("/", 1)[1] for h in (first, second))

    def act(db):
        if change == "accept":
            HandoffService(db).accept_handoff(second_id, ward.ids["receiver"], **OVERRIDE)
        elif change == "return":
            HandoffService(db).return_handoff(second_id, ward.ids["receiver"], "Wrong dose")
        elif change == "send again":
            HandoffService(db).submit_handoff(second_id, ward.ids["sender"], acknowledgements=[
                (w["code"], w["field"], "Checked for this test")
                for w in HandoffService(db).findings(db.get(Handoff, second_id))[1]])
        elif change == "escalate":
            EscalationService(db).escalate_handoff(first_id, "MANUAL", "Worse", ward.ids["sender"])
        else:
            service = ShiftService(db)
            service.add(service.require_session(session_id), ward.patients[2:])

    seen = set()
    for response, saved in every_moment(lab, lambda: ward.end(url), act):
        seen.add((response.status_code, saved))
        assert unfinished(lab) == []
        ended = lab.sql("SELECT ended_at IS NOT NULL FROM shift_sessions") == [(1,)]
        assert ended == (response.status_code == 200)

    finishes = change in ("accept", "return")
    assert seen == ({(200, True), (409, False)} if finishes else {(409, True), (200, False)})


@pytest.mark.parametrize("path", ["patients", "take-out"])
def test_changing_while_it_ends(lab, ward, path):
    url = ward.start(ward.patients[:1])
    session_id, draft = url.rsplit("/", 1)[1], ward.draft_of(url, ward.patients[0])
    ward.send(draft)
    ward.send_back(draft)
    body = {"patient_ids": ward.patients[1:2]} if path == "patients" else {
        "handoff_id": draft.rsplit("/", 1)[1]}

    def end(db):
        service = ShiftService(db)
        service.end(service.require_session(session_id), ward.ids["receiver"])

    seen = set()
    for response, saved in every_moment(
            lab, lambda: ward.call("sender", "POST", f"{url}/{path}", body), end):
        seen.add((response.status_code, saved))
        assert unfinished(lab) == []
        assert response.status_code == 200 or response.json()["error"] in (
            "SESSION_ENDED", "VERSION_CONFLICT")
    assert seen == {(409, True), (200, False)}


def test_a_patient_is_not_taken_out_and_sent_at_once(lab, ward):
    url = ward.start(ward.patients[:1])
    draft = ward.draft_of(url, ward.patients[0])
    draft_id = draft.rsplit("/", 1)[1]
    ward.fill(draft)
    warnings = [(w["code"], w["field"], "Checked for this test") for w in ward.client.post(
        f"{draft}/readiness-check", headers=ward.heads["sender"]).json()["warnings"]]
    send = lambda db: HandoffService(db).submit_handoff(
        draft_id, ward.ids["sender"], acknowledgements=warnings)

    seen = set()
    for response, saved in every_moment(lab, lambda: ward.call(
            "sender", "POST", f"{url}/take-out", {"handoff_id": draft_id}), send):
        seen.add((response.status_code, saved))
        [(status, session_id)] = lab.sql("SELECT status, session_id FROM handoffs")
        assert status == "DRAFT" or session_id is not None
    assert seen == {(409, True), (200, False)}


@pytest.mark.parametrize("who", ["sender", "receiver", "patient", "check"])
def test_a_start_is_decided_on_the_wards_of_that_moment(lab, ward, who):
    if who == "check":  # the sender receives another handoff about the same patient
        made = ward.start(ward.patients[:1], who="receiver", to="sender")
        handoff_id = ward.page(made, "receiver")["items"][0]["id"]
        with lab.sessions() as db:
            row = db.get(Handoff, handoff_id)
            row.status, row.illness_severity, row.diagnosis_summary = (
                "PENDING_REVIEW", "STABLE", "Synthetic.")
            db.commit()

    def move(db):
        if who == "patient":
            db.get(Patient, ward.patients[0]).ward_id = None
        elif who == "check":
            CheckService(db).start(db.get(Handoff, handoff_id), ward.ids["sender"])
        else:
            UserService(db).update_user(ward.ids[who], ward.ids["admin"], ward_id=None)

    refusal = {"receiver": 422, "check": 423}.get(who, 403)
    request = lambda: ward.begin(ward.patients[:1])
    assert outcomes(every_moment(lab, request, move)) == {(refusal, True), (201, False)}


@pytest.mark.parametrize("ward_now", [None, "Ward 5"])
def test_a_nurse_who_is_moved_while_adding_a_patient(lab, ward, ward_now):
    now = ward.wards.get(ward_now)
    move = lambda db: UserService(db).update_user(ward.ids["sender"], ward.ids["admin"], ward_id=now)
    request = lambda: ward.call("sender", "POST", "/patients", helpers.patient_body("MRN-RACE"))

    seen = set()
    for response, saved in every_moment(lab, request, move):
        seen.add((response.status_code, saved))
        made = lab.sql("SELECT ward_id FROM patients WHERE mrn = 'MRN-RACE'")
        assert made == ([] if saved and now is None else [(now if saved else ward.wards["Ward 4"],)])
    assert seen == {(403 if now is None else 201, True), (201, False)}


@pytest.mark.parametrize("who,moved", [
    ("sender", "person"), ("sender", "patient"), ("doctor", "person"), ("doctor", "patient")])
def test_a_handoff_is_decided_on_the_wards_of_that_moment(lab, ward, who, moved):
    """A doctor who sees the patient through the ward alone: the new handoff would itself
    give that sight, so it may not be there yet when the rule is asked."""
    if who == "doctor":
        ward.ids[who], ward.heads[who] = helpers.user(lab.client, "doctor@example.com")
        ward.move(who, "Ward 4")

    def move(db):
        if moved == "patient":
            db.get(Patient, ward.patients[0]).ward_id = None
        else:
            UserService(db).update_user(ward.ids[who], ward.ids["admin"], ward_id=None)

    request = lambda: ward.call(who, "POST", "/handoffs", helpers.handoff_body(
        ward.patients[0], ward.ids["receiver"]))
    assert outcomes(every_moment(lab, request, move)) == {(403, True), (201, False)}


def test_a_lost_race_says_nothing_about_the_handoff_that_was_named(lab, ward):
    """The id in a take-out is only the caller's word: it can be a handoff they may not see."""
    url = ward.start(ward.patients[:1])
    session_id = url.rsplit("/", 1)[1]
    foreign = ok(ward.call("colleague", "POST", "/handoffs", {
        "patient_id": ward.patients[2], "assigned_to": ward.ids["receiver"],
        "diagnosis_summary": "Not for the sender.",
        "follow_up_deadline": helpers.future(1)}), 201)["id"]

    def grow(db):
        service = ShiftService(db)
        service.add(service.require_session(session_id), ward.patients[1:2])

    lost = [response.json() for response, saved in every_moment(lab, lambda: ward.call(
        "sender", "POST", f"{url}/take-out", {"handoff_id": foreign}), grow)
        if response.status_code == 409]
    assert lost and all(set(answer["details"]) == {"current_version"} for answer in lost)


def test_the_record_names_the_ward_a_person_really_left(lab, ward):
    person = ward.ids["receiver"]
    move = lambda db: UserService(db).update_user(person, ward.ids["admin"], ward_id=None)
    request = lambda: ward.call("admin", "PATCH", f"/users/{person}", {"ward_id": ward.wards["Ward 5"]})
    both = 0
    for response, saved in every_moment(lab, request, move):
        rows = [(json.loads(old)["ward_id"], json.loads(new)["ward_id"]) for old, new in lab.sql(
            "SELECT old_values, new_values FROM audit_logs WHERE entity_id = ? AND action = 'UPDATE' "
            "ORDER BY created_at, rowid", person)][1:]  # the first one put them into Ward 4
        if response.status_code == 200 and saved:
            both += 1
            assert rows == [(ward.wards["Ward 4"], None), (None, ward.wards["Ward 5"])]
    assert both
