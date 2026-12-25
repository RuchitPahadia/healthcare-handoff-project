"""Receiver checks: the database side of app.domain.receiver_check.

The state changes go through app.domain.custody, so the rules the explorer covers are the
ones that run here. Everything flushes and nothing commits: the caller commits once.

Writers take a row lock first (an UPDATE that changes nothing) and only then read what they
decide on, so two requests cannot act on the same state. A check never changes the
handoff's version, content_version or updated_at.

A response carries the current question only: never a correct answer, a later question or
a count of wrong answers. What a receiver entered is written to its column and nowhere
else.
"""

import hashlib
import hmac
import secrets
from dataclasses import asdict, replace
from datetime import datetime, timezone, tzinfo
from random import Random
from statistics import median
from typing import List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, update
from sqlalchemy.orm import Session

from app import policy
from app.config import settings
from app.domain import answers, custody, receiver_check
from app.domain.types import HandoffView
from app.exceptions import (
    BaseAPIException, CheckAttemptsUsed, Forbidden, InvalidStateTransition, NotCurrentQuestion,
    ResourceNotFound, UnknownOption, UnreadableAmount, WrongAnswerForm,
)
from app.models.audit_log import AuditActionEnum, AuditLog
from app.models.handoff import Handoff, HandoffStatusEnum
from app.models.patient import Patient
from app.models.receiver_check import CheckStatusEnum, ReceiverCheck, ReceiverCheckQuestion
from app.models.user import User
from app.repositories.check_repo import ReceiverCheckRepository
from app.schemas.check import (
    AnswerResponse, CheckResponse, CheckTime, MissedFact, MissedFactsResponse, OptionResponse,
    QuestionResponse,
)
from app.schemas.handoff import CheckSummary
from app.services.audit_service import AuditService
from app.services.views import handoff_view
from app.times import to_naive_utc

PENDING_REVIEW = HandoffStatusEnum.PENDING_REVIEW
LIVE = (CheckStatusEnum.OPEN, CheckStatusEnum.PASSED)
_REFUSALS = {"NOT_CURRENT_QUESTION": NotCurrentQuestion, "WRONG_ANSWER_FORM": WrongAnswerForm,
             "UNREADABLE_AMOUNT": UnreadableAmount, "UNKNOWN_OPTION": UnknownOption}


def was_passed(handoff: Handoff, statuses: list) -> bool:
    """What "check.passed" says, from the statuses of the checks on the current content.

    A used pass counts while the handoff stays accepted, unless the present accept was an
    override that had none: the used check of an earlier accept is still on record then.
    After an escalation is resolved the receiver accepts again and needs a new one.
    """
    if CheckStatusEnum.PASSED in statuses:
        return True
    if handoff.accepted_at is None or CheckStatusEnum.CONSUMED not in statuses:
        return False
    override = handoff.override  # the last one, which may be older than the present accept
    return not (override and "CHECK_REQUIRED" in override["skipped"]
                and to_naive_utc(datetime.fromisoformat(override["at"])) >= handoff.accepted_at)


def check_seconds(db: Session, *where) -> dict:
    """{check id: whole seconds from its first question to its last answer}.

    Only of checks answered to the end: `first_correct` is written for no other.
    `where` filters on the check or its handoff.
    """
    question = ReceiverCheckQuestion
    rows = (
        db.query(ReceiverCheck.id, func.min(question.asked_at), func.max(question.answered_at))
        .join(question, question.check_id == ReceiverCheck.id)
        .join(Handoff, Handoff.id == ReceiverCheck.handoff_id)
        .filter(ReceiverCheck.first_correct.is_not(None),
                ReceiverCheck.status != CheckStatusEnum.VOID, *where)
        .group_by(ReceiverCheck.id)
    )
    return {check_id: round((last - first).total_seconds()) for check_id, first, last in rows}


