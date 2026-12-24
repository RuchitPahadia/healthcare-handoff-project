"""Database rows to the read-only views of app.domain."""

from enum import Enum
from typing import Optional

from sqlalchemy.orm import Session

from app.domain.types import FactView, HandoffView, TaskView
from app.models.handoff import Handoff
from app.models.handoff_item import ItemStatusEnum
from app.models.user import User
from app.repositories.fact_repo import HandoffFactRepository
from app.repositories.item_repo import HandoffItemRepository
from app.services.people import labels


def _value(member: Optional[Enum]) -> Optional[str]:
    return None if member is None else member.value


def handoff_view(db: Session, handoff: Handoff) -> HandoffView:
    """Facts in their listed order, tasks oldest first, users looked up once."""
    facts = HandoffFactRepository(db).find_by_handoff(handoff.id)
    items = sorted(HandoffItemRepository(db).find_by_handoff(handoff.id),
                   key=lambda i: (i.created_at, i.id))
    names = labels(db)  # the same words as on the pages
    active_ids = {row.id for row in db.query(User.id).filter(User.is_active.is_(True))}

    involved = {handoff.created_by, handoff.assigned_to} | {i.owner_id for i in items}
    return HandoffView(
        id=handoff.id,
        summary=handoff.diagnosis_summary or "",
        priority=handoff.priority.value,
        illness_severity=_value(handoff.illness_severity),
        allergy_status=handoff.allergy_status.value,
        follow_up_deadline=handoff.follow_up_deadline,
        facts=tuple(FactView(f.id, f.kind.value, dict(f.payload)) for f in facts),
        tasks=tuple(
            TaskView(
                id=i.id, title=i.title, item_type=i.item_type.value,
                description=i.description, due_date=i.due_date,
                owner_id=i.owner_id, owner_label=names.get(i.owner_id),
                owner_active=i.owner_id in active_ids, proposed_to=i.proposed_to,
                done=i.status == ItemStatusEnum.COMPLETED,
            )
            for i in items
        ),
        medication_notes=handoff.medication_changes,
        pending_test_notes=handoff.pending_tests,
        additional_notes=handoff.additional_notes,
        sender_id=handoff.created_by,
        receiver_id=handoff.assigned_to,
        sender_active=handoff.created_by in active_ids,
        receiver_active=handoff.assigned_to in active_ids,
        staff_labels=tuple(name for user_id, name in names.items()
                           if user_id in active_ids and user_id not in involved),
    )
