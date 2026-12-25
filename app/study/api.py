"""The calls of study mode, under /study. docs/API_CONTRACT.md lists them.

Study mode is an API of its own: `study_api` builds it, and everything the normal app offers
answers there as an address that does not exist. There is no sign-in. The one session on
this computer is the server's, so no address carries an id, and nothing that belongs to
another step can be asked for.
"""

from datetime import datetime
from typing import Annotated, List, Literal, Optional

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app.api.v1.serializers import handoff_response, item_responses
from app.auth.demo import from_this_computer
from app.db.database import get_db
from app.db.unit_of_work import unit_of_work
from app.dependencies import CurrentUser, get_current_user
from app.domain.custody import MAX_FAILED_CHECKS
from app.domain.receiver_check import Entry
from app.models.patient import Patient
from app.models.receiver_check import CheckStatusEnum
from app.schemas.check import AnswerRequest, AnswerResponse, CheckResponse, CheckStartRequest
from app.schemas.common import StrictModel, required_text
from app.schemas.handoff import HandoffResponse
from app.schemas.item import ItemResponse
from app.services.check_service import CheckService
from app.study.assign import C
from app.study.cases import QUESTIONS, Plan, load_plan, receiver_id
from app.study.models import BREAK, CASE, PRACTICE, RATINGS, RECALL, StudyParticipant, StudyStep
from app.study.place import CONSENT
from app.study.session import READING, StudySession, not_this_step

# ---------------------------------------------------------------- what may be asked


