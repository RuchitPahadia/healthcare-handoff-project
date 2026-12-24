"""What happened to a handoff: who, when and how long a check took, never why or what."""

from typing import List, Literal, Optional

from pydantic import BaseModel

HistoryEvent = Literal[
    "CREATED", "SENT", "QUESTION_ASKED", "QUESTION_ANSWERED", "RETURNED", "CHECK_FAILED", "CHECK_PASSED", "ACCEPTED",
    "ACCEPTED_BY_OVERRIDE", "ESCALATED", "ESCALATION_RESOLVED", "REASSIGNED", "COMPLETED",
]


class HistoryEntry(BaseModel):
    at: str
    event: HistoryEvent
    by_name: Optional[str]  # None when the system did it, or nobody is recorded
    to_name: Optional[str]  # who got the handoff, for a reassignment only
    seconds: Optional[int]  # of a check answered to the end


class History(BaseModel):
    items: List[HistoryEntry]
