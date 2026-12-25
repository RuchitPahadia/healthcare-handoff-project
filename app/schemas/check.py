"""Receiver check requests and responses. No response names the correct option."""

from functools import lru_cache
from typing import List, Literal, Optional
from zoneinfo import ZoneInfo, available_timezones

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import StrictModel, required_text


@lru_cache(maxsize=1)
def _zone_names() -> frozenset:
    return frozenset(available_timezones()) | {"UTC"}


class CheckStartRequest(StrictModel):
    """The zone in which the check writes its times."""

    timezone: str = "UTC"

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, v):
        if v not in _zone_names():
            raise ValueError("Unknown time zone; send an IANA name such as Asia/Kolkata")
        return v

    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


class AnswerRequest(StrictModel):
    """One form of answer. Which one fits the question is for the check to say, and so is
    whether an amount, unit, time or account can be read: none of that depends on the
    right answer, and no message repeats what was sent."""

    question_id: required_text(36)
    option_id: Optional[required_text(36)] = None
    text: Optional[required_text(200)] = None
    amount: Optional[str] = Field(None, max_length=200)
    unit: Optional[str] = Field(None, max_length=20)
    local_time: Optional[str] = Field(None, max_length=40)
    user_id: Optional[str] = Field(None, max_length=36)
    not_sure: Optional[Literal[True]] = None


class OptionResponse(BaseModel):
    id: str
    text: str


class QuestionResponse(BaseModel):
    id: str
    prompt: str
    is_follow_up: bool
    answer_type: str
    options: List[OptionResponse]  # CHOICE only
    units: List[str]  # DOSE only
    timezone: Optional[str]  # TIME only


class CheckResponse(BaseModel):
    id: str
    handoff_id: str
    status: str
    asked: int
    budget: int
    question: Optional[QuestionResponse] = None
    attempts_left: Optional[int] = None  # on this content, once the check is over


class AnswerResponse(BaseModel):
    correct: bool
    source_line: Optional[str] = None
    check: CheckResponse


class MissedFact(BaseModel):
    kind: str
    field: str
    asked: int
    missed: int


class CheckTime(BaseModel):
    """How long the checks that were answered to the end took."""

    checks: int
    median_seconds: Optional[int]


class MissedFactsResponse(BaseModel):
    total_checks: int
    by_kind: List[MissedFact]
    time: CheckTime
