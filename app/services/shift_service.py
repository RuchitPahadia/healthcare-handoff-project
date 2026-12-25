"""Shift handovers: one person hands several patients of a ward to one other.

A session only groups handoffs. Each is sent, checked and accepted on its own, by the calls
every handoff has, and nothing here does that for more than one. Services flush, routes commit.

Every change writes the session row first. That takes the lock and refuses a caller who read
an older version; what a change depends on is read after it, so it cannot be out of date.
"""

import uuid
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app import policy
from app.db.versioning import check_version, touch
from app.dependencies import CurrentUser
from app.exceptions import (
    AlreadyInSession, CheckInProgress, InvalidStateTransition, ResourceNotFound, SessionEnded,
    SessionFull, SessionNotFinished,
)
from app.models.audit_log import AuditActionEnum, AuditLog
from app.models.handoff import Handoff, HandoffStatusEnum
from app.models.patient import Patient
from app.models.shift_session import ShiftSession
from app.services.audit_service import AuditService
from app.services.handoff_service import HandoffService

ENTITY = "SHIFT_SESSION"
MAX_PATIENTS = 60

_of_handoff = (AuditLog.entity_type == "HANDOFF", AuditLog.entity_id == Handoff.id)

ACCEPTED = Handoff.status.in_((HandoffStatusEnum.ACCEPTED, HandoffStatusEnum.COMPLETED))
_last_returned_by = (
    select(AuditLog.user_id).where(*_of_handoff, AuditLog.action == AuditActionEnum.RETURN)
    .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(1)
    .correlate(Handoff).scalar_subquery())
RETURNED = and_(Handoff.status == HandoffStatusEnum.DRAFT, _last_returned_by != Handoff.created_by)
# A patient is done when somebody else took over, or said that they do not. A handoff that its
# sender pulled back is not: the receiver has decided nothing.
DONE = or_(ACCEPTED, RETURNED)


def held_by(user_id: str):
    """Whether the user holds a patient: they are responsible in the handoff that was accepted
    last, or nobody has accepted one and they created the patient.

    Resolving an escalation clears accepted_at while the one who accepted stays responsible;
    the audit record remains. A patient the user's own check hides is not held, whatever the
    hidden handoffs say.
    """
    recorded = select(func.max(AuditLog.created_at)).where(
        *_of_handoff,
        AuditLog.action.in_((AuditActionEnum.ACCEPT, AuditActionEnum.ACCEPT_OVERRIDE)),
    ).correlate(Handoff).scalar_subquery()
    accepted = func.coalesce(Handoff.accepted_at, recorded)
    holder = (
        select(Handoff.responsible_id)
        .where(Handoff.patient_id == Patient.id, accepted.is_not(None))
        .order_by(accepted.desc(), Handoff.id.desc()).limit(1)
        .correlate(Patient).scalar_subquery())
    return case((policy.patient_locked(user_id), False), (holder == user_id, True),
                (and_(holder.is_(None), Patient.created_by == user_id), True), else_=False)


