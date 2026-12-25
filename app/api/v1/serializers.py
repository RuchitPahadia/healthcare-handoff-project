"""Turn ORM objects into response models.

Names and emails are looked up once per list, not once per row.
"""

from typing import List

from sqlalchemy.orm import Session

from app import policy
from app.api.openings import unopened_ids
from app.auth.schemas import UserResponse
from app.dependencies import CurrentUser
from app.domain import custody
from app.models.audit_log import AuditActionEnum, AuditLog
from app.models.escalation_event import EscalationEvent
from app.models.handoff import Handoff, HandoffStatusEnum
from app.models.handoff_fact import HandoffFact
from app.models.handoff_item import HandoffItem
from app.models.handoff_question import HandoffQuestion
from app.models.patient import Patient
from app.models.receiver_check import CheckStatusEnum, ReceiverCheck
from app.models.user import User
from app.schemas.fact import FactResponse
from app.schemas.handoff import (
    CheckSummary, EscalationRecord, HandoffEntry, HandoffResponse, ReturnRecord,
)
from app.schemas.item import ItemResponse
from app.schemas.patient import PatientResponse
from app.schemas.question import HandoffQuestionResponse
from app.schemas.ward import WardResponse
from app.services.check_service import was_passed
from app.services.people import labels
from app.services.ward_service import ward_names
from app.times import utc_iso


def user_response(db: Session, user: User) -> UserResponse:
    name = ward_names(db, [user.ward_id]).get(user.ward_id)
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role.value,
        is_active=user.is_active,
        created_at=utc_iso(user.created_at),
        ward=None if name is None else WardResponse(id=user.ward_id, name=name),
    )


def patient_responses(db: Session, patients: List[Patient]) -> List[PatientResponse]:
    wards = ward_names(db, [p.ward_id for p in patients])
    return [
        PatientResponse(
            id=patient.id,
            mrn=patient.mrn,
            name=patient.name,
            date_of_birth=patient.date_of_birth.isoformat() if patient.date_of_birth else None,
            ward_id=patient.ward_id,
            ward_name=wards.get(patient.ward_id),
            created_by=patient.created_by,
            created_at=utc_iso(patient.created_at),
            updated_at=utc_iso(patient.updated_at),
        )
        for patient in patients
    ]


def patient_response(db: Session, patient: Patient) -> PatientResponse:
    return patient_responses(db, [patient])[0]


def _emails(db: Session, user_ids: set) -> dict:
    if not user_ids:
        return {}
    return dict(db.query(User.id, User.email).filter(User.id.in_(user_ids)).all())


def _facts(db: Session, handoff_ids: list) -> dict:
    found: dict = {}
    if handoff_ids:
        query = db.query(HandoffFact).filter(HandoffFact.handoff_id.in_(handoff_ids))
        for fact in query.order_by(HandoffFact.position, HandoffFact.id):
            found.setdefault(fact.handoff_id, []).append(
                FactResponse(id=fact.id, kind=fact.kind.value, payload=fact.payload))
    return found


def patient_names(db: Session, patient_ids: set) -> dict:
    if not patient_ids:
        return {}
    return dict(db.query(Patient.id, Patient.name).filter(Patient.id.in_(patient_ids)).all())


def patient_labels(db: Session, patient_ids: set) -> dict:
    """{id: (name, MRN)}, for lists that tell patients of one name apart."""
    if not patient_ids:
        return {}
    rows = db.query(Patient.id, Patient.name, Patient.mrn).filter(Patient.id.in_(patient_ids))
    return {row.id: (row.name, row.mrn) for row in rows}


