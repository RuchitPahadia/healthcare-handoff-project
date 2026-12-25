"""FastAPI dependency injection."""

from typing import Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.db.database import get_db
from app import policy
from app.models.user import User
from app.utils import decode_token
from app.exceptions import Forbidden, Unauthorized
from app.repositories.user_repo import UserRepository

# auto_error would answer 403 to a missing header; it has to be 401
security = HTTPBearer(auto_error=False)


class CurrentUser:
    """Represents the currently authenticated user."""

    def __init__(self, user_id: str, email: str, role: str, ward_id: Optional[str] = None):
        self.user_id = user_id
        self.email = email
        self.role = role
        self.ward_id = ward_id

    def is_admin(self) -> bool:
        return self.role == "admin"

    def is_doctor(self) -> bool:
        return self.role == "doctor"

    def is_nurse(self) -> bool:
        return self.role == "nurse"

    def is_intern(self) -> bool:
        return self.role == "intern"

    def has_role(self, *roles: str) -> bool:
        return self.role in roles


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """Identify the caller from the bearer token, then load them from the database.

    The token only says who is asking. Whether they may still sign in, with which role
    and in which ward, is read on every request.
    """
    if credentials is None:
        raise Unauthorized()

    user = UserRepository(db).get(decode_token(credentials.credentials))
    if user is None or not user.is_active:
        raise Unauthorized("Invalid or expired token")

    # plain values: a commit or rollback later in the request expires ORM objects
    return CurrentUser(user_id=user.id, email=user.email, role=user.role.value,
                       ward_id=user.ward_id)


def caller_now(db: Session, user: CurrentUser) -> CurrentUser:
    """The caller as stored now: for use after a write has its lock.

    An admin may have moved or switched them off since the request began. Columns are read,
    because the session keeps the row it loaded first.
    """
    row = db.query(User.email, User.role, User.ward_id).filter(
        User.id == user.user_id, User.is_active.is_(True)).with_for_update().first()
    if row is None:
        raise Unauthorized("This account is no longer active")
    return CurrentUser(user.user_id, row.email, row.role.value, row.ward_id)


def require_role(*allowed_roles: str):
    """Dependency to enforce role-based access control."""

    def role_checker(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not current_user.has_role(*allowed_roles):
            raise Forbidden(f"Requires one of: {', '.join(allowed_roles)}")
        return current_user

    return role_checker


def require_creator(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Dependency: before the body is judged, like require_role."""
    policy.require_creator(current_user)
    return current_user