class ShiftService:
    def __init__(self, db: Session):
        self.db = db
        self.handoffs = HandoffService(db)
        self.audit = AuditService(db)

    def require_session(self, session_id: str) -> ShiftSession:
        shift = self.db.get(ShiftSession, session_id)
        if shift is None:
            raise ResourceNotFound("ShiftSession", session_id)
        return shift

    # ---------------------------------------------------------------- reading

    def open_sessions(self, sender_id: str, patient_ids: Iterable[str]) -> Dict[str, str]:
        """{patient id: session id} of those in an open session of this sender."""
        return dict(
            self.db.query(Handoff.patient_id, Handoff.session_id)
            .join(ShiftSession, ShiftSession.id == Handoff.session_id)
            .filter(ShiftSession.sender_id == sender_id, ShiftSession.ended_at.is_(None),
                    Handoff.patient_id.in_(list(patient_ids))).all())

    def progress(self, user: CurrentUser, session_ids: List[str]) -> Dict[str, Tuple[int, int]]:
        """{session id: (total, done)} of the handoffs the user may see.

        The reduced entry of a locked draft does not say that it was returned, so neither
        does this: it counts as not done.
        """
        done = or_(ACCEPTED, and_(RETURNED, policy.not_locked(user.user_id)))
        rows = (
            self.db.query(Handoff.session_id, func.count(Handoff.id), func.sum(case((done, 1), else_=0)))
            .filter(Handoff.session_id.in_(session_ids), policy.visible_handoffs(user))
            .group_by(Handoff.session_id))
        return {session_id: (total, finished) for session_id, total, finished in rows}

    def taken_out(self, session_id: str, user: CurrentUser) -> List[Tuple[str, str]]:
        """(handoff id, patient id) of what was taken out and the user may see, oldest first."""
        rows = self.db.query(AuditLog.new_values).filter(
            AuditLog.entity_type == ENTITY, AuditLog.entity_id == session_id,
            AuditLog.action == AuditActionEnum.SESSION_TAKE_OUT,
        ).order_by(AuditLog.created_at, AuditLog.id)
        taken = [(row.new_values["handoff_ids"][0], row.new_values["patient_ids"][0]) for row in rows]
        visible = {id for (id,) in self.db.query(Handoff.id).filter(
            Handoff.id.in_([handoff_id for handoff_id, _ in taken]), policy.visible_handoffs(user))}
        return [pair for pair in taken if pair[0] in visible]

    # ---------------------------------------------------------------- changing

    def start(self, user: CurrentUser, receiver_id: str, patient_ids: List[str]) -> ShiftSession:
        """A session and one empty draft for each patient, or nothing."""
        policy.require_ward(user)
        policy.require_known_user(self.db, receiver_id)
        shift = ShiftSession(id=str(uuid.uuid4()), ward_id=user.ward_id,
                             sender_id=user.user_id, receiver_id=receiver_id)
        self.db.add(shift)
        self.db.flush()
        self._write_drafts(shift, patient_ids, "SESSION_START",
                           {"ward_id": shift.ward_id, "receiver_id": receiver_id})
        return shift

    def add(self, shift: ShiftSession, patient_ids: List[str],
            expected_version: Optional[int] = None) -> None:
        """Patients who came late, under the same rules."""
        self._change(shift, expected_version)
        self._write_drafts(shift, patient_ids, "SESSION_ADD")

    def take_out(self, shift: ShiftSession, handoff_id: str,
                 expected_version: Optional[int] = None) -> None:
        """The draft leaves the session and stays an ordinary draft."""
        self._change(shift, expected_version)
        handoff = self.db.query(Handoff).filter(
            Handoff.id == handoff_id, Handoff.session_id == shift.id,
        ).populate_existing().with_for_update().first()
        if handoff is None:
            raise ResourceNotFound("Handoff", handoff_id)
        policy.require_no_open_check(self.db, shift.sender_id, handoff.id)
        if handoff.status != HandoffStatusEnum.DRAFT:
            raise InvalidStateTransition(handoff.status.value, "TAKE_OUT")
        handoff.session_id = None
        self._record(shift, shift.sender_id, "SESSION_TAKE_OUT", [(handoff.patient_id, handoff.id)])

    def end(self, shift: ShiftSession, user_id: str,
            expected_version: Optional[int] = None) -> None:
        """Only when every patient is accepted, overridden or returned."""
        self._change(shift, expected_version, ended_at=datetime.utcnow())
        rows = self.db.query(
            Handoff.id, Handoff.patient_id, case((DONE, True), else_=False).label("done"),
        ).filter(Handoff.session_id == shift.id).order_by(Handoff.id).with_for_update().all()
        # before anything is said about them: the caller's own check may hide one
        locks = policy.open_checks(self.db, user_id, [row.id for row in rows])
        if locks:
            raise CheckInProgress(locks[min(locks)])
        unfinished = [row.id for row in rows if not row.done]
        if unfinished:
            raise SessionNotFinished(unfinished)
        self._record(shift, user_id, "SESSION_END", [(row.patient_id, row.id) for row in rows])

    # ---------------------------------------------------------------- inside

    def _change(self, shift: ShiftSession, expected_version: Optional[int], **values) -> None:
        if shift.ended_at is not None:
            raise SessionEnded()
        check_version(shift, expected_version)
        for name, value in values.items():
            setattr(shift, name, value)
        touch(shift)
        self.db.flush()

    def _write_drafts(self, shift: ShiftSession, patient_ids: List[str], action: str,
                      details: Optional[dict] = None) -> None:
        """Our write holds the lock, so everything is decided on what is stored now."""
        total = self.db.query(func.count(Handoff.id)).filter(Handoff.session_id == shift.id).scalar()
        if total + len(patient_ids) > MAX_PATIENTS:
            raise SessionFull(MAX_PATIENTS, total)
        policy.require_still_in_ward(self.db, shift, patient_ids)
        policy.require_patients_not_locked(self.db, shift.sender_id, patient_ids)
        taken = self.open_sessions(shift.sender_id, patient_ids)
        if taken:
            raise AlreadyInSession([p for p in patient_ids if p in taken])
        drafts = [
            # Empty on purpose, allergies included: nobody has looked at this patient yet.
            (patient_id, self.handoffs.create_handoff(
                patient_id=patient_id, created_by=shift.sender_id, assigned_to=shift.receiver_id,
                priority="MEDIUM", diagnosis_summary="", session_id=shift.id).id)
            for patient_id in patient_ids]
        self._record(shift, shift.sender_id, action, drafts, details)

    def _record(self, shift: ShiftSession, user_id: str, action: str,
                handoffs: List[Tuple[str, str]], details: Optional[dict] = None) -> None:
        self.audit.log_action(user_id, ENTITY, shift.id, action, new_values={
            **(details or {}),
            "patient_ids": [patient_id for patient_id, _ in handoffs],
            "handoff_ids": [handoff_id for _, handoff_id in handoffs]})
