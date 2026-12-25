"""Schemas for shift handovers."""

from typing import Annotated, List, Optional

from pydantic import AfterValidator, BaseModel, Field

from app.schemas.common import Id, StrictModel
from app.schemas.handoff import HandoffEntry, LockedHandoff, VersionedRequest


def _different(ids: list) -> list:
    if len(set(ids)) != len(ids):
        raise ValueError("Name each patient once")
    return ids


PatientIds = Annotated[List[Id], Field(min_length=1, max_length=60), AfterValidator(_different)]


class ShiftStart(StrictModel):
    receiver_id: Id
    patient_ids: PatientIds


class ShiftAdd(VersionedRequest):
    patient_ids: PatientIds


class ShiftTakeOut(VersionedRequest):
    handoff_id: Id


class ShiftResponse(BaseModel):
    id: str
    ward_id: str
    ward_name: str
    sender_id: str
    sender_name: str
    receiver_id: str
    receiver_name: str
    started_at: str
    ended_at: Optional[str]
    version: int
    total: int
    done: int


class TakenOut(BaseModel):
    handoff_id: str
    patient_name: Optional[str]
    patient_mrn: Optional[str]


class ShiftPage(ShiftResponse):
    items: List[HandoffEntry]
    locked: List[LockedHandoff]
    taken_out: List[TakenOut]


class ShiftList(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[ShiftResponse]


class Candidate(BaseModel):
    """A patient of the ward, as the sender picks them."""

    id: str
    name: str
    mrn: str
    date_of_birth: Optional[str]
    held: bool
    session_id: Optional[str]


class CandidateList(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[Candidate]
