"""GET /me/tasks: the open tasks I own, those proposed to me, and questions to me."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import policy
from app.api.check_lock import locked_stub
from app.api.openings import unopened_ids
from app.api.v1.serializers import item_responses, patient_names
from app.db.database import get_db
from app.dependencies import CurrentUser, get_current_user
from app.models.handoff import Handoff, HandoffStatusEnum
from app.models.handoff_item import HandoffItem, ItemStatusEnum, TransferStateEnum
from app.models.handoff_question import HandoffQuestion
from app.schemas.me import MyTask, MyTasksResponse, UnopenedTask
from app.schemas.question import MyQuestion
from app.services.people import labels
from app.times import utc_iso

router = APIRouter(prefix="/me", tags=["me"])


def _entries(db: Session, user: CurrentUser, rows) -> list:
    """`rows` are (item, handoff). A locked handoff gives one entry, under its own id.

    Locked entries come first, by handoff id: their place among the others would show when
    the hidden task is due. For the same reason those of a handoff the user has not opened
    come next, by id.
    """
    locks = policy.open_checks(db, user.user_id, [h.id for _, h in rows])
    names = patient_names(db, {h.patient_id for _, h in rows})
    closed = unopened_ids(db, user, [h for _, h in rows]) - set(locks)
    full = iter(item_responses(
        db, [i for i, h in rows if h.id not in locks and h.id not in closed]))
    entries, stubbed = [], set()
    for item, handoff in rows:
        name = names.get(handoff.patient_id)
        if handoff.id in closed:
            entries.append(UnopenedTask(id=item.id, handoff_id=handoff.id, patient_name=name,
                                        handoff_status=handoff.status.value))
        elif handoff.id not in locks:
            entries.append(MyTask(
                **next(full).model_dump(), patient_name=name,
                handoff_status=handoff.status.value, handoff_assigned_to=handoff.assigned_to,
                may_open=policy.is_participant(user, handoff)))
        elif handoff.id not in stubbed:
            stubbed.add(handoff.id)
            entries.append(locked_stub(handoff, name, locks[handoff.id]))
    return sorted(entries, key=lambda e: (0, e.id) if getattr(e, "locked", False)
                  else (1, e.id) if getattr(e, "unopened", False) else (2, ""))


def _questions(db: Session, user: CurrentUser) -> list:
    """Unanswered questions on handoffs I sent, oldest first.

    Those of a locked handoff are left out altogether, so that not even their number shows.
    """
    rows = (
        db.query(HandoffQuestion, Handoff.patient_id)
        .join(Handoff, Handoff.id == HandoffQuestion.handoff_id)
        .filter(Handoff.created_by == user.user_id, HandoffQuestion.answered_at.is_(None))
        .order_by(HandoffQuestion.asked_at, HandoffQuestion.id)
        .all()
    )
    locks = policy.open_checks(db, user.user_id, [q.handoff_id for q, _ in rows])
    names = patient_names(db, {patient_id for _, patient_id in rows})
    called = labels(db) if rows else {}
    return [
        MyQuestion(
            id=q.id, handoff_id=q.handoff_id, patient_name=names.get(patient_id), about=q.about,
            text=q.text, asked_by_name=called.get(q.asked_by), asked_at=utc_iso(q.asked_at))
        for q, patient_id in rows if q.handoff_id not in locks
    ]


@router.get("/tasks", response_model=MyTasksResponse)
def my_tasks(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Soonest due first; tasks without a due date last."""
    me = current_user.user_id
    query = (
        db.query(HandoffItem, Handoff)
        .join(Handoff, Handoff.id == HandoffItem.handoff_id)
        .filter(HandoffItem.status != ItemStatusEnum.COMPLETED)
        .order_by(HandoffItem.due_date.is_(None), HandoffItem.due_date, HandoffItem.id)
    )
    owned = query.filter(HandoffItem.owner_id == me).all()
    # nothing is offered to anyone while the handoff is still being written
    proposed = query.filter(
        HandoffItem.proposed_to == me,
        HandoffItem.transfer_state == TransferStateEnum.PROPOSED,
        Handoff.status != HandoffStatusEnum.DRAFT,
    ).all()
    # what is offered in a handoff is read there first; a task somebody owns must not vanish
    offered = [entry for entry in _entries(db, current_user, proposed)
               if not getattr(entry, "unopened", False)]
    return MyTasksResponse(owned=_entries(db, current_user, owned),
                           proposed=offered,
                           questions=_questions(db, current_user))
