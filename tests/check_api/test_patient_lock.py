"""One lock for a patient: an open check hides every handoff of that patient."""

from datetime import datetime

from app.db.unit_of_work import unit_of_work
from app.exceptions import CheckInProgress
from app.models.handoff import Handoff
from app.models.receiver_check import CheckStatusEnum, ReceiverCheck
from app.services.check_service import CheckService
from tests.check_api.test_races import (
    RECEIVER, both_at_once, new_handoff, sessions, start,  # noqa: F401
)


def same_patient(db, *handoff_ids):
    first = db.get(Handoff, handoff_ids[0]).patient_id
    for handoff_id in handoff_ids[1:]:
        db.get(Handoff, handoff_id).patient_id = first
    db.commit()


def two_handoffs(api) -> list:
    """Two submitted handoffs of one patient."""
    ids = [api.handoff(), api.handoff()]
    same_patient(api.db, *ids)
    return ids


def locks(api) -> dict:
    """{handoff id: check id} of the receiver's locked entries."""
    body = api.client.get("/handoffs", headers=api.receiver).json()
    assert body["total"] == len(body["items"])
    return {entry["id"]: entry["check_id"] for entry in body["locked"]}


def older_check(api, handoff_id) -> str:
    """A second open check on the patient, as versions before this one allowed."""
    other = api.handoff()
    check_id = api.start(other).json()["id"]
    same_patient(api.db, handoff_id, other)
    return other, check_id


def test_the_check_of_one_handoff_locks_the_others(api):
    first, second = two_handoffs(api)
    check = api.start(first).json()

    assert locks(api) == {first: check["id"], second: check["id"]}
    for url in (f"/handoffs/{second}", f"/handoffs/{second}/history", f"/handoffs/{second}/items"):
        response = api.client.get(url, headers=api.receiver)
        assert (response.status_code, response.json()["details"]) == (423, {"check_id": check["id"]})

    refused = api.start(second)

    assert (refused.status_code, refused.json()["details"]) == (423, {"check_id": check["id"]})
    assert api.start(first).json()["id"] == check["id"]

    api.reopen(check["id"])
    assert locks(api) == {}
    assert api.start(second).status_code == 200


def test_a_passed_check_is_not_returned_during_another(api):
    first, second = two_handoffs(api)
    api.run(api.start(first).json())
    api.start(second)

    assert api.start(first).status_code == 423


def test_two_checks_that_were_open_before_can_both_be_ended(api):
    first = api.handoff()
    mine = api.start(first).json()["id"]
    second, theirs = older_check(api, first)

    # each handoff answers with its own check, and nothing else of the patient is shown
    assert locks(api) == {first: mine, second: theirs}
    for handoff_id, check_id in ((first, mine), (second, theirs)):
        assert api.client.get(f"/handoffs/{handoff_id}", headers=api.receiver).json()[
            "details"] == {"check_id": check_id}
        assert api.start(handoff_id).json()["id"] == check_id
    assert api.client.get("/me/tasks", headers=api.receiver).status_code == 200

    api.reopen(mine)
    assert locks(api) == {first: theirs, second: theirs}
    api.reopen(theirs)
    assert locks(api) == {}


def override(api, handoff_id):
    return api.client.post(
        f"/handoffs/{handoff_id}/accept", headers=api.receiver,
        json={"override": True, "reason": "Patient cannot wait"})


def test_an_override_on_each_of_two_checked_handoffs(api):
    first = api.handoff()
    mine = api.start(first).json()["id"]
    second, theirs = older_check(api, first)

    still = override(api, first)

    assert still.status_code == 200, still.text
    assert still.json() == {
        "id": first, "patient_name": "Synthetic Patient", "status": "ACCEPTED",
        "locked": True, "check_id": theirs}
    assert api.check_row(mine).status == CheckStatusEnum.FAILED
    assert api.check_row(theirs).status == CheckStatusEnum.OPEN

    done = override(api, second).json()

    assert done["status"] == "ACCEPTED" and "facts" in done
    assert locks(api) == {}


def test_an_override_on_the_other_handoff_keeps_the_check(api):
    first, second = two_handoffs(api)
    check = api.start(first).json()

    response = override(api, second).json()

    assert response["locked"] is True and response["check_id"] == check["id"]
    assert api.check_row(check["id"]).status == CheckStatusEnum.OPEN
    # a normal accept is refused like every other call
    assert api.client.post(f"/handoffs/{first}/accept", headers=api.receiver,
                           json={}).status_code == 423


def test_no_new_handoff_for_a_locked_patient(api):
    first = api.handoff()
    patient = api.row(first).patient_id
    check_id = api.start(first).json()["id"]
    body = {"patient_id": patient, "assigned_to": api.sender_id,
            "diagnosis_summary": "Synthetic.",
            "follow_up_deadline": f"{datetime.utcnow().year + 2}-01-01T00:00:00"}

    response = api.client.post("/handoffs", json=body, headers=api.receiver)

    assert (response.status_code, response.json()["details"]) == (423, {"check_id": check_id})
    assert api.db.query(Handoff).count() == 1


def test_two_starts_on_two_handoffs_of_a_patient_at_once(sessions):  # noqa: F811
    def one(handoff_id):
        with sessions() as db:
            return start(db, handoff_id)

    for _ in range(10):
        ids = [new_handoff(sessions), new_handoff(sessions)]
        with sessions() as db:
            same_patient(db, *ids)
        out = both_at_once(*(lambda h=h: one(h) for h in ids))

        refused = [r for r in out if isinstance(r, Exception)]
        assert len(refused) == 1 and isinstance(refused[0], CheckInProgress), out
        with sessions() as db:
            assert db.query(ReceiverCheck).filter(
                ReceiverCheck.handoff_id.in_(ids), ReceiverCheck.receiver_id == RECEIVER).count() == 1
            with unit_of_work(db):
                service = CheckService(db)
                service.reopen(next(r.id for r in out if not isinstance(r, Exception)), RECEIVER)
