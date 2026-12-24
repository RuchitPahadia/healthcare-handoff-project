"""Questions about a handoff to its sender."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app import policy
from app.api.check_lock import ensure_not_locked
from app.api.v1.serializers import question_responses
from app.db.database import get_db
from app.db.unit_of_work import unit_of_work
from app.dependencies import CurrentUser, get_current_user
from app.models.handoff import Handoff
from app.schemas.question import (
    AskRequest, HandoffQuestionList, HandoffQuestionResponse, QuestionAnswerRequest,
)
from app.services.handoff_service import HandoffService
from app.services.question_service import QuestionService

router = APIRouter(prefix="/handoffs", tags=["questions"])


@router.post("/{handoff_id}/questions", response_model=HandoffQuestionResponse,
             status_code=status.HTTP_201_CREATED)
def ask_question(
    handoff_id: str,
    request: AskRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Ask the sender something (receiver or responsible person)."""
    with unit_of_work(db):
        handoff = HandoffService(db).require_handoff(handoff_id)
        policy.require_questioner(current_user, handoff)
        ensure_not_locked(db, handoff, current_user)
        question = QuestionService(db).ask(
            handoff, current_user.user_id, request.text, request.fact_id)
        response = question_responses(db, [question])[0]
    return response


@router.get("/{handoff_id}/questions", response_model=HandoffQuestionList)
def list_questions(
    handoff_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    handoff = HandoffService(db).require_handoff(handoff_id)
    policy.require_participant(current_user, handoff)
    ensure_not_locked(db, handoff, current_user)
    rows = QuestionService(db).list(handoff.id)
    return HandoffQuestionList(items=question_responses(db, rows))


@router.post("/{handoff_id}/questions/{question_id}/answer",
             response_model=HandoffQuestionResponse)
def answer_question(
    handoff_id: str,
    question_id: str,
    request: QuestionAnswerRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Answer once (sender only); the answer may send the handoff back to draft."""
    with unit_of_work(db, Handoff, handoff_id):
        authorised = HandoffService(db).require_handoff(handoff_id)
        policy.require_answerer(current_user, authorised)
        ensure_not_locked(db, authorised, current_user)
        question = QuestionService(db).answer(
            authorised, question_id, current_user.user_id, request.text,
            request.changes_content)
        response = question_responses(db, [question])[0]
    return response