class CheckService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ReceiverCheckRepository(db)
        self.audit = AuditService(db)

    # ---------------------------------------------------------------- the receiver's calls

    def start(self, handoff: Handoff, user_id: str,
              zone: tzinfo = timezone.utc) -> CheckResponse:
        """Open a check, or return the one that is open or already passed.

        A new check writes its times in `zone`; an existing one stays as it was built.
        """
        if user_id != handoff.assigned_to:
            raise Forbidden("Only the receiver can take the check")
        # the patient first, so that two starts on two of their handoffs queue up
        self._lock(Patient, Patient.id == handoff.patient_id)
        self._lock(Handoff, Handoff.id == handoff.id)
        self.db.refresh(handoff)

        current = None
        for check in self._live(handoff.id):
            if (check.receiver_id == user_id
                    and check.content_version == handoff.content_version):
                current = check
            elif check.status == CheckStatusEnum.OPEN:
                # left behind by a change that did not void it; only one may be open
                self._void(check, None, "The handoff changed")
        # one open check for a patient: the other handoffs often say the same things
        if current is None or current.status != CheckStatusEnum.OPEN:
            policy.require_no_open_check(self.db, user_id, handoff.id)

        failed = sum(c.status == CheckStatusEnum.FAILED
                     for c in self._current_content(handoff, user_id))
        # custody hands back the same check if it is open or passed, else a new one
        self._apply(handoff, current, custody.StartCheck(user_id, failed))
        if current is not None:
            return self._response(current)
        return self._response(self._create(handoff, user_id, zone))

    def get(self, check_id: str, user_id: str) -> CheckResponse:
        check, handoff = self._own(check_id, user_id)
        self._require_pending(handoff)
        return self._response(check)

    def answer(self, check_id: str, user_id: str, question_id: str,
               entry: receiver_check.Entry) -> AnswerResponse:
        check, handoff = self._own(check_id, user_id)
        self._require_pending(handoff)
        # answering twice, reopening and voiding all queue here. The handoff is always
        # locked before the check, so that a return cannot run past a final answer.
        self._lock(Handoff, Handoff.id == handoff.id)
        if not self._lock(ReceiverCheck, ReceiverCheck.id == check.id,
                          ReceiverCheck.status == CheckStatusEnum.OPEN):
            raise NotCurrentQuestion()
        self.db.refresh(handoff)
        self.db.refresh(check)
        self._require_pending(handoff)
        if check.content_version != handoff.content_version:
            raise NotCurrentQuestion()

        rows = self._questions(check.id)
        try:
            state, outcome = receiver_check.answer(_restore(rows), question_id, entry,
                                                   ZoneInfo(check.timezone))
        except receiver_check.CheckError as error:
            raise _REFUSALS[error.code]()
        # nothing is written yet, and the refusal is the same whoever the right person is
        if entry.user_id is not None and not self._is_active(entry.user_id):
            raise UnknownOption()

        now = datetime.utcnow()
        values = {"is_correct": outcome.correct, "answered_at": now}
        if entry.option_id is not None:
            values["selected_option_id"] = entry.option_id
        else:
            values["given"] = _given(entry)
        if not outcome.correct:  # the line shown, which later checks count as read
            values["source_line"] = outcome.source_line
        written = self.db.execute(
            update(ReceiverCheckQuestion)
            .where(ReceiverCheckQuestion.id == question_id,
                   ReceiverCheckQuestion.check_id == check.id,
                   ReceiverCheckQuestion.answered_at.is_(None))
            .values(values)
        ).rowcount
        if written != 1:
            raise NotCurrentQuestion()

        following = receiver_check.next_question(state)
        if following is not None:
            next(r for r in rows if r.id == following.id).asked_at = now
        else:
            self._finish(handoff, check, receiver_check.result(state), now)
        self.db.flush()
        return AnswerResponse(correct=outcome.correct, source_line=outcome.source_line,
                              check=self._response(check))

    def reopen(self, check_id: str, user_id: str) -> CheckResponse:
        """Give up the open check to read again.

        It is a failed check after a miss, and after FREE_REOPENS earlier ones.

        Works in any handoff status: an open check hides the handoff, so there must
        always be a way out of it.
        """
        check, handoff = self._own(check_id, user_id)
        self._lock(Handoff, Handoff.id == handoff.id)
        self._lock(ReceiverCheck, ReceiverCheck.id == check.id)
        self.db.refresh(handoff)
        self.db.refresh(check)
        missed = any(r.is_correct is False for r in self._questions(check.id))
        state = self._apply(handoff, check, custody.ReopenCheck(
            user_id, missed, self._reopens(handoff, user_id)))
        self._close(check, CheckStatusEnum(state.check.status), user_id, None)
        return self._response(check)

    # ---------------------------------------------------------------- for the handoff services

    def end_live(self, handoff: Handoff, reason: str, failed_by: Optional[str] = None) -> None:
        """End the open check and any unused pass, as custody does on return and accept.

        They become void, except the open check of `failed_by`, a receiver who accepted
        with an override: that one uses up an attempt.
        """
        self.db.flush()
        # or a final answer could commit a pass between the read and the update
        self._lock(Handoff, Handoff.id == handoff.id)
        for check in self._live(handoff.id):
            if check.status == CheckStatusEnum.OPEN and check.receiver_id == failed_by:
                self._close(check, CheckStatusEnum.FAILED, failed_by, "Accepted with an override")
            else:
                self._void(check, None, reason)

    def void_for_escalation(self, handoff: Handoff, by: str) -> None:
        """An open check hides the handoff, so an escalation ends it. It counts as the
        receiver's own reopen only if they escalated; an unused pass is kept."""
        self._lock(Handoff, Handoff.id == handoff.id)
        for check in self._live(handoff.id):
            if check.status == CheckStatusEnum.OPEN:
                self._void(check, by if by == check.receiver_id else None,
                           "The handoff was escalated")

    def has_passed(self, handoff: Handoff, receiver_id: str) -> bool:
        """A pass by the current receiver on exactly the current content, not yet used."""
        return receiver_id == handoff.assigned_to and any(
            c.status == CheckStatusEnum.PASSED
            for c in self._current_content(handoff, receiver_id))

    def consume_passed(self, handoff: Handoff, receiver_id: str) -> bool:
        """Use up the pass. False if there is none, also when another request just used it."""
        self.db.flush()
        if receiver_id != handoff.assigned_to:
            return False
        used = self.db.execute(
            update(ReceiverCheck)
            .where(ReceiverCheck.handoff_id == handoff.id,
                   ReceiverCheck.receiver_id == receiver_id,
                   ReceiverCheck.content_version == handoff.content_version,
                   ReceiverCheck.status == CheckStatusEnum.PASSED)
            .values(status=CheckStatusEnum.CONSUMED)
        ).rowcount
        return used > 0

    def summary(self, handoff: Handoff) -> CheckSummary:
        """The "check" object of a handoff: the receiver's checks on the current content."""
        checks = self._current_content(handoff, handoff.assigned_to)
        statuses = [c.status for c in checks]
        failed = statuses.count(CheckStatusEnum.FAILED)
        return CheckSummary(
            open_check_id=self.open_check_id(handoff.id, handoff.assigned_to),
            passed=was_passed(handoff, statuses),
            failed_count=failed,
            void_count=statuses.count(CheckStatusEnum.VOID),
            attempts_left=max(0, custody.MAX_FAILED_CHECKS - failed),
        )

    def open_check_id(self, handoff_id: str, user_id: str) -> Optional[str]:
        return self.db.query(ReceiverCheck.id).filter(
            ReceiverCheck.handoff_id == handoff_id,
            ReceiverCheck.receiver_id == user_id,
            ReceiverCheck.status == CheckStatusEnum.OPEN,
        ).scalar()

    def missed_facts(self, sender_id: str) -> MissedFactsResponse:
        """First answers and times on the handoffs this user sent. No receivers."""
        answered = (
            self.db.query(ReceiverCheckQuestion)
            .join(ReceiverCheck, ReceiverCheck.id == ReceiverCheckQuestion.check_id)
            .join(Handoff, Handoff.id == ReceiverCheck.handoff_id)
            .filter(Handoff.created_by == sender_id,
                    ReceiverCheckQuestion.is_follow_up.is_(False),
                    ReceiverCheckQuestion.answered_at.is_not(None))
        )
        kind, field = ReceiverCheckQuestion.kind, ReceiverCheckQuestion.field
        missed = func.sum(case((ReceiverCheckQuestion.is_correct.is_(False), 1), else_=0))
        rows = (answered.with_entities(kind, field, func.count(), missed)
                .group_by(kind, field).order_by(missed.desc(), kind, field).all())
        total = answered.with_entities(
            func.count(ReceiverCheckQuestion.check_id.distinct())).scalar()
        seconds = check_seconds(self.db, Handoff.created_by == sender_id).values()
        return MissedFactsResponse(
            total_checks=total,
            time=CheckTime(
                checks=len(seconds),
                median_seconds=int(median(seconds) + 0.5) if seconds else None),
            by_kind=[MissedFact(kind=k, field=f, asked=a, missed=m) for k, f, a, m in rows])

    # ---------------------------------------------------------------- inside

    def _lock(self, model, *where) -> bool:
        """Take the write lock on one row without changing it. False if nothing matched."""
        table = model.__table__
        keep = {table.c.id: table.c.id}
        if "updated_at" in table.c:  # otherwise onupdate would move it
            keep[table.c.updated_at] = table.c.updated_at
        statement = update(table).where(*where).values(keep)
        return self.db.execute(statement).rowcount == 1

    def _own(self, check_id: str, user_id: str):
        """The caller's check and its handoff. Anyone else's looks like no check at all."""
        check = self.repo.get(check_id)
        if check is None or check.receiver_id != user_id:
            raise ResourceNotFound("Check")
        handoff = self.db.get(Handoff, check.handoff_id)
        if handoff is None or handoff.assigned_to != user_id:
            raise ResourceNotFound("Check")
        return check, handoff

    @staticmethod
    def _require_pending(handoff: Handoff) -> None:
        if handoff.status != PENDING_REVIEW:
            raise InvalidStateTransition(handoff.status.value, PENDING_REVIEW.value)

    def _live(self, handoff_id: str) -> List[ReceiverCheck]:
        return self.db.query(ReceiverCheck).filter(
            ReceiverCheck.handoff_id == handoff_id, ReceiverCheck.status.in_(LIVE),
        ).order_by(ReceiverCheck.created_at, ReceiverCheck.id).populate_existing().all()

    def _current_content(self, handoff: Handoff, receiver_id: str) -> List[ReceiverCheck]:
        return self.db.query(ReceiverCheck).filter(
            ReceiverCheck.handoff_id == handoff.id,
            ReceiverCheck.receiver_id == receiver_id,
            ReceiverCheck.content_version == handoff.content_version,
        ).populate_existing().all()

    def _reopens(self, handoff: Handoff, receiver_id: str) -> int:
        """Checks on this content the receiver gave up without it counting. A check the
        system voided (a return, for example) has no user on its record and is not one."""
        return (self.db.query(AuditLog.id)
                .join(ReceiverCheck, ReceiverCheck.id == AuditLog.entity_id)
                .filter(ReceiverCheck.handoff_id == handoff.id,
                        ReceiverCheck.receiver_id == receiver_id,
                        ReceiverCheck.content_version == handoff.content_version,
                        AuditLog.entity_type == "RECEIVER_CHECK",
                        AuditLog.action == AuditActionEnum.CHECK_VOID,
                        AuditLog.user_id == receiver_id)
                .count())

    def _is_active(self, user_id: str) -> bool:
        return self.db.query(User.id).filter(
            User.id == user_id, User.is_active.is_(True)).first() is not None

    def _questions(self, check_id: str) -> List[ReceiverCheckQuestion]:
        return self.db.query(ReceiverCheckQuestion).filter(
            ReceiverCheckQuestion.check_id == check_id,
        ).order_by(ReceiverCheckQuestion.position).populate_existing().all()

    def _apply(self, handoff: Handoff, check: Optional[ReceiverCheck], event) -> custody.State:
        """Ask the custody rules; only the parts a check event reads are filled in."""
        state = custody.State(
            status=handoff.status.value, sender=handoff.created_by,
            receiver=handoff.assigned_to, responsible=handoff.responsible_id,
            active=frozenset({event.actor}), admins=frozenset(),
            content_version=handoff.content_version,
            check=None if check is None else custody.Check(
                check.status.value, check.receiver_id, check.content_version),
        )
        try:
            return custody.apply(state, event)[0]
        except custody.Rejected as refused:
            if refused.code == "CHECK_ATTEMPTS_USED":
                raise CheckAttemptsUsed(refused.details.get("failed_attempts"))
            if refused.code == "INVALID_STATE_TRANSITION":
                wanted = "OPEN check" if isinstance(event, custody.ReopenCheck) else "PENDING_REVIEW"
                current = check.status.value if wanted == "OPEN check" else handoff.status.value
                raise InvalidStateTransition(current, wanted)
            raise Forbidden(refused.message)

    def _create(self, handoff: Handoff, user_id: str, zone: tzinfo) -> ReceiverCheck:
        history = (
            self.db.query(ReceiverCheckQuestion)
            .join(ReceiverCheck, ReceiverCheck.id == ReceiverCheckQuestion.check_id)
            .filter(ReceiverCheck.handoff_id == handoff.id,
                    ReceiverCheck.content_version == handoff.content_version,
                    ReceiverCheckQuestion.asked_at.is_not(None))
            .all()
        )
        try:
            # SystemRandom reads the operating system's source: no seed to guess
            view = handoff_view(self.db, handoff)
            state = receiver_check.start(self._without_own_tasks(view, user_id),
                                         secrets.SystemRandom(),
                                         [(row.fact_ref, row.field) for row in history],
                                         _option_rng(handoff.id),
                                         receiver_check.shown_text(
                                             map(_question, history), view, zone), zone)
        except receiver_check.CheckError as error:
            raise BaseAPIException(error.code, "This handoff has too little to ask about.", 409)

        now = datetime.utcnow()
        check = ReceiverCheck(
            id=secrets.token_hex(16), handoff_id=handoff.id, receiver_id=user_id,
            content_version=handoff.content_version, status=CheckStatusEnum.OPEN,
            budget=len(state.questions), created_at=now,
            timezone=getattr(zone, "key", "UTC"))
        self.db.add(check)
        self.db.flush()
        first = receiver_check.next_question(state)
        self.repo.add_questions([
            ReceiverCheckQuestion(
                id=q.id, check_id=check.id, position=position, fact_ref=q.fact_ref,
                kind=q.kind, field=q.field, prompt=q.prompt,
                options=[{"id": o.id, "text": o.text} for o in q.options],
                correct_option_id=q.correct_option_id, answer_type=q.answer_type,
                expected=_expected(q), is_follow_up=q.is_follow_up,
                source_line=q.source_line, asked_at=now if q.id == first.id else None)
            for position, q in enumerate(receiver_check.records(state))
        ])
        self._record("CHECK_START", check, user_id)
        return check

    def _without_own_tasks(self, view: HandoffView, user_id: str) -> HandoffView:
        """A receiver who has accepted once may have added tasks. They know those unread."""
        own = {row.entity_id for row in self.db.query(AuditLog.entity_id).filter(
            AuditLog.entity_type == "HANDOFF_ITEM",
            AuditLog.entity_id.in_([task.id for task in view.tasks]),
            AuditLog.action == AuditActionEnum.CREATE,
            AuditLog.user_id == user_id)}
        return replace(view, tasks=tuple(t for t in view.tasks if t.id not in own))

    def _finish(self, handoff: Handoff, check: ReceiverCheck,
                result: receiver_check.Result, now: datetime) -> None:
        state = self._apply(handoff, check, custody.FinishCheck(check.receiver_id, result.passed))
        written = self.db.execute(
            update(ReceiverCheck)
            .where(ReceiverCheck.id == check.id, ReceiverCheck.status == CheckStatusEnum.OPEN)
            .values(status=CheckStatusEnum(state.check.status),
                    first_correct=result.first_correct, finished_at=now)
        ).rowcount
        if written != 1:
            raise NotCurrentQuestion()
        self._record("CHECK_PASS" if result.passed else "CHECK_FAIL", check, check.receiver_id,
                     old=CheckStatusEnum.OPEN)

    def _void(self, check: ReceiverCheck, by: Optional[str], reason: Optional[str]) -> None:
        self._close(check, CheckStatusEnum.VOID, by, reason)

    def _close(self, check: ReceiverCheck, status: CheckStatusEnum, by: Optional[str],
               reason: Optional[str]) -> None:
        """End a check before its last question."""
        old = check.status
        changed = self.db.execute(
            update(ReceiverCheck)
            .where(ReceiverCheck.id == check.id, ReceiverCheck.status == old)
            .values(status=status, finished_at=datetime.utcnow())
        ).rowcount
        self.db.refresh(check)
        if changed:
            action = "CHECK_FAIL" if status == CheckStatusEnum.FAILED else "CHECK_VOID"
            self._record(action, check, by, old=old, reason=reason)

    def _record(self, action: str, check: ReceiverCheck, by: Optional[str],
                old: Optional[CheckStatusEnum] = None, reason: Optional[str] = None) -> None:
        """Statuses only: no prompt, field, answer or score goes into the audit log."""
        self.audit.log_action(
            by, "RECEIVER_CHECK", check.id, action,
            old_values=None if old is None else {"status": old.value},
            new_values={"status": check.status.value, "handoff_id": check.handoff_id,
                        "content_version": check.content_version},
            reason=reason)

    def _response(self, check: ReceiverCheck) -> CheckResponse:
        rows = self._questions(check.id)
        question = None
        if check.status == CheckStatusEnum.OPEN:
            current = receiver_check.next_question(_restore(rows))
            if current is not None:
                kind = current.answer_type
                question = QuestionResponse(
                    id=current.id, prompt=current.prompt, is_follow_up=current.is_follow_up,
                    answer_type=kind,
                    options=[OptionResponse(id=o.id, text=o.text) for o in current.options],
                    units=list(answers.UNITS) if kind == receiver_check.DOSE else [],
                    timezone=check.timezone if kind == receiver_check.TIME else None)
        return CheckResponse(
            id=check.id, handoff_id=check.handoff_id, status=check.status.value,
            asked=sum(1 for r in rows if r.asked_at is not None and not r.is_follow_up),
            budget=check.budget, question=question, attempts_left=self._attempts_left(check))

    def _attempts_left(self, check: ReceiverCheck) -> Optional[int]:
        """So that the page of a finished check need not load the handoff to say it."""
        if check.status == CheckStatusEnum.OPEN:
            return None
        failed = self.db.query(ReceiverCheck.id).filter(
            ReceiverCheck.handoff_id == check.handoff_id,
            ReceiverCheck.receiver_id == check.receiver_id,
            ReceiverCheck.content_version == check.content_version,
            ReceiverCheck.status == CheckStatusEnum.FAILED).count()
        return max(0, custody.MAX_FAILED_CHECKS - failed)


