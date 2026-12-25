"""Create the first admin, or a small synthetic data set.

    python -m app.seed admin --email you@example.com
    python -m app.seed demo [--force]

The admin password is read from SEED_ADMIN_PASSWORD or typed at a hidden
prompt, never taken from the command line, where other users can see it.
Run "alembic upgrade head" first.
"""

import argparse
import getpass
import os
import secrets
import sys
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from pydantic import EmailStr, TypeAdapter, ValidationError as PydanticValidationError
from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.auth.passwords import PASSWORD_RULE, is_strong_password
from app.db.database import engine as configured_engine
from app.db.unit_of_work import unit_of_work
from app.exceptions import BaseAPIException
from app.models.handoff_opening import HandoffOpening
from app.models.patient import Patient
from app.models.user import RoleEnum
from app.repositories.patient_repo import PatientRepository
from app.repositories.user_repo import UserRepository
from app.services.audit_service import AuditService
from app.services.escalation_service import EscalationService
from app.services.handoff_service import HandoffService
from app.services.user_service import UserService
from app.services.ward_service import create_ward

PASSWORD_VARIABLE = "SEED_ADMIN_PASSWORD"

# The names are invented. @example.com is reserved for examples; names like .test would fail login's email check.
DEMO_ACCOUNTS = (
    ("admin", "demo.admin@example.com", RoleEnum.ADMIN, "Kiran Bhatt"),
    ("medic", "demo.doctor1@example.com", RoleEnum.DOCTOR, "Meera Iyer"),
    ("surgeon", "demo.doctor2@example.com", RoleEnum.DOCTOR, "Rohan Kapadia"),
    ("nurse", "demo.nurse@example.com", RoleEnum.NURSE, "Sunita Pawar"),
    ("nurse2", "demo.nurse2@example.com", RoleEnum.NURSE, "Lata Kadam"),
    ("intern", "demo.intern@example.com", RoleEnum.INTERN, "Dev Malhotra"),
)
DEMO_WARD = "Ward 4"


class SeedError(Exception):
    """A refusal, with the message to show."""


def create_admin(db: Session, email: str) -> str:
    try:
        email = TypeAdapter(EmailStr).validate_python(email)
    except PydanticValidationError:
        raise SeedError(f"{email!r} is not a valid email address")
    if UserRepository(db).find_by_email(email):
        raise SeedError(f"{email} is already registered")

    password = os.environ.get(PASSWORD_VARIABLE)
    if not password:
        password = getpass.getpass("Password for the new admin: ")
        if getpass.getpass("Repeat it: ") != password:
            raise SeedError("The passwords do not match")
    if not is_strong_password(password):
        raise SeedError(PASSWORD_RULE)

    with unit_of_work(db):
        UserService(db).create_user(
            email, password, RoleEnum.ADMIN, reason="Created with app.seed admin"
        )
    return f"Created admin {email}"


def _random_password() -> str:
    # the fixed start satisfies the strength rule; the rest is the secret
    return "A1!" + secrets.token_urlsafe(12)


def _patient(db: Session, mrn: str, name: str, born: date, creator_id: str, ward_id: str) -> str:
    patient = PatientRepository(db).create(
        Patient(id=f"demo-{mrn.lower()}", mrn=mrn, name=name, date_of_birth=born,
                created_by=creator_id, ward_id=ward_id)
    )
    AuditService(db).log_action(
        user_id=creator_id,
        entity_type="PATIENT",
        entity_id=patient.id,
        action="CREATE",
        new_values=patient.to_dict(),
        reason="Demo data",
    )
    return patient.id


def _med(drug, action, **details):
    return ("MEDICATION", {"drug": drug, "action": action, **details})


def _plan(condition, action):
    return ("CONTINGENCY", {"condition": condition, "action": action})


