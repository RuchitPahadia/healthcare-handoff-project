"""The study's tables. A base of their own: neither Alembic nor the normal app knows them."""

from sqlalchemy import (
    JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import declarative_base

StudyBase = declarative_base()

PRACTICE, CASE, BREAK, RECALL, RATINGS = "PRACTICE", "CASE", "BREAK", "RECALL", "RATINGS"


class StudyInfo(StudyBase):
    """One row. It marks the database as the study's, and every write locks it first."""

    __tablename__ = "study_info"

    id = Column(Integer, primary_key=True)
    conditions = Column(Integer, nullable=False)
    content_hash = Column(String(64), nullable=False)
    made_at = Column(DateTime, nullable=False)


class StudyParticipant(StudyBase):
    """A number, never a name. After a deletion only the number is left, as used."""

    __tablename__ = "study_participants"

    number = Column(Integer, primary_key=True, autoincrement=False)
    conditions = Column(Integer, nullable=False)
    year_of_study = Column(Integer, nullable=True)
    timezone = Column(String(64), nullable=True)
    consent_at = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    stopped_at = Column(DateTime, nullable=True)
    stop_reason = Column(String(20), nullable=True)
    # the facilitator has left the last page: the next session may start
    closed_at = Column(DateTime, nullable=True)
    deleted = Column(Boolean, nullable=False, default=False)


class StudyStep(StudyBase):
    """One step of one session, in order. The first one that is not finished is the present one."""

    __tablename__ = "study_steps"

    participant = Column(Integer, ForeignKey("study_participants.number"), primary_key=True)
    position = Column(Integer, primary_key=True)
    kind = Column(String(10), nullable=False)
    case_id = Column(String(10), nullable=True)
    condition = Column(String(1), nullable=True)
    # no foreign key: the app's tables belong to another base
    handoff_id = Column(String(36), nullable=True)
    opened_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)  # of a case: accepted
    said_back = Column(Boolean, nullable=False, default=False)
    checks_answered = Column(Integer, nullable=True)  # first answers given in checks
    first_missed = Column(Integer, nullable=True)
    checks_failed = Column(Integer, nullable=True)
    restarts = Column(Integer, nullable=True)
    override_reason = Column(Text, nullable=True)
    # numbers of the key facts, 1 to 8
    asked = Column(JSON(none_as_null=True), nullable=True)
    came_up = Column(JSON(none_as_null=True), nullable=True)


class StudyAnswer(StudyBase):
    __tablename__ = "study_answers"

    id = Column(String(12), primary_key=True)  # random, for the sheets of the two scorers
    participant = Column(Integer, ForeignKey("study_participants.number"), nullable=False)
    case_id = Column(String(10), nullable=False)
    question = Column(Integer, nullable=False)
    answer = Column(Text, nullable=False)
    answered_at = Column(DateTime, nullable=False)

    __table_args__ = (UniqueConstraint("participant", "case_id", "question"),)


class StudyRatings(StudyBase):
    """1 to 7 each, or nothing where the participant left one out."""

    __tablename__ = "study_ratings"

    participant = Column(Integer, ForeignKey("study_participants.number"), primary_key=True)
    demanding = Column(Integer, nullable=True)
    annoying = Column(Integer, nullable=True)
    would_use = Column(Integer, nullable=True)
