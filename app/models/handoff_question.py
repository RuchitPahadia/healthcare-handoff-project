"""Questions about a handoff to its sender. Each is answered once."""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from app.db.base import Base


class HandoffQuestion(Base):
    __tablename__ = "handoff_questions"

    id = Column(String(36), primary_key=True)
    handoff_id = Column(String(36), ForeignKey("handoffs.id", ondelete="CASCADE"), nullable=False, index=True)
    # no foreign key: a changed draft replaces its facts, and the question stays
    fact_id = Column(String(36), nullable=True)
    about = Column(Text, nullable=True)  # the fact's line as it read when the question was asked
    text = Column(Text, nullable=False)
    content_version = Column(Integer, nullable=False)  # of the handoff, when asked
    asked_by = Column(String(36), ForeignKey("users.id"), nullable=False)
    asked_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    answer = Column(Text, nullable=True)
    answered_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    answered_at = Column(DateTime, nullable=True)
