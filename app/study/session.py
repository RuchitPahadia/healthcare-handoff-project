"""One session of the study: what the present step is, and what may be done in it.

The server alone knows the place in the session. Every write names the step it is about and
is refused if that is not the present one, so nobody can go back and a second click does
nothing. Everything flushes and nothing commits: the route commits once.
"""

import secrets
from datetime import datetime, timedelta
from typing import List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.exceptions import BaseAPIException
from app.models.handoff import Handoff
from app.models.receiver_check import CheckStatusEnum, ReceiverCheck, ReceiverCheckQuestion
from app.services.check_service import CheckService
from app.services.handoff_service import HandoffService
from app.study import cases
from app.study.assign import C, R
from app.study.models import (
    BREAK, CASE, PRACTICE, RATINGS, RECALL, StudyAnswer, StudyInfo, StudyParticipant,
    StudyRatings, StudyStep,
)

BREAK_TIME = timedelta(minutes=5)
READING = (PRACTICE, CASE)

# No vowels and no digits: a spreadsheet can take "1e5" for a number and "may" for a month.
_ID_LETTERS = "bcdfghjkmnpqrstvwxz"

# a check gives the answer to these fields under another name
_ANSWERED = {("MEDICATION", "reason"): "drug"}


class StudyError(BaseAPIException):
    def __init__(self, code: str, message: str, status: int = 409, **details):
        super().__init__(code, message, status, details or None)


def not_this_step() -> StudyError:
    return StudyError("NOT_THIS_STEP", "The session has moved on.")


def new_answer_id() -> str:
    return "".join(secrets.choice(_ID_LETTERS) for _ in range(10))


