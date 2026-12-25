"""Who may do what. Every route asks here; nothing else decides.

The table is in docs/API_CONTRACT.md. The require_* functions raise 403.
Role-only rules ("doctor, admin") stay on the route as require_role.
"""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import false, or_, select, true
from sqlalchemy.orm import Session, aliased

from app.exceptions import CheckInProgress, Forbidden, InvalidAssignee, InvalidReceiver, ResourceNotFound, Unauthorized
from app.models.handoff import Handoff
from app.models.handoff_item import HandoffItem
from app.models.patient import Patient
from app.models.receiver_check import CheckStatusEnum, ReceiverCheck
from app.models.shift_session import ShiftSession
from app.models.user import User

if TYPE_CHECKING:
    from app.dependencies import CurrentUser


# Wards are compared in the next two functions and nowhere else. No ward never matches no
# ward: "== None" would become IS NULL, and everybody without a ward would share one.

def in_ward(model, ward_id: Optional[str]):
    """Filter for the people or the patients of a ward."""
    return false() if ward_id is None else model.ward_id == ward_id


def require_own_ward(user: "CurrentUser", ward_id: str) -> None:
    """The people of a ward are shown to themselves and to admins."""
    if not user.is_admin() and (user.ward_id is None or user.ward_id != ward_id):
        raise Forbidden("That is not your ward")


def _involves(user_id: str):
    """Handoffs the user sent, received or has a task in."""
    return or_(
        Handoff.created_by == user_id,
        Handoff.assigned_to == user_id,
        Handoff.responsible_id == user_id,
        Handoff.id.in_(select(HandoffItem.handoff_id).where(HandoffItem.assigned_to == user_id)),
    )


def visible_handoffs(user: "CurrentUser"):
    """Filter for a handoff list: everything for an admin."""
    return true() if user.is_admin() else _involves(user.user_id)


def visible_patients(user: "CurrentUser", besides: str = ""):
    """Filter for patients: those the user created, meets in a handoff or has in their ward.
    `besides` is a handoff that does not count."""
    if user.is_admin():
        return true()
    return or_(
        Patient.created_by == user.user_id,
        Patient.id.in_(select(Handoff.patient_id).where(
            _involves(user.user_id), Handoff.id != besides)),
        in_ward(Patient, user.ward_id),
    )


def require_patient_access(db: Session, user: "CurrentUser", patient: Patient) -> None:
    """The same rule as the patient list, for one patient."""
    found = db.query(Patient.id).filter(Patient.id == patient.id, visible_patients(user)).first()
    if found is None:
        raise Forbidden("Not authorized for this patient")


def require_ward(user: "CurrentUser") -> None:
    if user.ward_id is None:
        raise Forbidden("You are not in a ward. An admin can put you in one")


def require_creator(user: "CurrentUser") -> None:
    """Who may add patients and handoffs at all: a nurse or intern only once an admin has
    put them in a ward, so that signing up gives no such power."""
    if not user.has_role("doctor", "admin"):
        require_ward(user)


def require_may_hand_over(db: Session, user: "CurrentUser", patient_id: str,
                          besides: str = "") -> None:
    """A nurse or intern hands over patients of their own ward, also when they may see others."""
    require_creator(user)
    allowed = (visible_patients(user, besides) if user.has_role("doctor", "admin")
               else in_ward(Patient, user.ward_id))
    if db.query(Patient.id).filter(Patient.id == patient_id, allowed).first() is None:
        raise Forbidden("Not authorized for this patient")


def _is_participant(user: "CurrentUser", handoff: Handoff) -> bool:
    return user.is_admin() or user.user_id in (
        handoff.created_by, handoff.assigned_to, handoff.responsible_id)


is_participant = _is_participant


def require_participant(user: "CurrentUser", handoff: Handoff) -> None:
    """Sender, receiver, responsible person or admin."""
    if not _is_participant(user, handoff):
        raise Forbidden("Not authorized for this handoff")


def require_sender(user: "CurrentUser", handoff: Handoff) -> None:
    """The sender alone: an admin cannot rewrite someone else's handoff."""
    if user.user_id != handoff.created_by:
        raise Forbidden("Only the sender can change this handoff")


def require_receiver(user: "CurrentUser", handoff: Handoff) -> None:
    """The receiver alone: nobody accepts responsibility on someone's behalf."""
    if user.user_id != handoff.assigned_to:
        raise Forbidden("Only the receiver can accept this handoff")


def require_questioner(user: "CurrentUser", handoff: Handoff) -> None:
    """The receiver or the responsible person, unless they sent it themselves."""
    if (user.user_id == handoff.created_by
            or user.user_id not in (handoff.assigned_to, handoff.responsible_id)):
        raise Forbidden("Only the person taking over can ask the sender")


def require_answerer(user: "CurrentUser", handoff: Handoff) -> None:
    """The sender alone, as for the handoff itself."""
    if user.user_id != handoff.created_by:
        raise Forbidden("Only the sender can answer a question")


def require_item_access(user: "CurrentUser", handoff: Handoff, item: HandoffItem) -> None:
    """Sender, receiver, admin or the person the task is assigned to."""
    if item.assigned_to != user.user_id and not _is_participant(user, handoff):
        raise Forbidden("Not authorized for this item")


# While a check is open its taker is locked out of every handoff of that patient: the
# others often list the same medicines and allergies.


def own_open_check(user_id: str) -> tuple:
    """Filter for the user's open checks."""
    return ReceiverCheck.receiver_id == user_id, ReceiverCheck.status == CheckStatusEnum.OPEN


