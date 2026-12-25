"""User model for authentication and role management."""

from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import validates
from datetime import datetime
import enum
from app.db.base import Base
from app.times import utc_iso


class RoleEnum(str, enum.Enum):
    """User roles."""
    INTERN = "intern"
    NURSE = "nurse"
    DOCTOR = "doctor"
    ADMIN = "admin"


def _name_from_email(context) -> str:
    return context.get_current_parameters()["email"].split("@")[0]


class User(Base):
    """User table."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    # shown through app.services.people.labels, which tells namesakes apart
    display_name = Column(String(255), nullable=False, default=_name_from_email)
    hashed_password = Column(String(255), nullable=False)
    role = Column(SQLEnum(RoleEnum), nullable=False, index=True)
    is_active = Column(Boolean, default=True)
    # compared in app.policy.in_ward only
    ward_id = Column(String(36), ForeignKey("wards.id"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @validates("email")
    def _lowercase_email(self, key, email: str) -> str:
        # one account per address, however it is typed
        return email.lower()

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, role={self.role})>"

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "display_name": self.display_name,
            "role": self.role.value,
            "is_active": self.is_active,
            "ward_id": self.ward_id,
            "created_at": utc_iso(self.created_at),
            "updated_at": utc_iso(self.updated_at),
        }
