"""Schemas for wards."""

from typing import List

from pydantic import BaseModel

from app.schemas.common import StrictModel, required_text


class WardCreate(StrictModel):
    name: required_text(100)


class WardResponse(BaseModel):
    id: str
    name: str


class WardList(BaseModel):
    items: List[WardResponse]
