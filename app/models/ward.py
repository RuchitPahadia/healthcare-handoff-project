"""Wards. An admin makes them, and puts people and patients in them."""

from datetime import datetime

from sqlalchemy import Column, DateTime, String
from sqlalchemy.orm import validates

from app.db.base import Base


def key_of(name: str) -> str:
    """What makes two names the same: not their case, nor how many spaces stand between."""
    return " ".join(name.split()).casefold()


class Ward(Base):
    __tablename__ = "wards"

    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    # casefold can make a text up to three times as long
    name_key = Column(String(300), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    @validates("name")
    def _keep_the_key(self, _, name: str) -> str:
        self.name_key = key_of(name)
        return name

    def to_dict(self):
        return {"id": self.id, "name": self.name}
