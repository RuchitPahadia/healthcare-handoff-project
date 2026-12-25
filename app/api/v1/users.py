"""User endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from typing import Optional

from app import policy
from app.api.v1.serializers import user_response
from app.auth.schemas import UserResponse
from app.db.database import get_db
from app.db.unit_of_work import unit_of_work
from app.dependencies import CurrentUser, get_current_user, require_role
from app.exceptions import Forbidden
from app.models.user import User
from app.schemas.common import MAX_OFFSET
from app.schemas.user import UserList, UserPatch, UserSummary
from app.services.people import labels
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=UserList)
def list_users(
    q: str = Query("", max_length=255),
    ward: Optional[str] = Query(None, max_length=36),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Active users, for the assignee picker. Those of one ward only for its own people."""
    query = db.query(User).filter(User.is_active.is_(True))
    if ward is not None:
        if not current_user.is_admin() and ward != current_user.ward_id:
            raise Forbidden("That is not your ward")
        query = query.filter(policy.in_ward(User, ward))
    if q:
        query = query.filter(or_(
            func.lower(column).contains(q.lower(), autoescape=True)
            for column in (User.display_name, User.email)))
    users = query.order_by(func.lower(User.display_name), User.email).offset(offset).limit(limit).all()
    called = labels(db)  # after the users: an account made in between must have a name here
    return UserList(
        total=query.count(),
        limit=limit,
        offset=offset,
        items=[UserSummary(id=u.id, email=u.email, name=called[u.id], role=u.role.value) for u in users],
    )


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    request: UserPatch,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_role("admin")),
):
    """Change a user's role, active flag or ward (admin only)."""
    with unit_of_work(db):
        user = UserService(db).update_user(
            user_id, current_user.user_id, **request.model_dump(exclude_unset=True)
        )
        response = user_response(db, user)
    return response