class OnlyStudy:
    """ASGI middleware. In study mode only the study exists, and only for this computer.

    The search for a person stays: the receiver check can ask for one, and the list holds
    the invented staff alone. The path is changed before routing, as in app.auth.demo.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            root = scope.get("root_path", "")
            path = scope["path"].removeprefix(root)
            known = path.startswith("/study/") or (path == "/users" and scope["method"] == "GET")
            if not known or not from_this_computer(Request(scope)):
                scope = {**scope, "path": f"{root}/no-such-address"}
        await self.app(scope, receive, send)


def the_receiver(db: Session = Depends(get_db)) -> CurrentUser:
    """Whoever sits at the computer is the one receiver account of the study."""
    return CurrentUser(receiver_id(db), "", "doctor")


# ---------------------------------------------------------------- bodies

Answer = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Rating = Optional[Annotated[int, Field(ge=1, le=7)]]


class StepRequest(StrictModel):
    """The step the page shows. Refused if it is over."""

    step: int


class StartRequest(CheckStartRequest):
    participant: int
    consent: Literal[True]
    year_of_study: Optional[int] = Field(None, ge=1, le=7)


class AcceptRequest(StepRequest):
    said_back: bool = False


class OverrideRequest(StepRequest):
    reason: required_text(500, min_length=10)


class RecallRequest(StepRequest):
    answers: List[Answer] = Field(min_length=QUESTIONS, max_length=QUESTIONS)


class RatingsRequest(StepRequest):
    demanding: Rating = None
    annoying: Rating = None
    would_use: Rating = None


class StopRequest(StrictModel):
    # choices, so that nobody writes a name or an illness into the data
    reason: Literal["NOT_GIVEN", "PARTICIPANT", "TIME", "TECHNICAL"]


class ShownPatient(BaseModel):
    name: str
    mrn: str
    date_of_birth: str


class ShownHandoff(BaseModel):
    handoff: HandoffResponse
    items: List[ItemResponse]
    patient: ShownPatient


class Slip(BaseModel):
    patient: str
    question: str
    sent: str
    record: str


class Now(BaseModel):
    """All that the page may know. Every field that does not belong to the step is null."""

    conditions: int
    # START, READY, READ, CHECK, ACCEPT, BREAK, RECALL, RATINGS or END
    screen: str
    participant: Optional[int] = None
    step: Optional[int] = None
    steps: Optional[int] = None
    practice: Optional[bool] = None
    condition: Optional[str] = None
    number: Optional[int] = None  # of this case among the scored ones, or of this recall page
    of: Optional[int] = None
    shown: Optional[ShownHandoff] = None  # READ
    attempts_left: Optional[int] = None  # READ
    seconds_left: Optional[int] = None  # BREAK
    patient_name: Optional[str] = None  # RECALL
    questions: Optional[List[str]] = None  # RECALL
    stopped: Optional[bool] = None  # END
    slips: Optional[List[Slip]] = None  # END


# ---------------------------------------------------------------- the present step

def _reading(db: Session, study: StudySession, step: StudyStep) -> dict:
    """What a case shows: nothing of the handoff once a check is open or passed."""
    if step.opened_at is None:
        return {"screen": "READY"}
    handoff = study.handoff(step)
    shown = handoff_response(db, handoff)
    patient = db.get(Patient, handoff.patient_id)
    items = item_responses(db, study.handoffs.item_repo.find_by_handoff(handoff.id))
    # last, so that a check opened since the reads above still hides them
    check = study.check(step)
    if check is not None:
        return {"screen": "CHECK" if check.status == CheckStatusEnum.OPEN else "ACCEPT"}
    left = MAX_FAILED_CHECKS - shown.check.failed_count if step.condition == C else None
    return {"screen": "READ", "attempts_left": left, "shown": ShownHandoff(
        handoff=shown, items=items, patient=ShownPatient(
            name=patient.name, mrn=patient.mrn,
            date_of_birth=patient.date_of_birth.isoformat()))}


def _end(study: StudySession, person: StudyParticipant) -> dict:
    """The slips of the cases this person opened, now that nothing more is asked."""
    opened = [study.plan.case(s.case_id) for s in study.steps(person)
              if s.kind == CASE and s.opened_at is not None]
    return {"screen": "END", "stopped": person.stopped_at is not None, "slips": [
        Slip(patient=case.patient["name"], question=case.slip.question, sent=case.slip.sent,
             record=case.slip.record) for case in opened]}


def _now(db: Session, study: StudySession) -> Now:
    conditions = study.plan.conditions
    person = study.person()
    if person is None:
        return Now(conditions=conditions, screen="START")
    step = study.step(person)
    if step is None:
        return Now(conditions=conditions, participant=person.number, **_end(study, person))

    steps = study.steps(person)
    alike = [s for s in steps if s.kind == step.kind]
    known = dict(conditions=conditions, participant=person.number, step=step.position,
                 steps=len(steps))
    if step.kind in READING:
        return Now(**known, practice=step.kind == PRACTICE, condition=step.condition,
                   number=alike.index(step) + 1, of=len(alike), **_reading(db, study, step))
    if step.kind == BREAK:
        return Now(**known, screen=BREAK,
                   seconds_left=study.seconds_left(step, datetime.utcnow()))
    if step.kind == RECALL:
        case = study.plan.case(step.case_id)
        return Now(**known, screen=RECALL, number=alike.index(step) + 1, of=len(alike),
                   patient_name=case.patient["name"], questions=[f.question for f in case.facts])
    return Now(**known, screen=RATINGS)


# ---------------------------------------------------------------- routes

router = APIRouter(prefix="/study", tags=["study"])


def the_study(request: Request, db: Session = Depends(get_db)) -> StudySession:
    return StudySession(db, request.app.state.study_plan)


@router.get("/consent-form", response_class=FileResponse)
def consent_form():
    """The page to print and sign."""
    return FileResponse(CONSENT, media_type="text/html")


@router.get("/now", response_model=Now)
def now(db: Session = Depends(get_db), study: StudySession = Depends(the_study)):
    return _now(db, study)


@router.post("/start", response_model=Now, status_code=201)
def start(request: StartRequest, db: Session = Depends(get_db),
          study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.start(request.participant, request.year_of_study, request.timezone)
    return _now(db, study)


@router.post("/open", response_model=Now)
def open_handoff(request: StepRequest, db: Session = Depends(get_db),
                 study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.open(request.step)
    return _now(db, study)


@router.post("/accept", response_model=Now)
def accept(request: AcceptRequest, db: Session = Depends(get_db),
           study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.accept(request.step, request.said_back)
    return _now(db, study)


@router.post("/override", response_model=Now)
def override(request: OverrideRequest, db: Session = Depends(get_db),
             study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.override(request.step, request.reason)
    return _now(db, study)


@router.post("/check", response_model=CheckResponse)
def start_check(request: StepRequest, db: Session = Depends(get_db),
                study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        check = study.start_check(request.step)
    return check


@router.get("/check", response_model=CheckResponse)
def get_check(db: Session = Depends(get_db), study: StudySession = Depends(the_study)):
    return CheckService(db).get(*study.open_check())


@router.post("/check/answers", response_model=AnswerResponse)
def answer_check(request: AnswerRequest, db: Session = Depends(get_db),
                 study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        entry = Entry(**request.model_dump(exclude={"question_id"}, exclude_none=True))
        outcome = CheckService(db).answer(*study.open_check(), request.question_id, entry)
    return outcome


@router.post("/check/reopen", response_model=CheckResponse)
def reopen_check(request: StepRequest, db: Session = Depends(get_db),
                 study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        check = CheckService(db).reopen(*study.open_check(request.step))
    return check


@router.post("/end-break", response_model=Now)
def end_break(request: StepRequest, db: Session = Depends(get_db),
              study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.end_break(request.step)
    return _now(db, study)


@router.post("/recall", response_model=Now)
def recall(request: RecallRequest, db: Session = Depends(get_db),
           study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.recall(request.step, request.answers)
    return _now(db, study)


@router.post("/ratings", response_model=Now)
def ratings(request: RatingsRequest, db: Session = Depends(get_db),
            study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.ratings(request.step, **request.model_dump(exclude={"step"}))
    return _now(db, study)


@router.post("/stop", response_model=Now)
def stop(request: StopRequest, db: Session = Depends(get_db),
         study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.stop(request.reason)
    return _now(db, study)


@router.post("/close", response_model=Now)
def close(request: StrictModel, db: Session = Depends(get_db),
          study: StudySession = Depends(the_study)):
    with unit_of_work(db):
        study.close()
    return _now(db, study)


# ---------------------------------------------------------------- the API of study mode

def add_to(api_app: FastAPI, plan: Plan) -> None:
    api_app.state.study_plan = plan
    api_app.include_router(router)
    # without a sign-in, so only the search for a person can meet it
    api_app.dependency_overrides[get_current_user] = the_receiver
    api_app.add_middleware(OnlyStudy)


def study_api(conditions: int) -> FastAPI:
    """An API of its own, so that ``app.main:app`` never has any of this."""
    from app.main import create_app

    api_app = create_app()
    add_to(api_app, load_plan(conditions))
    return api_app
