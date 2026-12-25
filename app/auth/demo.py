"""Sign in as one of the demo people without a password, to switch between them in a demo.

Only ``python main.py --demo`` on a loopback address adds these routes (see main.py). Every
refusal is the answer of an address that does not exist.
"""

import ipaddress
import logging
import re

from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app.auth.routes import token_response
from app.auth.schemas import TokenResponse
from app.db.database import get_db
from app.repositories.user_repo import UserRepository
from app.seed import DEMO_ACCOUNTS
from app.services.people import labels

logger = logging.getLogger(__name__)

# A web site can point its own name at this computer; the browser then sends that name.
LOCAL_HOST = re.compile(r"(localhost|127\.0\.0\.1|\[::1\])(:\d+)?", re.IGNORECASE)
EMAILS = [email for _, email, _, _ in DEMO_ACCOUNTS]


# The server ignores these names (main.py), and whoever sits behind a proxy or a tunnel on this
# computer would look like this computer.
PASSED_ON = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")


def from_this_computer(request: Request) -> bool:
    if any(name in request.headers for name in PASSED_ON):
        return False
    try:
        client = ipaddress.ip_address(request.client.host if request.client else "")
    except ValueError:
        return False
    return client.is_loopback and bool(LOCAL_HOST.fullmatch(request.headers.get("host", "")))


class LocalOnly:
    """ASGI middleware. For anyone else, /demo is an address that does not exist.

    The path is changed before routing, so every method, a trailing slash and a broken body
    get the very answer an unknown address gets.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            root = scope.get("root_path", "")
            path = scope["path"].removeprefix(root)
            if path.startswith("/demo") and not from_this_computer(Request(scope)):
                scope = {**scope, "path": f"{root}/no-such-address"}
        await self.app(scope, receive, send)


router = APIRouter(prefix="/demo", tags=["demo"], include_in_schema=False)


def add_to(api_app: FastAPI) -> None:
    api_app.include_router(router)
    api_app.add_middleware(LocalOnly)


class DemoPerson(BaseModel):
    email: str
    name: str
    role: str


class DemoPeople(BaseModel):
    items: list[DemoPerson]


class DemoSignIn(BaseModel):
    # a plain string: an address that is no demo account is 404, whatever it looks like
    email: str = Field(max_length=1024)

    model_config = ConfigDict(extra="forbid")


@router.get("/people", response_model=DemoPeople)
def people(db: Session = Depends(get_db)):
    """The demo accounts that can be signed in to."""
    repo = UserRepository(db)
    users = [repo.find_by_email(email) for email in EMAILS]
    called = labels(db)
    return DemoPeople(items=[
        DemoPerson(email=u.email, name=called[u.id], role=u.role.value)
        for u in users if u is not None and u.is_active])


@router.post("/sign-in", response_model=TokenResponse)
def sign_in(request: DemoSignIn, db: Session = Depends(get_db)):
    """A token for one demo account."""
    email = request.email.casefold()
    user = UserRepository(db).find_by_email(email) if email in EMAILS else None
    if user is None or not user.is_active:
        raise HTTPException(404)
    # a warning, so that a quieter log level does not lose the trace
    logger.warning("Demo sign-in without a password: %s", user.email)
    return token_response(db, user)
