"""Until its receiver has opened a handoff, lists give them nothing of its content.

docs/EVALUATION.md, Amendment 5. "Opened" means that the API sent this person the whole
handoff in its present content version. Only the receiver is meant: they take the check.
"""

from datetime import datetime
from typing import List, Set

from sqlalchemy import insert, literal, select
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser
from app.models.handoff import Handoff
from app.models.handoff_opening import HandoffOpening


def unopened_ids(db: Session, user: CurrentUser, handoffs: List[Handoff]) -> Set[str]:
    """Those among these that the user receives and has not opened. One query for a page."""
    received = {h.id: h.content_version for h in handoffs if h.assigned_to == user.user_id}
    if not received:
        return set()
    rows = db.query(HandoffOpening.handoff_id, HandoffOpening.content_version).filter(
        HandoffOpening.user_id == user.user_id, HandoffOpening.handoff_id.in_(list(received)))
    opened = {row.handoff_id for row in rows if received[row.handoff_id] == row.content_version}
    return set(received) - opened


def note_opened(db: Session, user: CurrentUser, handoff: Handoff) -> bool:
    """Call where a whole handoff goes to the user. True if something was written, which the
    caller commits. Opening it again writes nothing, so that a read stays a read."""
    if not unopened_ids(db, user, [handoff]):
        return False
    key = {"handoff_id": handoff.id, "user_id": user.user_id,
           "content_version": handoff.content_version}
    table = HandoffOpening.__table__
    # two tabs may open it at once: the second finds the row and adds none
    there = select(literal(1)).where(*(table.c[name] == value for name, value in key.items()))
    db.execute(insert(table).from_select(
        [*key, "opened_at"],
        select(*(literal(value, table.c[name].type) for name, value in key.items()),
               literal(datetime.utcnow(), table.c.opened_at.type)).where(~there.exists())))
    return True