def _option_rng(handoff_id: str) -> receiver_check.OptionRng:
    """The same wrong options for the same question in every check. Keyed with the server
    secret, so that nobody outside can work out which text is the odd one."""
    def generator(fact_ref: str, field: str) -> Random:
        message = f"check-options|{handoff_id}|{fact_ref}|{field}".encode()
        return Random(hmac.new(settings.secret_key.encode(), message, hashlib.sha256).digest())
    return generator


def _expected(question: receiver_check.Question) -> Optional[dict]:
    """What the column holds for a typed question; a choice keeps its correct option."""
    if question.answer_type == receiver_check.CHOICE:
        return None
    return {"accepted": [asdict(a) for a in question.accepted],
            "due": question.due.isoformat() if question.due else None,
            "person_id": question.person_id}


def _given(entry: receiver_check.Entry) -> dict:
    """The fields of the form that was sent."""
    return {name: value.isoformat() if isinstance(value, datetime) else value
            for name, value in asdict(entry).items() if value not in (None, False)}


def _question(row: ReceiverCheckQuestion) -> receiver_check.Question:
    expected = row.expected or {}
    entry = None
    if row.answered_at is not None:
        entry = receiver_check.Entry(**(row.given or {"option_id": row.selected_option_id}))
    return receiver_check.Question(
        id=row.id, fact_ref=row.fact_ref, kind=row.kind, field=row.field, prompt=row.prompt,
        options=tuple(receiver_check.Option(o["id"], o["text"]) for o in row.options),
        correct_option_id=row.correct_option_id, source_line=row.source_line,
        is_follow_up=row.is_follow_up, answer_type=row.answer_type,
        accepted=tuple(receiver_check.Accepted(**a) for a in expected.get("accepted", ())),
        due=datetime.fromisoformat(expected["due"]) if expected.get("due") else None,
        person_id=expected.get("person_id"), entry=entry, is_correct=row.is_correct)


def _restore(rows: List[ReceiverCheckQuestion]) -> receiver_check.CheckState:
    return receiver_check.restore(map(_question, rows))
