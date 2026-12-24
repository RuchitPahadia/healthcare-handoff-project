"""Asking the sender and answering. Services flush, routes commit.

Neither changes the handoff, except an answer that sends it back to draft.
"""

import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from app import policy
from app.dependencies import CurrentUser
from app.domain import receiver_check
from app.exceptions import (
    AlreadyAnswered, InvalidStateTransition, ResourceNotFound, UnknownFact,
)
from app.models.handoff import Handoff, HandoffStatusEnum
from app.models.handoff_fact import HandoffFact
from app.models.handoff_question import HandoffQuestion
from app.services.audit_service import AuditService
from app.services.handoff_service import HandoffService
from app.services.views import handoff_view

RETURN_REASON = "The answer to a question changes the handoff."


class QuestionService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditService(db)

    def ask(self, handoff: Handoff, user: CurrentUser, text: str,
            fact_id: Optional[str] = None) -> HandoffQuestion:
        # an UPDATE that changes nothing: the status and the fact cannot move under us
        table = Handoff.__table__
        self.db.execute(update(table).where(table.c.id == handoff.id)
                        .values(updated_at=table.c.updated_at))
        self.db.refresh(handoff)
        # the route looked before the lock: the receiver or a check may be new since
        policy.require_questioner(user, handoff)
        policy.require_no_open_check(self.db, user.user_id, handoff.id)
        if handoff.status == HandoffStatusEnum.DRAFT:
            raise InvalidStateTransition(handoff.status.value, "ASK_QUESTION")
        about = None
        if fact_id is not None:
            fact = self.db.get(HandoffFact, fact_id)
            if fact is None or fact.handoff_id != handoff.id:
                raise UnknownFact()
            # in UTC: facts hold no times
            about = receiver_check.source_line(
                handoff_view(self.db, handoff), f"facts[{fact_id}]")

        question = HandoffQuestion(
            id=str(uuid.uuid4()), handoff_id=handoff.id, fact_id=fact_id, about=about,
            text=text, content_version=handoff.content_version, asked_by=user.user_id,
            asked_at=datetime.utcnow())
        self.db.add(question)
        self.db.flush()
        self.audit.log_action(
            user.user_id, "HANDOFF_QUESTION", question.id, "QUESTION_ASK",
            new_values={"handoff_id": handoff.id, "fact_id": fact_id, "text": text})
        return question

    def list(self, handoff_id: str) -> List[HandoffQuestion]:
        """Those without an answer first (oldest first), then the newest answers first."""
        query = self.db.query(HandoffQuestion).filter(HandoffQuestion.handoff_id == handoff_id)
        waiting = query.filter(HandoffQuestion.answered_at.is_(None)).order_by(
            HandoffQuestion.asked_at, HandoffQuestion.id)
        answered = query.filter(HandoffQuestion.answered_at.is_not(None)).order_by(
            HandoffQuestion.answered_at.desc(), HandoffQuestion.id)
        return waiting.all() + answered.all()

    def answer(self, handoff: Handoff, question_id: str, user_id: str, text: str,
               changes_content: bool = False) -> HandoffQuestion:
        question = self.db.get(HandoffQuestion, question_id)
        if question is None or question.handoff_id != handoff.id:
            raise ResourceNotFound("Question")
        # compare and swap, so that of two answers at once only one is stored
        written = self.db.execute(
            update(HandoffQuestion)
            .where(HandoffQuestion.id == question.id, HandoffQuestion.answered_at.is_(None))
            .values(answer=text, answered_by=user_id, answered_at=datetime.utcnow())
        ).rowcount
        if written != 1:
            raise AlreadyAnswered()
        self.db.refresh(question)
        self.audit.log_action(
            user_id, "HANDOFF_QUESTION", question.id, "QUESTION_ANSWER",
            new_values={"handoff_id": handoff.id, "text": text,
                        "changes_content": changes_content})
        if changes_content:
            # read again now that our write holds the lock: it may just have been sent
            self.db.refresh(handoff)
            if handoff.status != HandoffStatusEnum.DRAFT:
                # refused unless it is waiting for review, and then nothing is saved
                HandoffService(self.db).return_handoff(handoff.id, user_id, RETURN_REASON)
        return question
