"""Responses of the /me endpoints."""

from typing import List, Optional, Union

from pydantic import BaseModel

from app.schemas.handoff import LockedHandoff
from app.schemas.item import ItemResponse
from app.schemas.question import MyQuestion


class MyTask(ItemResponse):
    patient_name: Optional[str] = None
    handoff_status: str
    handoff_assigned_to: str
    # whether GET /handoffs/{id} would open it for the caller
    may_open: bool


class MyTasksResponse(BaseModel):
    owned: List[Union[MyTask, LockedHandoff]]
    proposed: List[Union[MyTask, LockedHandoff]]
    questions: List[MyQuestion]
