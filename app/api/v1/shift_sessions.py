"""Shift handover endpoints. None of them sends or accepts a handoff."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import policy
from app.api.check_lock import locked_entries
from app.api.v1.handoffs import URGENT
from app.api.v1.search import MAX_SEARCH, patient_matches
from app.api.v1.serializers import entries_for, patient_labels
from app.db.database import get_db
from app.db.unit_of_work import unit_of_work
from app.dependencies import CurrentUser, get_current_user
from app.models.handoff import Handoff
from app.models.patient import Patient
from app.models.shift_session import ShiftSession
from app.schemas.common import MAX_OFFSET
from app.schemas.handoff import VersionedRequest
from app.schemas.shift import (
    Candidate, CandidateList, ShiftAdd, ShiftList, ShiftPage, ShiftResponse, ShiftStart,
    ShiftTakeOut, TakenOut,
)
from app.services.people import labels
from app.services.shift_service import ShiftService, held_by
from app.services.ward_service import ward_names
from app.times import utc_iso

router = APIRouter(prefix="/shift-sessions", tags=["shift handover"])

# Every mutating route keeps the row it authorised in a variable, as in handoffs.py: the
# version check then refuses the write if anyone changed it after the access check.


def _sessions(db: Session, user: CurrentUser, shifts: List[ShiftSession]) -> List[ShiftResponse]:
    """Names and counts are looked up once per list, not once per row."""
    if not shifts:
        return []
    wards = ward_names(db, [s.ward_id for s in shifts])
    called = labels(db)
    progress = ShiftService(db).progress(user, [s.id for s in shifts])
    sessions = []
    for s in shifts:
        total, done = progress.get(s.id, (0, 0))
        sessions.append(ShiftResponse(
            id=s.id, ward_id=s.ward_id, ward_name=wards[s.ward_id],
            sender_id=s.sender_id, sender_name=called[s.sender_id],
            receiver_id=s.receiver_id, receiver_name=called[s.receiver_id],
            started_at=utc_iso(s.started_at), ended_at=utc_iso(s.ended_at),
            version=s.version, total=total, done=done))
    return sessions


def _page(db: Session, user: CurrentUser, shift: ShiftSession) -> ShiftPage:
    """The session with its handoffs in the order of sort=urgent.

    Locked ones are in `locked` only, as in GET /handoffs. After the end a returned draft can
    get another receiver: the old one, who may no longer see it, does not find it here either.
    """
    inside = Handoff.session_id == shift.id
    rows = db.query(Handoff).filter(
        inside, policy.visible_handoffs(user), policy.not_locked(user.user_id),
    ).order_by(*URGENT).all()
    locked = locked_entries(db, user, inside)
    # a check started since the rows were read still hides its handoff
    hidden = {entry.id for entry in locked}
    taken_out = ShiftService(db).taken_out(shift.id, user)
    patients = patient_labels(db, {patient_id for _, patient_id in taken_out})
    return ShiftPage(
        **dict(_sessions(db, user, [shift])[0]),
        items=entries_for(db, user, [h for h in rows if h.id not in hidden]),
        locked=locked,
        taken_out=[TakenOut(handoff_id=handoff_id, patient_name=name, patient_mrn=mrn)
                   for handoff_id, (name, mrn) in (
                       (handoff_id, patients.get(patient_id, (None, None)))
                       for handoff_id, patient_id in taken_out)],
    )


@router.get("/candidates", response_model=CandidateList)
def list_candidates(
    q: str = Query("", max_length=MAX_SEARCH),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """The patients of the caller's ward, those the caller holds first."""
    policy.require_ward(current_user)
    held = held_by(current_user.user_id)
    query = db.query(Patient, held).filter(policy.in_ward(Patient, current_user.ward_id))
    found = patient_matches(q)
    if found is not None:
        query = query.filter(found)
    rows = query.order_by(held.desc(), func.lower(Patient.name), Patient.id
                          ).offset(offset).limit(limit).all()
    sessions = ShiftService(db).open_sessions(current_user.user_id, [p.id for p, _ in rows])
    return CandidateList(total=query.count(), limit=limit, offset=offset, items=[
        Candidate(id=p.id, name=p.name, mrn=p.mrn,
                  date_of_birth=p.date_of_birth.isoformat() if p.date_of_birth else None,
                  held=is_held, session_id=sessions.get(p.id))
        for p, is_held in rows])


@router.post("", response_model=ShiftPage, status_code=status.HTTP_201_CREATED)
def start_session(
    request: ShiftStart,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Start a shift handover: one empty draft for each patient, all or none."""
    with unit_of_work(db):
        shift = ShiftService(db).start(current_user, request.receiver_id, request.patient_ids)
        response = _page(db, current_user, shift)
    return response


@router.get("", response_model=ShiftList)
def list_sessions(
    is_open: Optional[bool] = Query(None, alias="open"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Shift handovers the caller sends or receives, newest first."""
    query = db.query(ShiftSession).filter(policy.visible_sessions(current_user))
    if is_open is not None:
        query = query.filter(ShiftSession.ended_at.is_(None) if is_open
                             else ShiftSession.ended_at.is_not(None))
    rows = query.order_by(ShiftSession.started_at.desc(), ShiftSession.id.desc()
                          ).offset(offset).limit(limit).all()
    return ShiftList(total=query.count(), limit=limit, offset=offset,
                     items=_sessions(db, current_user, rows))


@router.get("/{session_id}", response_model=ShiftPage)
def get_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    shift = ShiftService(db).require_session(session_id)
    policy.require_session_party(current_user, shift)
    return _page(db, current_user, shift)


@router.post("/{session_id}/patients", response_model=ShiftPage)
def add_patients(
    session_id: str,
    request: ShiftAdd,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Add patients late (sender only)."""
    service = ShiftService(db)
    with unit_of_work(db, ShiftSession, session_id):
        shift = service.require_session(session_id)
        policy.require_session_sender(current_user, shift)
        service.add(shift, request.patient_ids, request.expected_version)
        response = _page(db, current_user, shift)
    return response


@router.post("/{session_id}/take-out", response_model=ShiftPage)
def take_out(
    session_id: str,
    request: ShiftTakeOut,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Take a draft out of the shift handover (sender only). It stays a draft."""
    service = ShiftService(db)
    # no handoff_id here: the caller may name one they are not allowed to see, and a conflict
    # would tell them its version
    with unit_of_work(db, ShiftSession, session_id):
        shift = service.require_session(session_id)
        policy.require_session_sender(current_user, shift)
        service.take_out(shift, request.handoff_id, request.expected_version)
        response = _page(db, current_user, shift)
    return response


@router.post("/{session_id}/end", response_model=ShiftPage)
def end_session(
    session_id: str,
    request: Optional[VersionedRequest] = None,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """End the shift handover once every patient is accepted, overridden or returned."""
    service = ShiftService(db)
    with unit_of_work(db, ShiftSession, session_id):
        shift = service.require_session(session_id)
        policy.require_session_party(current_user, shift)
        service.end(shift, current_user.user_id, request.expected_version if request else None)
        response = _page(db, current_user, shift)
    return response