def _demo_records(db: Session, ids: dict, ward_id: str) -> None:
    """Synthetic handoffs in every status, built by the same services the API uses.

    Accepted ones use the audited override, so the data does not pretend that anybody
    took a receiver check. The first pending one is ready for the surgeon to take it.
    """
    handoffs = HandoffService(db)
    now = datetime.utcnow()

    first = _patient(db, "DEMO-001", "Synthetic Patient One", date(1958, 3, 12), ids["medic"], ward_id)
    second = _patient(db, "DEMO-002", "Synthetic Patient Two", date(1971, 8, 4), ids["medic"], ward_id)
    third = _patient(db, "DEMO-003", "Synthetic Patient Three", date(1990, 1, 27), ids["surgeon"], ward_id)

    def handoff(patient_id, sender, receiver, priority, severity, summary,
                allergies=(), facts=()):
        listed = [("ALLERGY", {"substance": substance, "reaction": reaction})
                  for substance, reaction in allergies]
        return handoffs.create_handoff(
            patient_id=patient_id,
            created_by=ids[sender],
            assigned_to=ids[receiver],
            priority=priority,
            diagnosis_summary=summary,
            follow_up_deadline=now + timedelta(days=3),
            illness_severity=severity,
            allergy_status="HAS_ALLERGIES" if listed else "NONE_KNOWN",
            facts=[*listed, *facts],
        ).id

    def task(handoff_id, creator, title, item_type, description=None):
        return handoffs.add_item(
            handoff_id=handoff_id, title=title, item_type=item_type, user_id=ids[creator],
            description=description, due_date=now + timedelta(days=2),
        ).id

    def submit(handoff_id, sender):
        _, warnings = handoffs.findings(handoffs.require_handoff(handoff_id))
        handoffs.submit_handoff(handoff_id, ids[sender], acknowledgements=[
            (w["code"], w["field"], "Demo data: reviewed by the sender") for w in warnings])

    def accept(handoff_id, receiver):
        accepted = handoffs.accept_handoff(
            handoff_id, ids[receiver], override=True,
            reason="Demo data: accepted without a receiver check")
        # in the app, the answer to "Accept" is the handoff itself
        db.add(HandoffOpening(handoff_id=handoff_id, user_id=ids[receiver],
                              content_version=accepted.content_version))

    draft = handoff(first, "medic", "surgeon", "LOW", "STABLE",
                    "Recovering well after a community-acquired pneumonia.",
                    facts=[_plan("Temperature above 38.0 C", "Repeat chest examination")])
    task(draft, "medic", "Book a respiratory clinic visit", "FOLLOW_UP")

    pending = handoff(
        second, "medic", "surgeon", "HIGH", "WATCHER",
        "Day two after laparoscopic appendicectomy; low-grade fever overnight.",
        allergies=[("Penicillin", "Rash")],
        facts=[
            _med("Metronidazole", "START", dose="500 mg", route="IV", frequency="8 hourly",
                 reason="Cover for a contaminated appendix"),
            _med("Ibuprofen", "STOP", reason="Rising creatinine on the morning sample"),
            _plan("Temperature above 38.5 C", "Take blood cultures and call the registrar"),
        ])
    task(pending, "medic", "Check the wound dressing", "MONITORING")
    task(pending, "medic", "Repeat full blood count", "LAB_TEST")
    submit(pending, "medic")

    accepted = handoff(
        third, "surgeon", "medic", "MEDIUM", "STABLE",
        "Type 2 diabetes with three raised fasting glucose readings.",
        facts=[
            _med("Metformin", "INCREASE", dose="1 g", route="oral", frequency="twice daily",
                 reason="Fasting glucose above target on three mornings"),
            _plan("Glucose below 4 mmol/L", "Give oral glucose and recheck in 15 minutes"),
        ])
    glucose = task(accepted, "surgeon", "Record glucose before meals", "MONITORING")
    task(accepted, "surgeon", "Review the metformin dose", "MEDICATION",
         description="Dose raised after three high fasting readings.")
    submit(accepted, "surgeon")
    for item in handoffs.item_repo.find_by_handoff(accepted):
        handoffs.decide(accepted, item.id, ids["medic"], "ACCEPT")
    accept(accepted, "medic")
    handoffs.update_item(accepted, glucose, ids["medic"], status="IN_PROGRESS")

    completed = handoff(first, "surgeon", "medic", "LOW", "STABLE",
                        "Wrist fracture review, cast is comfortable.",
                        facts=[_plan("Numb or pale fingers", "Split the cast and call orthopaedics")])
    report = task(completed, "surgeon", "Collect the X-ray report", "OTHER")
    submit(completed, "surgeon")
    handoffs.decide(completed, report, ids["medic"], "ACCEPT")
    accept(completed, "medic")
    handoffs.update_item(completed, report, ids["medic"], status="COMPLETED")
    handoffs.complete_handoff(completed, ids["medic"])

    escalated = handoff(
        second, "surgeon", "medic", "CRITICAL", "UNSTABLE", "Fever and rising heart rate.",
        allergies=[("Penicillin", "Rash")],
        facts=[_plan("Systolic pressure below 90 mmHg", "Call the rapid response team")])
    task(escalated, "surgeon", "Take blood cultures", "LAB_TEST")
    submit(escalated, "surgeon")
    EscalationService(db).escalate_handoff(
        handoff_id=escalated,
        triggered_by="MANUAL",
        reason="Condition worsening",
        user_id=ids["surgeon"],
        action_taken="Senior review requested",
    )