def _check_summaries(db: Session, handoffs: List[Handoff]) -> dict:
    """What CheckService.summary says, for a whole page with one query."""
    by_id = {h.id: h for h in handoffs}
    found = {h.id: [] for h in handoffs}
    if by_id:
        rows = db.query(ReceiverCheck.id, ReceiverCheck.handoff_id, ReceiverCheck.receiver_id,
                        ReceiverCheck.content_version, ReceiverCheck.status
                        ).filter(ReceiverCheck.handoff_id.in_(list(by_id)))
        for row in rows:
            if row.receiver_id == by_id[row.handoff_id].assigned_to:
                found[row.handoff_id].append(row)

    summaries = {}
    for handoff_id, rows in found.items():
        current = [r.status for r in rows
                   if r.content_version == by_id[handoff_id].content_version]
        failed = current.count(CheckStatusEnum.FAILED)
        summaries[handoff_id] = CheckSummary(
            open_check_id=next((r.id for r in rows if r.status == CheckStatusEnum.OPEN), None),
            passed=was_passed(by_id[handoff_id], current),
            failed_count=failed,
            void_count=current.count(CheckStatusEnum.VOID),
            attempts_left=max(0, custody.MAX_FAILED_CHECKS - failed),
        )
    return summaries


def _latest_audits(db: Session, handoff_ids: list, action: AuditActionEnum) -> list:
    """The handoff audit rows of one action, oldest first."""
    if not handoff_ids:
        return []
    return db.query(AuditLog).filter(
        AuditLog.entity_type == "HANDOFF", AuditLog.entity_id.in_(handoff_ids),
        AuditLog.action == action,
    ).order_by(AuditLog.created_at).all()


def _returns_and_escalations(db: Session, handoffs: List[Handoff]):
    """({id: return audit row} of drafts, {id: (event, user id)} of escalated handoffs)."""
    drafts = [h.id for h in handoffs if h.status == HandoffStatusEnum.DRAFT]
    returns = {row.entity_id: row
               for row in _latest_audits(db, drafts, AuditActionEnum.RETURN)}

    escalated = [h.id for h in handoffs if h.status == HandoffStatusEnum.ESCALATED]
    if not escalated:
        return returns, {}
    by = {(row.new_values or {}).get("escalation_event_id"): row.user_id
          for row in _latest_audits(db, escalated, AuditActionEnum.ESCALATE)}
    events = db.query(EscalationEvent).filter(
        EscalationEvent.handoff_id.in_(escalated)).order_by(EscalationEvent.created_at)
    return returns, {e.handoff_id: (e, by.get(e.id)) for e in events}


def _sent_times(db: Session, handoffs: List[Handoff]) -> dict:
    """{handoff id: when it was last submitted}; a draft has not been sent."""
    sent = [h.id for h in handoffs if h.status != HandoffStatusEnum.DRAFT]
    return {row.entity_id: row.created_at
            for row in _latest_audits(db, sent, AuditActionEnum.SUBMIT)}


def handoff_entries(db: Session, handoffs: List[Handoff]) -> List[HandoffEntry]:
    """Handoffs as a list shows them, without their content."""
    returns, escalations = _returns_and_escalations(db, handoffs)
    people = {u for h in handoffs for u in (h.created_by, h.assigned_to, h.responsible_id)}
    people |= {row.user_id for row in returns.values()}
    people |= {user_id for _, user_id in escalations.values()}
    emails = _emails(db, people - {None})
    called = labels(db) if handoffs else {}
    patients = patient_labels(db, {h.patient_id for h in handoffs})
    checks = _check_summaries(db, handoffs)
    sent = _sent_times(db, handoffs)

    def returned(handoff_id: str):
        row = returns.get(handoff_id)
        return None if row is None else ReturnRecord(
            reason=row.reason, at=utc_iso(row.created_at),
            by_email=emails.get(row.user_id), by_name=called.get(row.user_id))

    def escalation(handoff_id: str):
        if handoff_id not in escalations:
            return None
        event, user_id = escalations[handoff_id]
        return EscalationRecord(
            reason=event.reason, action_taken=event.action_taken,
            at=utc_iso(event.created_at),
            by_email=emails.get(user_id), by_name=called.get(user_id))

    return [
        HandoffEntry(
            id=h.id,
            patient_id=h.patient_id,
            patient_name=patients.get(h.patient_id, (None, None))[0],
            patient_mrn=patients.get(h.patient_id, (None, None))[1],
            created_by=h.created_by,
            created_by_email=emails.get(h.created_by),
            created_by_name=called.get(h.created_by),
            assigned_to=h.assigned_to,
            assigned_to_email=emails.get(h.assigned_to),
            assigned_to_name=called.get(h.assigned_to),
            session_id=h.session_id,
            status=h.status.value,
            priority=h.priority.value,
            is_ready=h.is_ready,
            diagnosis_summary=h.diagnosis_summary,
            follow_up_deadline=utc_iso(h.follow_up_deadline),
            version=h.version,
            created_at=utc_iso(h.created_at),
            updated_at=utc_iso(h.updated_at),
            sent_at=utc_iso(sent.get(h.id)),
            accepted_at=utc_iso(h.accepted_at),
            completed_at=utc_iso(h.completed_at),
            illness_severity=h.illness_severity.value if h.illness_severity else None,
            responsible_id=h.responsible_id,
            responsible_email=emails.get(h.responsible_id),
            responsible_name=called.get(h.responsible_id),
            content_version=h.content_version,
            override=h.override,
            check=checks[h.id],
            returned=returned(h.id),
            escalation=escalation(h.id),
        )
        for h in handoffs
    ]


