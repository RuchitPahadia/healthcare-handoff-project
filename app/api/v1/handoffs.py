"""Handoff API endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import case, select
from sqlalchemy.orm import Session
from app.models.handoff import Handoff, HandoffStatusEnum, IllnessSeverityEnum
from app.models.patient import Patient

from app.api.check_lock import ensure_not_locked, locked_entries, locked_stub
from app.api.openings import note_opened
from app.api.v1.search import MAX_SEARCH, patient_matches
from app.api.v1.serializers import entries_for, handoff_response, patient_names
from app import policy
from app.db.database import get_db
from app.db.unit_of_work import unit_of_work
from app.dependencies import (
    CurrentUser, caller_now, get_current_user, require_creator, require_role,
)
from app.schemas.finding import ReadinessResponse
from app.schemas.common import MAX_OFFSET
from app.schemas.handoff import (
    AcceptRequest,
    EscalateRequest,
    HandoffCreate,
    HandoffList,
    HandoffPatch,
    HandoffResponse,
    LockedHandoff,
    ReassignRequest,
    ResolveEscalationRequest,
    ReturnRequest,
    SubmitRequest,
    VersionedRequest,
)
from app.schemas.fact import stored_payload
from app.services.handoff_service import HandoffService
from app.services.escalation_service import EscalationService
from app.exceptions import ResourceNotFound, VersionConflict
from typing import List, Literal, Optional, Union
from datetime import datetime
from app.times import utc_iso

ESCALATE_ATTEMPTS = 5

NEWEST = (Handoff.created_at.desc(), Handoff.id.desc())
# The same order as sickestFirst in web/src/utils/worklist.ts
URGENT = (
    case((Handoff.status == HandoffStatusEnum.COMPLETED, 1), else_=0),
    case((Handoff.illness_severity == IllnessSeverityEnum.UNSTABLE, 0),
         (Handoff.illness_severity == IllnessSeverityEnum.WATCHER, 1),
         (Handoff.illness_severity == IllnessSeverityEnum.STABLE, 2),
         else_=3),
    Handoff.follow_up_deadline.is_(None),
    Handoff.follow_up_deadline,
    Handoff.id,
)

router = APIRouter(prefix="/handoffs", tags=["handoffs"])


def _whole(db: Session, user: CurrentUser, handoff: Handoff) -> HandoffResponse:
    """The handoff with its content. Its receiver has opened it from here on: the caller
    commits that together with the rest."""
    note_opened(db, user, handoff)
    return handoff_response(db, handoff)


# Every mutating route keeps the row it authorised in a variable until the write
# is done. The session then hands the service that same object, so the version
# check refuses the write if anyone changed the row after the access check.
# Do not inline it into the policy call.


@router.post("", response_model=HandoffResponse, status_code=status.HTTP_201_CREATED)
def create_handoff(
    request: HandoffCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_creator),
):
    """Create a new handoff (a nurse or intern: for a patient of their ward)."""
    
    service = HandoffService(db)
    
    with unit_of_work(db):
        patient = service.patient_repo.get(request.patient_id)
        if not patient:
            raise ResourceNotFound("Patient", request.patient_id)
        policy.require_may_hand_over(db, current_user, patient.id)
        policy.require_patients_not_locked(db, current_user.user_id, [patient.id])

        handoff = service.create_handoff(
            patient_id=request.patient_id,
            created_by=current_user.user_id,
            assigned_to=request.assigned_to,
            priority=request.priority.value,
            diagnosis_summary=request.diagnosis_summary,
            pending_tests=request.pending_tests,
            medication_changes=request.medication_changes,
            follow_up_deadline=request.follow_up_deadline,
            additional_notes=request.additional_notes,
            illness_severity=request.illness_severity,
            allergy_status=request.allergy_status,
            facts=[(f.kind, stored_payload(f)) for f in request.facts],
        )
        # Our write holds the lock now: a ward changed before it counts. The new handoff
        # does not, as it gives sight of the patient itself.
        policy.require_may_hand_over(
            db, caller_now(db, current_user), patient.id, besides=handoff.id)
        response = _whole(db, current_user, handoff)

    return response


@router.get("", response_model=HandoffList)
def list_handoffs(
    status_filter: Optional[List[HandoffStatusEnum]] = Query(None, alias="status"),
    role: Optional[Literal["receiver", "sender"]] = None,
    sort: Literal["newest", "urgent"] = "newest",
    q: str = Query("", max_length=MAX_SEARCH),
    patient_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Handoffs the caller sent, received or has a task in.

    Those hidden by the caller's open check are in `locked` only. They leave the query
    before anything filters, counts or orders, so nothing else can depend on them.
    """
    me = current_user.user_id
    query = db.query(Handoff).filter(
        policy.visible_handoffs(current_user), policy.not_locked(me))
    if status_filter:
        query = query.filter(Handoff.status.in_(status_filter))
    if role:
        query = query.filter(
            (Handoff.assigned_to if role == "receiver" else Handoff.created_by) == me)
    if patient_id:
        query = query.filter(Handoff.patient_id == patient_id)
    found = patient_matches(q)
    if found is not None:
        query = query.filter(Handoff.patient_id.in_(select(Patient.id).where(found)))
    order = URGENT if sort == "urgent" else NEWEST

    rows = query.order_by(*order).offset(offset).limit(limit).all()
    total = query.count()
    locked = locked_entries(db, current_user)
    # a check started since the rows were read still hides its handoff
    hidden = {entry.id for entry in locked}
    shown = [h for h in rows if h.id not in hidden]

    return HandoffList(
        total=total,
        limit=limit,
        offset=offset,
        items=entries_for(db, current_user, shown),
        locked=locked,
    )