def _has_demo_account(db: Session) -> bool:
    repo = UserRepository(db)
    return any(repo.find_by_email(email) for _, email, _, _ in DEMO_ACCOUNTS)


def demo_accounts_exist(engine: Engine = configured_engine) -> bool:
    """For a caller that wants to go on where ``demo`` would refuse."""
    with Session(engine) as db:
        return _has_demo_account(db)


def create_demo(db: Session) -> str:
    if _has_demo_account(db):
        raise SeedError("The demo accounts already exist; nothing was changed")

    ids, lines = {}, []
    with unit_of_work(db):
        users = UserService(db)
        for key, email, role, name in DEMO_ACCOUNTS:
            password = _random_password()
            ids[key] = users.create_user(
                email, password, role, reason="Demo data", display_name=name).id
            lines.append(f"  {email}  {role.value}  {password}")
        # as in the app: the admin makes the ward and puts everybody else in it
        ward_id = create_ward(db, DEMO_WARD, ids["admin"]).id
        for key, user_id in ids.items():
            if key != "admin":
                users.update_user(user_id, ids["admin"], ward_id=ward_id)
        _demo_records(db, ids, ward_id)

    # only once everything is saved
    return "\n".join(
        ["Created synthetic demo data. These passwords are shown only now:", *lines]
    )


def _parse(argv: Optional[List[str]]) -> argparse.Namespace:
    # no abbreviations and no password option of any kind
    parser = argparse.ArgumentParser(prog="python -m app.seed", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("admin", help="create an admin account", allow_abbrev=False)
    admin.add_argument("--email", required=True)
    demo = commands.add_parser("demo", help="create synthetic demo data", allow_abbrev=False)
    demo.add_argument("--force", action="store_true", help="allow a database that is not SQLite")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None, engine: Engine = configured_engine) -> int:
    args = _parse(argv)
    try:
        if args.command == "demo" and engine.dialect.name != "sqlite" and not args.force:
            raise SeedError("This is not a SQLite database. Pass --force to add demo data to it.")
        if not inspect(engine).has_table("users"):
            raise SeedError("The database has no tables. Run: alembic upgrade head")
        with Session(engine, autoflush=False) as db:
            print(create_admin(db, args.email) if args.command == "admin" else create_demo(db))
    except SeedError as refusal:
        print(refusal, file=sys.stderr)
        return 1
    except BaseAPIException as error:
        print(error.detail["message"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
