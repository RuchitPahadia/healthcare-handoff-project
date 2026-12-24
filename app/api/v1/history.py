"""The past of a handoff, read from the audit log.

Audit rows hold reasons and old and new values, which can be clinical text or what a
check asks. So only the actions listed here are shown, and of a row only its time, its
actor and, for a reassignment, the id of the new responsible person. The time a check
took comes from its questions, and only as a number of seconds.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app import policy
from app.api.check_lock import ensure_not_locked
from app.db.database import get_db
from app.dependencies import CurrentUser, get_current_user
from app.models.audit_log import AuditActionEnum as Action, AuditLog
from app.models.handoff_question import HandoffQuestion
from app.models.receiver_check import ReceiverCheck
from app.schemas.history import History, HistoryEntry
from app.services.check_service import check_seconds
from app.services.handoff_service import HandoffService
from app.services.people import labels
from app.times import utc_iso

router = APIRouter(prefix="/handoffs", tags=["handoffs"])

# Keyed by entity type too: tasks are also created and reassigned. Listed in the order
# of a handoff's life, which is the order of rows written at the same moment: an override
# that ends an open check fails it first, a pass comes before the acceptance it allows.
EVENTS = {
    ("HANDOFF", Action.CREATE): "CREATED",
    ("HANDOFF", Action.SUBMIT): "SENT",
    ("HANDOFF_QUESTION", Action.QUESTION_ASK): "QUESTION_ASKED",
    ("HANDOFF_QUESTION", Action.QUESTION_ANSWER): "QUESTION_ANSWERED",
    ("HANDOFF", Action.RETURN): "RETURNED",
    ("RECEIVER_CHECK", Action.CHECK_FAIL): "CHECK_FAILED",
    ("RECEIVER_CHECK", Action.CHECK_PASS): "CHECK_PASSED",
    ("HANDOFF", Action.ACCEPT): "ACCEPTED",
    ("HANDOFF", Action.ACCEPT_OVERRIDE): "ACCEPTED_BY_OVERRIDE",
    ("HANDOFF", Action.ESCALATE): "ESCALATED",
    ("HANDOFF", Action.RESOLVE): "ESCALATION_RESOLVED",
    ("HANDOFF", Action.REASSIGN): "REASSIGNED",
    ("HANDOFF", Action.COMPLETE): "COMPLETED",
}
RANK = {key: rank for rank, key in enumerate(EVENTS)}


def _actions(entity_type: str):
    return [action for kind, action in EVENTS if kind == entity_type]


def _rows(db: Session, handoff_id: str) -> list:
    """The listed audit rows of the handoff, its checks and its questions, oldest first."""
    checks = select(ReceiverCheck.id).where(ReceiverCheck.handoff_id == handoff_id)
    questions = select(HandoffQuestion.id).where(HandoffQuestion.handoff_id == handoff_id)
    rows = db.query(
        AuditLog.id, AuditLog.entity_type, AuditLog.entity_id, AuditLog.action, AuditLog.user_id,
        AuditLog.created_at, AuditLog.new_values,
    ).filter(or_(
        and_(AuditLog.entity_type == "HANDOFF", AuditLog.entity_id == handoff_id,
             AuditLog.action.in_(_actions("HANDOFF"))),
        and_(AuditLog.entity_type == "RECEIVER_CHECK", AuditLog.entity_id.in_(checks),
             AuditLog.action.in_(_actions("RECEIVER_CHECK"))),
        and_(AuditLog.entity_type == "HANDOFF_QUESTION", AuditLog.entity_id.in_(questions),
             AuditLog.action.in_(_actions("HANDOFF_QUESTION"))),
    )).all()
    return sorted(rows, key=lambda r: (r.created_at, RANK[r.entity_type, r.action], r.id))


@router.get("/{handoff_id}/history", response_model=History)
def get_history(
    handoff_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """What happened to the handoff, oldest first."""
    handoff = HandoffService(db).require_handoff(handoff_id)
    policy.require_participant(current_user, handoff)
    ensure_not_locked(db, handoff, current_user)

    called = labels(db)
    seconds = check_seconds(db, ReceiverCheck.handoff_id == handoff.id)
    items = []
    for row in _rows(db, handoff.id):
        event = EVENTS[row.entity_type, row.action]
        to = (row.new_values or {}).get("responsible_id") if event == "REASSIGNED" else None
        items.append(HistoryEntry(
            at=utc_iso(row.created_at), event=event,
            by_name=called.get(row.user_id), to_name=called.get(to),
            # only the two ends of a check are listed under its id
            seconds=seconds.get(row.entity_id)))
    return History(items=items)
