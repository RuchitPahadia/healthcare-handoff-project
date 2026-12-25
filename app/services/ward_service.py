"""Making and finding wards. Callers own the transaction."""

import uuid
from typing import Dict, Iterable

from sqlalchemy.orm import Session

from app.db.unit_of_work import on_duplicate
from app.exceptions import ResourceNotFound, WardAlreadyExists
from app.models.ward import Ward
from app.repositories.base import BaseRepository
from app.services.audit_service import AuditService


def create_ward(db: Session, name: str, actor_id: str) -> Ward:
    with on_duplicate("name_key", WardAlreadyExists(name)):
        ward = BaseRepository(db, Ward).create(Ward(id=str(uuid.uuid4()), name=name))
    AuditService(db).log_action(
        user_id=actor_id, entity_type="WARD", entity_id=ward.id, action="CREATE",
        new_values=ward.to_dict(), reason="Ward added by an admin")
    return ward


def require_ward_exists(db: Session, ward_id: str) -> None:
    if db.query(Ward.id).filter(Ward.id == ward_id).first() is None:
        raise ResourceNotFound("Ward", ward_id)


def ward_names(db: Session, ward_ids: Iterable) -> Dict[str, str]:
    """{ward id: name}, with one query for a whole page."""
    wanted = set(ward_ids) - {None}
    if not wanted:
        return {}
    return dict(db.query(Ward.id, Ward.name).filter(Ward.id.in_(wanted)).all())
