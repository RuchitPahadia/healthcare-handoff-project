"""Pydantic schemas for patient operations."""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
from datetime import date

from app.schemas.common import Id, StrictModel, required_text


class PatientCreate(BaseModel):
    """Request body for creating a patient."""

    # without the spaces around it: "MRN-7 " would be a second patient beside "MRN-7"
    mrn: required_text(100) = Field(..., description="Medical Record Number")
    name: required_text(255) = Field(..., description="Patient full name")
    date_of_birth: Optional[date] = Field(None, description="Patient date of birth")

    model_config = ConfigDict(extra="forbid", json_schema_extra={
            "example": {
                "mrn": "MRN-2025-00123",
                "name": "John Smith",
                "date_of_birth": "1990-05-15"
            }
        })


class PatientPatch(StrictModel):
    """Body of PATCH /patients/{id}. The ward has to be sent; null means none."""

    ward_id: Optional[Id]


class PatientResponse(BaseModel):
    """Response model for patient."""

    id: str
    mrn: str
    name: str
    date_of_birth: Optional[str]
    ward_id: Optional[str] = None
    ward_name: Optional[str] = None
    created_by: str
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)


class PatientList(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[PatientResponse]
