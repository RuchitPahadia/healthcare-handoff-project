"""What the repro scripts share: the app on a database in memory, with a ward of people.

Run any of them from the project folder:  .venv/Scripts/python -m audit.repro.<name>
Each prints what was promised and what happened, and ends with FAULT or OK.
"""

import contextlib

from tests.conftest import app, get_db  # sets its own DATABASE_URL and SECRET_KEY first
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import routes as auth_routes
from app.db.base import Base
from app.db.database import make_engine
from tests.integration.common import Ward, ok  # noqa: F401
from tests.shift import ShiftWard


@contextlib.contextmanager
def ward(kind=Ward, **more):
    """A Ward or ShiftWard of tests/, on a fresh database."""
    for window in (auth_routes.login_failures, auth_routes.address_failures, auth_routes.signups):
        window.clear()
    engine = make_engine("sqlite:///:memory:", connect_args={"check_same_thread": False},
                         poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    app.dependency_overrides[get_db] = lambda: (yield db)
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield kind(client, db, **more)
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def shift_ward(**more):
    return ward(ShiftWard, **more)


def verdict(fault: bool) -> None:
    print("FAULT" if fault else "OK")
