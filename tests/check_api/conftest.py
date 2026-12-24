"""Handoffs for the check tests are written straight through the models."""

import uuid
from datetime import datetime, timedelta

import pytest
from zoneinfo import ZoneInfo

from app.domain import receiver_check as rc
from app.models.handoff import (
    AllergyStatusEnum, Handoff, HandoffPriorityEnum, HandoffStatusEnum, IllnessSeverityEnum,
)
from app.models.handoff_fact import FactKindEnum, HandoffFact
from app.models.patient import Patient
from app.models.receiver_check import ReceiverCheck, ReceiverCheckQuestion
from app.services.check_service import _question
from tests import helpers

SEVERITY_BY_FACTS = {2: "STABLE", 3: "WATCHER", 4: "UNSTABLE"}


def make_handoff(db, sender_id: str, receiver_id: str, facts: int = 2,
                 status: str = "PENDING_REVIEW") -> str:
    """A handoff whose check asks `facts` questions. Returns its id."""
    patient = Patient(id=str(uuid.uuid4()), mrn=f"MRN-{uuid.uuid4().hex[:10]}",
                      name="Synthetic Patient", created_by=sender_id)
    db.add(patient)
    db.flush()
    handoff = Handoff(
        id=str(uuid.uuid4()), patient_id=patient.id, created_by=sender_id,
        assigned_to=receiver_id, status=HandoffStatusEnum(status),
        priority=HandoffPriorityEnum.MEDIUM, diagnosis_summary="Synthetic summary.",
        illness_severity=IllnessSeverityEnum(SEVERITY_BY_FACTS[facts]),
        allergy_status=AllergyStatusEnum.HAS_ALLERGIES,
        follow_up_deadline=datetime.utcnow() + timedelta(days=3),
    )
    db.add(handoff)
    db.flush()
    payloads = [
        (FactKindEnum.MEDICATION, {"drug": "Amoxicillin", "action": "START", "dose": "500 mg",
                                   "route": "PO", "frequency": "q8h"}),
        (FactKindEnum.ALLERGY, {"substance": "Latex", "reaction": "Rash", "severity": "MILD"}),
        (FactKindEnum.CONTINGENCY, {"condition": "temperature above 38.5 C",
                                    "action": "take blood cultures"}),
    ]
    db.add_all(HandoffFact(id=str(uuid.uuid4()), handoff_id=handoff.id, kind=kind,
                           payload=payload, position=i)
               for i, (kind, payload) in enumerate(payloads))
    db.commit()
    return handoff.id


def right_body(db, question_id: str) -> dict:
    """The request body that answers a stored question rightly, in its own form."""
    db.expire_all()
    row = db.get(ReceiverCheckQuestion, question_id)
    zone = ZoneInfo(db.get(ReceiverCheck, row.check_id).timezone)
    entry = rc.right_entry(_question(row), zone)
    given = {name: value for name, value in vars(entry).items() if value not in (None, False)}
    if "local_time" in given:
        given["local_time"] = given["local_time"].strftime("%Y-%m-%dT%H:%M")
    return {"question_id": question_id, **given}


def wrong_body(db, question_id: str) -> dict:
    """The body of a wrong answer: another option, or "not sure" for a typed question."""
    db.expire_all()
    row = db.get(ReceiverCheckQuestion, question_id)
    if row.answer_type != "CHOICE":
        return {"question_id": question_id, "not_sure": True}
    return {"question_id": question_id, "option_id": next(
        o["id"] for o in row.options if o["id"] != row.correct_option_id)}


def right_texts(row: ReceiverCheckQuestion) -> list:
    """The words that would answer a stored question: what no response may show early.

    Not a bare amount or a unit, which match anywhere.
    """
    if row.answer_type == "CHOICE":
        return [o["text"] for o in row.options if o["id"] == row.correct_option_id]
    return [a["text"] for a in row.expected["accepted"]]


class Api:
    def __init__(self, client, db):
        self.client, self.db = client, db
        self.sender_id, self.sender = helpers.user(client, "sender@example.com")
        self.receiver_id, self.receiver = helpers.user(client, "receiver@example.com")

    def handoff(self, facts: int = 2, **extra) -> str:
        return make_handoff(self.db, self.sender_id, self.receiver_id, facts, **extra)

    def row(self, handoff_id: str) -> Handoff:
        self.db.expire_all()
        return self.db.get(Handoff, handoff_id)

    def check_row(self, check_id: str) -> ReceiverCheck:
        self.db.expire_all()
        return self.db.get(ReceiverCheck, check_id)

    def start(self, handoff_id: str, headers=None):
        return self.client.post(f"/handoffs/{handoff_id}/checks",
                                headers=headers or self.receiver)

    def get(self, check_id: str, headers=None):
        return self.client.get(f"/checks/{check_id}", headers=headers or self.receiver)

    def answer(self, check_id: str, body: dict, headers=None):
        return self.client.post(
            f"/checks/{check_id}/answers", headers=headers or self.receiver, json=body)

    def reopen(self, check_id: str, headers=None):
        return self.client.post(f"/checks/{check_id}/reopen", headers=headers or self.receiver)

    def run(self, check: dict, wrong=()) -> dict:
        """Answer to the end; the first questions numbered in `wrong` (from 0) are missed."""
        first = 0
        while check["question"] is not None:
            question = check["question"]
            miss = not question["is_follow_up"] and first in wrong
            first += not question["is_follow_up"]
            body = wrong_body if miss else right_body
            response = self.answer(check["id"], body(self.db, question["id"]))
            assert response.status_code == 200, response.text
            check = response.json()["check"]
        return check


@pytest.fixture
def api(client, db_session):
    return Api(client, db_session)
