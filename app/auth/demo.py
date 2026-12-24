"""Sign in as one of the demo people without a password, to switch between them in a demo.

Only ``python main.py --demo`` on a loopback address adds these routes (see main.py). Every
refusal is the answer of an address that does not exist.
"""

import ipaddress
import logging
import re

from fastapi import APIRouter, Depends, Request
from fastapi.routing import APIRoute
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


def _from_this_computer(request: Request) -> bool:
    try:
        client = ipaddress.ip_address(request.client.host if request.client else "")
    except ValueError:
        return False
    return client.is_loopback and bool(LOCAL_HOST.fullmatch(request.headers.get("host", "")))


class LocalRoute(APIRoute):
    """Refuses before the body is read: a stranger must not even learn what is wrong with it."""

    def get_route_handler(self):
        handle = super().get_route_handler()

        async def local_only(request: Request):
            if not _from_this_computer(request):
                raise HTTPException(404)
            return await handle(request)

        return local_only


router = APIRouter(prefix="/demo", tags=["demo"], route_class=LocalRoute)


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
    repo, called = UserRepository(db), labels(db)
    users = (repo.find_by_email(email) for email in EMAILS)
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
    return token_response(user)
