"""Helpers for the version columns, and for taking a lock before deciding."""

from datetime import datetime
from typing import Optional

from sqlalchemy import update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.exceptions import VersionConflict


def check_version(obj, expected_version: Optional[int]) -> None:
    """Reject a caller who is working from an old copy of obj."""
    if expected_version is not None and expected_version != obj.version:
        raise VersionConflict(obj.version)


def touch(obj) -> None:
    """Make the next flush UPDATE obj, which bumps and checks its version.

    Forced, because a new timestamp can equal the old one on a coarse clock.
    """
    obj.updated_at = datetime.utcnow()
    flag_modified(obj, "updated_at")


def lock_row(db: Session, model, id: str) -> None:
    """Take the write lock with an UPDATE that changes nothing. What is read next is current."""
    table = model.__table__
    keep = {table.c.id: table.c.id}
    if "updated_at" in table.c:  # otherwise onupdate would move it
        keep[table.c.updated_at] = table.c.updated_at
    db.execute(update(table).where(table.c.id == id).values(keep))
