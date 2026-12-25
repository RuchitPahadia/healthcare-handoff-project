"""A shift handover: several patients of one ward, from one person to one other.

Each patient keeps a handoff of their own (handoffs.session_id). Nothing here is sent or
accepted, and what was taken out is in the audit log.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.db.base import Base


class ShiftSession(Base):
    __tablename__ = "shift_sessions"

    id = Column(String(36), primary_key=True)
    ward_id = Column(String(36), ForeignKey("wards.id"), nullable=False, index=True)
    sender_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    receiver_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ended_at = Column(DateTime, nullable=True)
    # Bumped by SQLAlchemy on every UPDATE, which only matches the version it read.
    version = Column(Integer, nullable=False, server_default="1")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __mapper_args__ = {"version_id_col": version}
