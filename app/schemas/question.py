"""Questions to the sender."""

from typing import List, Optional

from pydantic import BaseModel

from app.schemas.common import Id, StrictModel, required_text


class AskRequest(StrictModel):
    text: required_text(500)
    fact_id: Optional[Id] = None


class QuestionAnswerRequest(StrictModel):
    text: required_text(500)
    changes_content: bool = False


class HandoffQuestionResponse(BaseModel):
    id: str
    fact_id: Optional[str] = None
    about: Optional[str] = None
    text: str
    asked_by_name: Optional[str] = None
    asked_at: str
    answer: Optional[str] = None
    answered_by_name: Optional[str] = None
    answered_at: Optional[str] = None


class HandoffQuestionList(BaseModel):
    items: List[HandoffQuestionResponse]


class MyQuestion(BaseModel):
    """An unanswered question on a handoff the caller sent."""

    id: str
    handoff_id: str
    patient_name: Optional[str] = None
    about: Optional[str] = None
    text: str
    asked_by_name: Optional[str] = None
    asked_at: str
