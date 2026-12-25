"""Which content of a handoff its receiver has been sent (docs/EVALUATION.md, Amendment 5)."""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.db.base import Base


class HandoffOpening(Base):
    """One row for each content version. Rows are added and never changed, so opening a
    handoff moves no version of the handoff itself."""

    __tablename__ = "handoff_openings"

    handoff_id = Column(String(36), ForeignKey("handoffs.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"), primary_key=True, index=True)
    content_version = Column(Integer, primary_key=True, autoincrement=False)
    opened_at = Column(DateTime, default=datetime.utcnow, nullable=False)