@router.get("/{handoff_id}", response_model=HandoffResponse)
def get_handoff(
    handoff_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get handoff by ID."""
    
    service = HandoffService(db)
    handoff = service.require_handoff(handoff_id)
    policy.require_participant(current_user, handoff)
    ensure_not_locked(db, handoff, current_user)

    response = handoff_response(db, handoff)
    if note_opened(db, current_user, handoff):  # the first time only
        db.commit()
    return response


@router.patch("/{handoff_id}", response_model=HandoffResponse)
def update_handoff(
    handoff_id: str,
    request: HandoffPatch,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Update handoff (only in DRAFT status)."""
    
    service = HandoffService(db)
    
    with unit_of_work(db, Handoff, handoff_id):
        authorised = service.require_handoff(handoff_id)
        policy.require_sender(current_user, authorised)
        ensure_not_locked(db, authorised, current_user)
        handoff = service.update_handoff(
            handoff_id=handoff_id,
            user_id=current_user.user_id,
            expected_version=request.expected_version,
            facts=None if request.facts is None
            else [(f.kind, stored_payload(f)) for f in request.facts],
            **request.model_dump(exclude_unset=True, exclude={"expected_version", "facts"}),
        )
        response = _whole(db, current_user, handoff)

    return response


@router.post("/{handoff_id}/readiness-check", response_model=ReadinessResponse)
def check_readiness(
    handoff_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """What the readiness gate says about this handoff now."""

    service = HandoffService(db)
    handoff = service.require_handoff(handoff_id)
    policy.require_participant(current_user, handoff)
    ensure_not_locked(db, handoff, current_user)
    blocks, warnings = service.findings(handoff)
    return ReadinessResponse(handoff_id=handoff.id, is_ready=not blocks, blocks=blocks,
                             warnings=warnings, checked_at=utc_iso(datetime.utcnow()))


def _expected(request: Optional[VersionedRequest]) -> Optional[int]:
    return request.expected_version if request else None


@router.post("/{handoff_id}/submit", response_model=HandoffResponse)
def submit_handoff(
    handoff_id: str,
    request: Optional[SubmitRequest] = None,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Send a draft to its receiver (sender only; must pass the readiness gate)."""

    service = HandoffService(db)
    with unit_of_work(db, Handoff, handoff_id):
        authorised = service.require_handoff(handoff_id)
        policy.require_sender(current_user, authorised)
        ensure_not_locked(db, authorised, current_user)
        handoff = service.submit_handoff(
            handoff_id, current_user.user_id, _expected(request),
            [(a.code, a.field, a.reason) for a in (request.acknowledgements if request else [])])
        response = _whole(db, current_user, handoff)

    return response


@router.post("/{handoff_id}/accept", response_model=Union[HandoffResponse, LockedHandoff])
def accept_handoff(
    handoff_id: str,
    request: Optional[AcceptRequest] = None,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Take over a submitted handoff (receiver only)."""

    service = HandoffService(db)
    request = request or AcceptRequest()
    try:
        with unit_of_work(db, Handoff, handoff_id):
            authorised = service.require_handoff(handoff_id)
            policy.require_receiver(current_user, authorised)
            # the override is the way out that never depends on the check
            expected = request.expected_version
            if not request.override:
                ensure_not_locked(db, authorised, current_user)
            elif policy.open_check_id(db, current_user.user_id, handoff_id):
                expected = None  # a refusal would give the version, which counts tasks and edits
            handoff = service.accept_handoff(
                handoff_id, current_user.user_id, expected, request.override, request.reason)
            # an override ends the check on this handoff only; one on another may still hide it
            check_id = policy.open_check_id(db, current_user.user_id, handoff_id)
            if check_id is None:
                response = _whole(db, current_user, handoff)
            else:
                names = patient_names(db, {handoff.patient_id})
                response = locked_stub(handoff, names.get(handoff.patient_id), check_id)
    except VersionConflict:
        # another request was faster; its number counts the same tasks and edits
        if policy.open_check_id(db, current_user.user_id, handoff_id) is None:
            raise
        raise VersionConflict(None) from None

    return response


@router.post("/{handoff_id}/return", response_model=HandoffResponse)
def return_handoff(
    handoff_id: str,
    request: ReturnRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Send a submitted handoff back to draft (sender or receiver)."""

    service = HandoffService(db)
    with unit_of_work(db, Handoff, handoff_id):
        authorised = service.require_handoff(handoff_id)
        policy.require_participant(current_user, authorised)
        ensure_not_locked(db, authorised, current_user)
        handoff = service.return_handoff(
            handoff_id, current_user.user_id, request.reason, request.expected_version)
        response = _whole(db, current_user, handoff)

    return response


@router.post("/{handoff_id}/reassign", response_model=HandoffResponse)
def reassign_handoff(
    handoff_id: str,
    request: ReassignRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_role("admin")),
):
    """Move responsibility and that person's open tasks (admin only)."""

    service = HandoffService(db)
    with unit_of_work(db, Handoff, handoff_id):
        authorised = service.require_handoff(handoff_id)
        ensure_not_locked(db, authorised, current_user)
        handoff = service.reassign_handoff(
            handoff_id, current_user.user_id, request.to, request.reason,
            request.expected_version)
        response = _whole(db, current_user, handoff)

    return response


@router.post("/{handoff_id}/resolve-escalation", response_model=HandoffResponse)
def resolve_escalation(
    handoff_id: str,
    request: ResolveEscalationRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Put an escalated handoff back up for review."""

    service = HandoffService(db)
    with unit_of_work(db, Handoff, handoff_id):
        authorised = service.require_handoff(handoff_id)
        policy.require_participant(current_user, authorised)
        ensure_not_locked(db, authorised, current_user)
        handoff = service.resolve_escalation(
            handoff_id, current_user.user_id, request.action_taken, request.expected_version)
        response = _whole(db, current_user, handoff)

    return response


@router.post("/{handoff_id}/escalate", status_code=status.HTTP_200_OK)
def escalate_handoff(
    handoff_id: str,
    request: EscalateRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Manually escalate a handoff.

    An escalation must not be lost to a write that got in first: unless the caller
    named a version, the handoff is read again and the escalation tried again.
    """
    for attempt in range(ESCALATE_ATTEMPTS):
        try:
            return _escalate(db, handoff_id, request, current_user)
        except VersionConflict:
            if request.expected_version is not None or attempt == ESCALATE_ATTEMPTS - 1:
                raise


def _escalate(db: Session, handoff_id: str, request: EscalateRequest, current_user: CurrentUser):
    service = EscalationService(db)
    handoff_service = HandoffService(db)
    
    with unit_of_work(db, Handoff, handoff_id):
        authorised = handoff_service.require_handoff(handoff_id)
        policy.require_participant(current_user, authorised)
        ensure_not_locked(db, authorised, current_user)
        event = service.escalate_handoff(
            handoff_id=handoff_id,
            triggered_by="MANUAL",
            reason=request.reason,
            user_id=current_user.user_id,
            expected_version=request.expected_version,
        )
        response = {
            "escalation_event": {
                "id": event.id,
                "handoff_id": event.handoff_id,
                "triggered_by": event.triggered_by,
                "reason": event.reason,
                "action_taken": event.action_taken,
                "created_at": utc_iso(event.created_at),
            },
            "handoff_status": authorised.status.value,
        }

    return response


@router.post("/{handoff_id}/complete", response_model=HandoffResponse)
def complete_handoff(
    handoff_id: str,
    request: Optional[VersionedRequest] = None,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Mark handoff as completed."""
    
    service = HandoffService(db)
    with unit_of_work(db, Handoff, handoff_id):
        authorised = service.require_handoff(handoff_id)
        policy.require_participant(current_user, authorised)
        ensure_not_locked(db, authorised, current_user)
        handoff = service.complete_handoff(
            handoff_id, current_user.user_id, _expected(request))
        response = _whole(db, current_user, handoff)

    return response