class StudySession:
    def __init__(self, db: Session, plan: cases.Plan):
        self.db = db
        self.plan = plan
        self.checks = CheckService(db)
        self.handoffs = HandoffService(db)

    # ---------------------------------------------------------------- reading

    def person(self) -> Optional[StudyParticipant]:
        """The participant whose session is on this computer now, also on its last page."""
        return self.db.query(StudyParticipant).filter(
            StudyParticipant.closed_at.is_(None),
            StudyParticipant.deleted.is_(False)).one_or_none()

    def steps(self, person: StudyParticipant) -> List[StudyStep]:
        return self.db.query(StudyStep).filter(
            StudyStep.participant == person.number).order_by(StudyStep.position).all()

    def step(self, person: StudyParticipant) -> Optional[StudyStep]:
        """The present step, or None if the session is over."""
        if person.finished_at or person.stopped_at:
            return None
        return next((s for s in self.steps(person) if s.finished_at is None), None)

    def handoff(self, step: StudyStep) -> Handoff:
        return self.handoffs.require_handoff(step.handoff_id)

    def check(self, step: StudyStep) -> Optional[ReceiverCheck]:
        """The open or passed check of the step."""
        return self.db.query(ReceiverCheck).filter(
            ReceiverCheck.handoff_id == step.handoff_id,
            ReceiverCheck.status.in_((CheckStatusEnum.OPEN, CheckStatusEnum.PASSED)),
        ).one_or_none() if step.handoff_id else None

    def seconds_left(self, step: StudyStep, now: datetime) -> int:
        left = step.opened_at + BREAK_TIME - now
        # up, so that "0" is never shown before the server agrees
        return max(0, -(-left // timedelta(seconds=1)))

    # ---------------------------------------------------------------- start and end

    def start(self, number: int, year_of_study: Optional[int], timezone: str) -> None:
        self._lock()
        if self.person() is not None:
            raise StudyError("SESSION_RUNNING", "Another session is still open on this computer.")
        order = self.plan.orders.get(number)
        if order is None:
            raise StudyError("NUMBER_NOT_ON_LIST", "This number is not on the assignment list.", 422)
        if self.db.get(StudyParticipant, number) is not None:
            raise StudyError("NUMBER_USED", "This number was used already. Take the next one on "
                                            "the list.")
        self.db.add(StudyParticipant(
            number=number, conditions=self.plan.conditions, year_of_study=year_of_study,
            timezone=timezone, consent_at=datetime.utcnow()))
        self.db.flush()
        plan = [(PRACTICE, self.plan.practice.id, C)]
        plan += [(CASE, case, condition) for case, condition in order]
        plan += [(BREAK, None, None)]
        plan += [(RECALL, case, condition) for case, condition in order]
        plan += [(RATINGS, None, None)]
        self.db.add_all([
            StudyStep(participant=number, position=position, kind=kind, case_id=case,
                      condition=condition)
            for position, (kind, case, condition) in enumerate(plan, 1)])
        self.db.flush()

    def stop(self, reason: str) -> None:
        """At any time. What was recorded stays."""
        self._lock()
        person = self._running()
        step = self.step(person)
        if step is not None and step.handoff_id:
            self.checks.end_live(self.handoff(step), "The study session was stopped")
        person.stopped_at, person.stop_reason = datetime.utcnow(), reason
        self.db.flush()

    def close(self) -> None:
        """Leave the last page, so that the next session can start."""
        self._lock()
        person = self.person()
        if person is None or not (person.finished_at or person.stopped_at):
            raise not_this_step()
        person.closed_at = datetime.utcnow()
        self.db.flush()

    # ---------------------------------------------------------------- a handoff

    def open(self, position: int) -> None:
        """The clock of the case starts here."""
        person, step = self._at(position, *READING)
        if step.opened_at is not None:
            return
        now = datetime.utcnow()
        case = self.plan.case(step.case_id)
        step.handoff_id = cases.send(self.db, case, now, ZoneInfo(person.timezone)).id
        step.opened_at = datetime.utcnow()
        person.started_at = person.started_at or now
        self.db.flush()

    def start_check(self, position: int):
        person, step = self._opened(position)
        if step.condition != C:
            raise not_this_step()
        handoff = self.handoff(step)
        check = self.checks.start(handoff, handoff.assigned_to, ZoneInfo(person.timezone))
        self._note_asked(step)
        return check

    def open_check(self, position: Optional[int] = None):
        """(check id, receiver) of the check that is open now."""
        person = self._running()
        step = self.step(person)
        check = self.check(step) if step is not None and step.kind in READING else None
        if (check is None or check.status != CheckStatusEnum.OPEN
                or position not in (None, step.position)):
            raise not_this_step()
        return check.id, check.receiver_id

    def accept(self, position: int, said_back: bool) -> None:
        person, step = self._opened(position)
        handoff = self.handoff(step)
        if step.condition == C:
            self._count_checks(step)
            self._take_tasks(handoff)
            self.handoffs.accept_handoff(handoff.id, handoff.assigned_to)
        else:
            if step.condition == R and not said_back:
                raise StudyError("NOT_SAID_BACK", "Tick that the handoff was said back first.")
            step.said_back = step.condition == R
            self._ask_unseen(step, person)
        self._finish(person, step)

    def override(self, position: int, reason: str) -> None:
        """The app's emergency override, also from within a check."""
        person, step = self._opened(position)
        if step.condition != C:
            raise not_this_step()
        self._count_checks(step)
        if step.asked is None and step.kind == CASE:
            self._ask_unseen(step, person)
        handoff = self.handoff(step)
        self.handoffs.accept_handoff(handoff.id, handoff.assigned_to, override=True, reason=reason)
        step.override_reason = reason
        self._finish(person, step)

    def _take_tasks(self, handoff: Handoff) -> None:
        """The app asks for each task. Here "Accept" takes them all, in every condition."""
        for item in self.handoffs.item_repo.find_by_handoff(handoff.id):
            if item.proposed_to == handoff.assigned_to and item.pending_decision is None:
                self.handoffs.decide(handoff.id, item.id, handoff.assigned_to, "ACCEPT")

    # ---------------------------------------------------------------- what the check asks

    def _ask_unseen(self, step: StudyStep, person: StudyParticipant) -> None:
        """Build the check the receiver would have got, note what it asks, and end it."""
        handoff = self.handoff(step)
        self.checks.start(handoff, handoff.assigned_to, ZoneInfo(person.timezone))
        self._note_asked(step)
        self.checks.end_live(handoff, "Built for the study and not shown")

    def _asked_in_checks(self, step: StudyStep) -> list:
        """(check, question) of the step, the first check first."""
        return (self.db.query(ReceiverCheck, ReceiverCheckQuestion)
                .join(ReceiverCheckQuestion, ReceiverCheckQuestion.check_id == ReceiverCheck.id)
                .filter(ReceiverCheck.handoff_id == step.handoff_id)
                .order_by(ReceiverCheck.created_at, ReceiverCheck.id,
                          ReceiverCheckQuestion.position).all())

    def _note_asked(self, step: StudyStep) -> None:
        """`asked`: the key facts that are answers to the planned questions of the first
        check. The same rule in every condition, or a restart would add facts in one only.
        """
        if step.asked is not None or step.kind != CASE:
            return
        planned = [q for _, q in self._asked_in_checks(step) if not q.is_follow_up]
        entries = cases.entries(self.db, self.plan.case(step.case_id), step.handoff_id)
        wanted = {(entries.get(q.fact_ref), _ANSWERED.get((q.kind, q.field), q.field))
                  for q in planned}
        facts = self.plan.case(step.case_id).facts
        step.asked = [n for n, f in enumerate(facts, 1) if (f.entry, f.field) in wanted]
        self._note_came_up(step)

    def _note_came_up(self, step: StudyStep) -> None:
        """`came_up`: the key facts whose entry any question was about: planned in the first
        check, or shown in any. Wider than `asked`: a question can name what it does not ask.
        """
        rows = self._asked_in_checks(step)
        entries = cases.entries(self.db, self.plan.case(step.case_id), step.handoff_id)
        met = {entries.get(q.fact_ref) for check, q in rows
               if q.asked_at is not None or (check.id == rows[0][0].id and not q.is_follow_up)}
        facts = self.plan.case(step.case_id).facts
        step.came_up = [n for n, f in enumerate(facts, 1) if f.entry in met]

    def _count_checks(self, step: StudyStep) -> None:
        """Before an override ends an open check, which would count as one more failure."""
        rows = self._asked_in_checks(step)
        checks = {check.id: check for check, _ in rows}.values()
        first = [q for _, q in rows if not q.is_follow_up and q.answered_at is not None]
        step.checks_answered = len(first)
        step.first_missed = sum(not q.is_correct for q in first)
        step.checks_failed = sum(c.status == CheckStatusEnum.FAILED for c in checks)
        step.restarts = sum(c.first_correct is None and c.finished_at is not None for c in checks)
        if rows and step.kind == CASE:
            self._note_came_up(step)

    # ---------------------------------------------------------------- break, recall, ratings

    def end_break(self, position: int) -> None:
        person, step = self._at(position, BREAK)
        left = self.seconds_left(step, datetime.utcnow())
        if left:
            raise StudyError("BREAK_NOT_OVER", "The break is not over yet.", seconds_left=left)
        self._finish(person, step)

    def recall(self, position: int, given: List[str]) -> None:
        person, step = self._at(position, RECALL)
        now = datetime.utcnow()
        self.db.add_all([
            StudyAnswer(id=new_answer_id(), participant=person.number, case_id=step.case_id,
                        question=number, answer=answer, answered_at=now)
            for number, answer in enumerate(given, 1)])
        self._finish(person, step)

    def ratings(self, position: int, **given: Optional[int]) -> None:
        person, step = self._at(position, RATINGS)
        self.db.add(StudyRatings(participant=person.number, **given))
        self._finish(person, step)
        person.finished_at = step.finished_at
        self.db.flush()

    # ---------------------------------------------------------------- inside

    def _lock(self) -> None:
        """One write at a time: SQLite then holds the file until the commit."""
        self.db.execute(update(StudyInfo).values(id=StudyInfo.id))

    def _running(self) -> StudyParticipant:
        person = self.person()
        if person is None or person.finished_at or person.stopped_at:
            raise not_this_step()
        return person

    def _at(self, position: int, *kinds: str):
        self._lock()
        person = self._running()
        step = self.step(person)
        if step is None or step.position != position or step.kind not in kinds:
            raise not_this_step()
        return person, step

    def _opened(self, position: int):
        person, step = self._at(position, *READING)
        if step.opened_at is None:
            raise not_this_step()
        return person, step

    def _finish(self, person: StudyParticipant, step: StudyStep) -> None:
        now = datetime.utcnow()
        step.finished_at = now
        self.db.flush()
        following = self.step(person)
        # a handoff waits until it is opened; the clock of every other step runs at once
        if following is not None and following.kind not in READING:
            following.opened_at = now
        self.db.flush()