# what a list keeps from a receiver who has not opened the handoff, besides the reasons;
# each task and each edit adds one to the versions, so they would count the tasks
UNOPENED = dict.fromkeys(
    ("diagnosis_summary", "priority", "override", "version", "content_version"))


def entries_for(db: Session, user: CurrentUser, handoffs: List[Handoff]) -> List[HandoffEntry]:
    """The entries as this reader may see them."""
    entries = handoff_entries(db, handoffs)
    unopened = unopened_ids(db, user, handoffs)
    for place, handoff in enumerate(handoffs):
        if handoff.id in unopened:
            # whoever takes the check reads the handoff first, not the lists
            entries[place] = entries[place].model_copy(update={**UNOPENED, "opened": False})
        entry = entries[place]
        if handoff.id in unopened:
            if entry.returned:
                entry.returned.reason = None
            if entry.escalation:
                entry.escalation.reason = entry.escalation.action_taken = None
        if not policy.is_participant(user, handoff):
            # who only owns a task may not open it, and people write clinical text as a reason
            entry.returned = entry.escalation = entry.override = None
    return entries


def handoff_response(db: Session, handoff: Handoff) -> HandoffResponse:
    return HandoffResponse(
        **dict(handoff_entries(db, [handoff])[0]),
        pending_tests=handoff.pending_tests,
        medication_changes=handoff.medication_changes,
        additional_notes=handoff.additional_notes,
        allergy_status=handoff.allergy_status.value,
        facts=_facts(db, [handoff.id]).get(handoff.id, []),
        acknowledged_warnings=handoff.acknowledged_warnings,
    )


def item_responses(db: Session, items: List[HandoffItem]) -> List[ItemResponse]:
    emails = _emails(db, {item.owner_id for item in items})
    called = labels(db) if items else {}
    return [
        ItemResponse(
            id=item.id,
            handoff_id=item.handoff_id,
            title=item.title,
            description=item.description,
            item_type=item.item_type.value,
            due_date=utc_iso(item.due_date),
            status=item.status.value,
            version=item.version,
            created_at=utc_iso(item.created_at),
            updated_at=utc_iso(item.updated_at),
            completed_at=utc_iso(item.completed_at),
            owner_id=item.owner_id,
            owner_email=emails.get(item.owner_id),
            owner_name=called.get(item.owner_id),
            proposed_to=item.proposed_to,
            proposed_to_name=called.get(item.proposed_to),
            transfer_state=item.transfer_state.value,
            pending_decision=item.pending_decision.value if item.pending_decision else None,
            transfer_note=item.transfer_note,
            reply_note=item.reply_note,
        )
        for item in items
    ]


def item_response(db: Session, item: HandoffItem) -> ItemResponse:
    return item_responses(db, [item])[0]


def question_responses(db: Session, questions: List[HandoffQuestion]) -> List[HandoffQuestionResponse]:
    called = labels(db) if questions else {}
    return [
        HandoffQuestionResponse(
            id=q.id, fact_id=q.fact_id, about=q.about, text=q.text,
            asked_by_name=called.get(q.asked_by), asked_at=utc_iso(q.asked_at),
            answer=q.answer, answered_by_name=called.get(q.answered_by),
            answered_at=utc_iso(q.answered_at),
        )
        for q in questions
    ]
