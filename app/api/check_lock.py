"""While a user's receiver check is open, they see nothing of that handoff."""

from typing import Optional

from sqlalchemy.orm import Session

from app import policy
from app.dependencies import CurrentUser
from app.models.handoff import Handoff
from app.models.patient import Patient
from app.models.receiver_check import ReceiverCheck
from app.schemas.handoff import LockedHandoff


def ensure_not_locked(db: Session, handoff: Handoff, current_user: CurrentUser) -> None:
    """423 CHECK_IN_PROGRESS with details {check_id}. Admins are locked like anyone else."""
    policy.require_no_open_check(db, current_user.user_id, handoff.id)


def locked_stub(handoff: Handoff, patient_name: Optional[str], check_id: str) -> LockedHandoff:
    """The whole list entry of a locked handoff."""
    return LockedHandoff(id=handoff.id, patient_name=patient_name,
                         status=handoff.status.value, check_id=check_id)


def locked_entries(db: Session, current_user: CurrentUser) -> list:
    """Every handoff the user may see and has an open check on.

    Ordered by id and taken from nothing else: a filter, an order or a page applied here
    would say something about what is hidden.
    """
    rows = (
        db.query(Handoff, ReceiverCheck.id, Patient.name)
        .join(ReceiverCheck, ReceiverCheck.handoff_id == Handoff.id)
        .outerjoin(Patient, Patient.id == Handoff.patient_id)
        .filter(policy.visible_handoffs(current_user),
                *policy.own_open_check(current_user.user_id))
        .order_by(Handoff.id)
    )
    return [locked_stub(handoff, name, check_id) for handoff, check_id, name in rows]
