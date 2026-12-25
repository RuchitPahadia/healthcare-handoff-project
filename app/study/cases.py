"""The cases of study/cases.json, and how one of them becomes a handoff in the app."""

import json
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Dict, List, Tuple

from sqlalchemy.orm import Session

from app.models.handoff import Handoff
from app.models.patient import Patient
from app.models.user import RoleEnum, User
from app.services.handoff_service import HandoffService
from app.services.user_service import UserService
from app.study.assign import committed, orders
from app.study.place import CASES

RECEIVER = "study.receiver@example.com"
QUESTIONS = 8


@dataclass(frozen=True)
class KeyFact:
    question: str
    record: str
    sent: str
    entry: str
    kind: str
    field: str

    @property
    def is_slip(self) -> bool:
        return self.record != self.sent


@dataclass(frozen=True)
class StudyCase:
    id: str
    patient: dict
    sender: dict
    handoff: dict
    facts: Tuple[KeyFact, ...] = ()

    @property
    def slip(self) -> KeyFact:
        return next(f for f in self.facts if f.is_slip)


@dataclass(frozen=True)
class Plan:
    """What one study consists of. Read once, when study mode starts."""

    conditions: int
    practice: StudyCase
    cases: Dict[str, StudyCase]
    orders: Dict[int, List[Tuple[str, str]]] = field(default_factory=dict)

    def case(self, case_id: str) -> StudyCase:
        return self.practice if case_id == self.practice.id else self.cases[case_id]


def _case(raw: dict) -> StudyCase:
    facts = tuple(KeyFact(question=f["question"], record=f["record"], sent=f["sent"], **f["where"])
                  for f in raw.get("facts", ()))
    return StudyCase(raw["id"], raw["patient"], raw["sender"], raw["handoff"], facts)


def load_cases(path: Path = CASES) -> Tuple[StudyCase, List[StudyCase]]:
    """(the practice case, the scored ones in the order of the file)."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return _case(raw["practice"]), [_case(c) for c in raw["scored"]]


def by_severity(cases: List[StudyCase]) -> Tuple[List[str], List[str]]:
    """Ids of the stable and of the unstable cases, in the order of the file."""
    return tuple([c.id for c in cases if c.handoff["illness_severity"] == severity]
                 for severity in ("STABLE", "UNSTABLE"))


def load_plan(conditions: int) -> Plan:
    practice, scored = load_cases()
    return Plan(conditions, practice, {c.id: c for c in scored},
                orders(committed(conditions)))


# ---------------------------------------------------------------- in the database

def _account(db: Session, email: str, role: str, name: str) -> str:
    """The password is thrown away: study mode has no sign-in."""
    found = db.query(User.id).filter(User.email == email).scalar()
    return found or UserService(db).create_user(
        email, secrets.token_urlsafe(32), RoleEnum(role), reason="Study", display_name=name).id


def _sender_email(case: StudyCase) -> str:
    return f"study.sender.{case.id.lower()}@example.com"


def _patient_id(case: StudyCase) -> str:
    return f"study-{case.id.lower()}"


def prepare(db: Session, plan: Plan) -> None:
    """The receiver, the senders and the patients, once. The caller commits."""
    _account(db, RECEIVER, "doctor", "Study participant")
    for case in (plan.practice, *plan.cases.values()):
        sender = _account(db, _sender_email(case), case.sender["role"], case.sender["name"])
        if db.get(Patient, _patient_id(case)) is None:
            db.add(Patient(id=_patient_id(case), mrn=case.patient["mrn"],
                           name=case.patient["name"], created_by=sender,
                           date_of_birth=date.fromisoformat(case.patient["born"])))
    db.flush()


def receiver_id(db: Session) -> str:
    return db.query(User.id).filter(User.email == RECEIVER).scalar()


def at(when: dict, now: datetime, zone: tzinfo) -> datetime:
    """{"day": 1, "time": "07:00"} is seven in the morning of the next day in ``zone``.

    Naive UTC, like every time the app stores."""
    day = now.replace(tzinfo=timezone.utc).astimezone(zone).date() + timedelta(days=when["day"])
    local = datetime.combine(day, time.fromisoformat(when["time"]), tzinfo=zone)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def send(db: Session, case: StudyCase, now: datetime, zone: tzinfo) -> Handoff:
    """Write and submit the handoff through the app's own service, gate included."""
    service = HandoffService(db)
    sender = db.query(User.id).filter(User.email == _sender_email(case)).scalar()
    written = case.handoff
    handoff = service.create_handoff(
        patient_id=_patient_id(case), created_by=sender, assigned_to=receiver_id(db),
        priority=written["priority"], diagnosis_summary=written["diagnosis_summary"],
        follow_up_deadline=at(written["follow_up_deadline"], now, zone),
        additional_notes=written["additional_notes"],
        illness_severity=written["illness_severity"], allergy_status=written["allergy_status"],
        facts=[(f["kind"], f["payload"]) for f in written["facts"]])
    for task in written["tasks"]:
        service.add_item(handoff.id, task["title"], task["item_type"], sender,
                         due_date=at(task["due"], now, zone))
    return service.submit_handoff(handoff.id, sender)


def entries(db: Session, case: StudyCase, handoff_id: str) -> Dict[str, str]:
    """{what the check calls a fact: its entry in the case}, e.g. {"facts[<id>]": "started"}."""
    service = HandoffService(db)
    stored = service.fact_repo.find_by_handoff(handoff_id)
    named = {f"facts[{row.id}]": fact["entry"]
             for row, fact in zip(stored, case.handoff["facts"])}
    titles = {task["title"]: task["entry"] for task in case.handoff["tasks"]}
    return named | {f"items[{item.id}]": titles[item.title]
                    for item in service.item_repo.find_by_handoff(handoff_id)}