def _checked_patients(user_id: str):
    checked = aliased(Handoff)  # or the subquery would correlate with the outer handoffs
    return (select(checked.patient_id)
            .join(ReceiverCheck, ReceiverCheck.handoff_id == checked.id)
            .where(*own_open_check(user_id)))


def locked(user_id: str):
    """Filter for the handoffs the user's open checks hide."""
    return Handoff.patient_id.in_(_checked_patients(user_id))


def patient_locked(user_id: str):
    """Filter for the patients whose handoffs the user's open checks hide."""
    return Patient.id.in_(_checked_patients(user_id))


def not_locked(user_id: str):
    """Filter for a handoff list: without what the user's open checks hide."""
    return ~locked(user_id)


def open_checks(db: Session, user_id: str, handoff_ids: list) -> dict:
    """{handoff_id: check_id} of the locked handoffs among these.

    The check on the handoff itself if there is one, else the oldest one on the patient.
    """
    if not handoff_ids:
        return {}
    checks = (
        db.query(ReceiverCheck.id, ReceiverCheck.handoff_id, Handoff.patient_id)
        .join(Handoff, Handoff.id == ReceiverCheck.handoff_id)
        .filter(*own_open_check(user_id))
        .order_by(ReceiverCheck.created_at, ReceiverCheck.id)
        .all()
    )
    if not checks:
        return {}
    own = {c.handoff_id: c.id for c in checks}
    patient: dict = {}
    for check in checks:
        patient.setdefault(check.patient_id, check.id)
    rows = db.query(Handoff.id, Handoff.patient_id).filter(
        Handoff.id.in_(handoff_ids), Handoff.patient_id.in_(list(patient)))
    return {row.id: own.get(row.id, patient[row.patient_id]) for row in rows}


def open_check_id(db: Session, user_id: str, handoff_id: str):
    """The check that locks the handoff for this user, or None."""
    return open_checks(db, user_id, [handoff_id]).get(handoff_id)


def require_no_open_check(db: Session, user_id: str, handoff_id: str) -> None:
    """While a user's check is open they may not read the handoff, admin or not."""
    check_id = open_check_id(db, user_id, handoff_id)
    if check_id is not None:
        raise CheckInProgress(check_id)


def require_patients_not_locked(db: Session, user_id: str, patient_ids: list) -> None:
    """For handoffs that are not there yet."""
    check_id = (
        db.query(ReceiverCheck.id)
        .join(Handoff, Handoff.id == ReceiverCheck.handoff_id)
        .filter(Handoff.patient_id.in_(patient_ids), *own_open_check(user_id))
        .order_by(ReceiverCheck.created_at, ReceiverCheck.id)
        .limit(1)
        .scalar()
    )
    if check_id is not None:
        raise CheckInProgress(check_id)


# ── shift handover ───────────────────────────────────────────────────────────

def visible_sessions(user: "CurrentUser"):
    """Filter for shift handovers: those the user sends or receives."""
    if user.is_admin():
        return true()
    return or_(ShiftSession.sender_id == user.user_id, ShiftSession.receiver_id == user.user_id)


def require_session_party(user: "CurrentUser", shift: ShiftSession) -> None:
    if not user.is_admin() and user.user_id not in (shift.sender_id, shift.receiver_id):
        raise Forbidden("Not authorized for this shift handover")


def require_session_sender(user: "CurrentUser", shift: ShiftSession) -> None:
    """The sender alone, as for a handoff."""
    if user.user_id != shift.sender_id:
        raise Forbidden("Only the sender can change this shift handover")


def require_still_in_ward(db: Session, shift: ShiftSession, patient_ids: list) -> None:
    """Sender, receiver and patients are all in the ward of the shift handover.

    Read from the database, not from the session: for use after a write has its lock.
    """
    rows = db.query(User.id).filter(
        User.id.in_((shift.sender_id, shift.receiver_id)), User.is_active.is_(True),
        in_ward(User, shift.ward_id)).with_for_update()
    people = {row.id for row in rows}
    if shift.sender_id not in people:
        raise Forbidden("You are not in the ward of this shift handover")
    rows = db.query(Patient.id).filter(
        Patient.id.in_(patient_ids), in_ward(Patient, shift.ward_id)).with_for_update()
    if {row.id for row in rows} != set(patient_ids):
        raise Forbidden("Not every patient is in your ward")
    if shift.receiver_id not in people or shift.receiver_id == shift.sender_id:
        raise InvalidReceiver("The receiver has to be another active person of the ward", 400)


# ── who can be given work ────────────────────────────────────────────────────

def require_known_user(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise ResourceNotFound("User", user_id)
    return user


def require_still_active(db: Session, sender_id: str, receiver_id: str) -> None:
    """Read from the database, not from the session: for use after a write has its lock."""
    rows = db.query(User.id).filter(
        User.id.in_((sender_id, receiver_id)), User.is_active.is_(True)).with_for_update()
    active = {row.id for row in rows}
    if sender_id not in active:
        raise Unauthorized("This account is no longer active")
    if receiver_id not in active:
        raise InvalidReceiver("The receiver's account is not active")


def require_valid_receiver(db: Session, receiver_id: str, sender_id: str) -> None:
    """A handoff goes to another, active user."""
    receiver = require_known_user(db, receiver_id)
    if not receiver.is_active:
        raise InvalidReceiver("The receiver's account is not active")
    if receiver.id == sender_id:
        raise InvalidReceiver("A handoff cannot be sent to its own sender")


def require_valid_assignee(db: Session, assignee_id: str) -> None:
    """A task goes to an active user."""
    if not require_known_user(db, assignee_id).is_active:
        raise InvalidAssignee("The assignee's account is not active")
