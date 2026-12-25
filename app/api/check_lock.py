"""While a user's receiver check is open, they see nothing of that patient's handoffs."""

from typing import Optional

from sqlalchemy.orm import Session

from app import policy
from app.dependencies import CurrentUser
from app.models.handoff import Handoff
from app.models.patient import Patient
from app.schemas.handoff import LockedHandoff


def ensure_not_locked(db: Session, handoff: Handoff, current_user: CurrentUser) -> None:
    """423 CHECK_IN_PROGRESS with details {check_id}. Admins are locked like anyone else."""
    policy.require_no_open_check(db, current_user.user_id, handoff.id)


def locked_stub(handoff: Handoff, patient_name: Optional[str], check_id: str) -> LockedHandoff:
    """The whole list entry of a locked handoff."""
    return LockedHandoff(id=handoff.id, patient_name=patient_name,
                         status=handoff.status.value, check_id=check_id)


def locked_entries(db: Session, current_user: CurrentUser, *where) -> list:
    """Every locked handoff the user may see, or those of one shift handover (`where`).

    Ordered by id and taken from nothing else: a filter, an order or a page applied here
    would say something about what is hidden.
    """
    me = current_user.user_id
    rows = (
        db.query(Handoff, Patient.name)
        .outerjoin(Patient, Patient.id == Handoff.patient_id)
        .filter(policy.visible_handoffs(current_user), policy.locked(me), *where)
        .order_by(Handoff.id)
        .all()
    )
    locks = policy.open_checks(db, me, [handoff.id for handoff, _ in rows])
    return [locked_stub(handoff, name, locks[handoff.id])
            for handoff, name in rows if handoff.id in locks]
