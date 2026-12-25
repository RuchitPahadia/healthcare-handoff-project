"""Pydantic schemas for auth endpoints."""

from pydantic import AfterValidator, BaseModel, EmailStr, Field, ConfigDict, model_validator
from typing import Annotated, Optional
from app.models.user import RoleEnum
from app.schemas.ward import WardResponse
from app.services.people import clean_name

DisplayName = Annotated[str, Field(max_length=1000), AfterValidator(clean_name)]


class SignupRequest(BaseModel):
    """Request body for user signup."""

    email: EmailStr = Field(...)
    password: str = Field(..., min_length=12, max_length=1024)
    role: RoleEnum = Field(RoleEnum.INTERN)
    display_name: Optional[DisplayName] = Field(
        None, description="What others see. Left out: the part of the email before the @")

    @model_validator(mode="after")
    def named(self):
        # the address must follow the rule too, or leaving the name out would get round it
        if self.display_name is None:
            self.display_name = clean_name(self.email.split("@")[0])
        return self

    model_config = ConfigDict(json_schema_extra={
        "example": {
            "email": "jane.doe@example.com",
            "display_name": "Jane Doe",
            "password": "SecurePass123!",
            "role": "nurse"
        }
    })


class LoginRequest(BaseModel):
    """Request body for user login."""

    email: EmailStr = Field(...)
    password: str = Field(..., max_length=1024)


class UserResponse(BaseModel):
    """User response (no password)."""

    id: str
    email: str
    display_name: str
    role: str
    is_active: bool
    created_at: str
    ward: Optional[WardResponse] = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    """Token response after successful login."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class HealthCheck(BaseModel):
    """Health check response."""

    status: str
    message: str