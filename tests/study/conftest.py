"""Study mode as `python main.py --study` sets it up, on a database in memory."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db, make_engine
from app.study import cases, place
from app.study.api import study_api
from app.study.models import StudyParticipant, StudyStep
from tests.check_api.conftest import right_body, wrong_body

ZONE = "Asia/Kolkata"
REASON = "Nothing else to say about this"


class Seat:
    """The computer that facilitator and participant sit at."""

    def __init__(self, client, db, conditions: int):
        self.client, self.db, self.conditions = client, db, conditions
        self.plan = client.app.state.study_plan

    def post(self, path: str, **body):
        return self.client.post(f"/study/{path}", json=body)

    def ok(self, path: str, **body) -> dict:
        response = self.post(path, **body)
        assert response.status_code in (200, 201), response.text
        return response.json()

    def now(self) -> dict:
        response = self.client.get("/study/now")
        assert response.status_code == 200, response.text
        return response.json()

    def start(self, number: int = 1, **extra) -> dict:
        return self.ok("start", **{"participant": number, "consent": True, "timezone": ZONE,
                                   **extra})

    def row(self, step: int, number: int = 1) -> StudyStep:
        self.db.expire_all()
        return self.db.get(StudyStep, (number, step))

    # ---------------------------------------------------------------- whole steps

    def open_check(self) -> dict:
        now = self.now()
        if now["screen"] == "READY":
            now = self.ok("open", step=now["step"])
        return self.ok("check", step=now["step"])

    def answer_check(self, check: dict, miss_first: bool = False) -> dict:
        """Answer to the end. Returns the check as it ends."""
        while check["question"] is not None:
            body = (wrong_body if miss_first else right_body)(self.db, check["question"]["id"])
            miss_first = False
            check = self.ok("check/answers", **body)["check"]
        return check

    def case(self) -> dict:
        """Open the present handoff and accept it in the way the list says."""
        now = self.ok("open", step=self.now()["step"])
        if now["condition"] == "C":
            assert self.answer_check(self.open_check())["status"] == "PASSED"
        return self.ok("accept", step=now["step"], said_back=now["condition"] == "R")

    def cases(self) -> dict:
        """The practice and every scored handoff."""
        now = self.now()
        while now["screen"] in ("READY", "READ"):
            now = self.case()
        return now

    def wait_out_the_break(self) -> dict:
        """The clock is the server's, so a test moves the start of the break back."""
        now = self.now()
        self.row(now["step"], now["participant"]).opened_at -= timedelta(minutes=5)
        self.db.commit()
        return self.ok("end-break", step=now["step"])

    def recall(self, answers=lambda case, condition: [f.record for f in case.facts]) -> dict:
        now = self.now()
        while now["screen"] == "RECALL":
            row = self.row(now["step"], now["participant"])
            given = answers(self.plan.case(row.case_id), row.condition)
            now = self.ok("recall", step=now["step"], answers=given)
        return now

    def session(self, number: int = 1, **recall) -> dict:
        """From consent to the last page, which is left."""
        self.start(number, year_of_study=3)
        self.cases()
        self.wait_out_the_break()
        now = self.recall(**recall)
        now = self.ok("ratings", step=now["step"], demanding=5, annoying=3, would_use=6)
        self.ok("close")
        return now


def seat(conditions: int, file=None):
    """In memory, or in ``file`` as in a real study."""
    engine = make_engine(f"sqlite:///{file.as_posix()}") if file else make_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    place.claim_database(engine, conditions)
    Base.metadata.create_all(engine)
    db = sessionmaker(autoflush=False, bind=engine)()
    api = study_api(conditions)
    cases.prepare(db, api.state.study_plan)
    db.commit()

    def database():
        yield db

    api.dependency_overrides[get_db] = database
    with TestClient(api, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        yield Seat(client, db, conditions)
    db.close()
    engine.dispose()


@pytest.fixture
def two():
    yield from seat(2)


@pytest.fixture
def three():
    yield from seat(3)


@pytest.fixture(params=[2, 3])
def either(request):
    yield from seat(request.param)


def participant(db, number: int = 1) -> StudyParticipant:
    db.expire_all()
    return db.get(StudyParticipant, number)
