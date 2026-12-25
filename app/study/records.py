"""Taking the data out of the study database, and deleting one participant from it."""

import csv
import hashlib
import json
from pathlib import Path
from typing import Dict, Iterable, List

from sqlalchemy import delete as sql_delete, text
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.handoff import Handoff
from app.models.handoff_item import HandoffItem
from app.models.receiver_check import ReceiverCheck
from app.study.cases import StudyCase
from app.study.models import StudyAnswer, StudyParticipant, StudyRatings, StudyStep
from app.study.place import StudyRefused

PARTICIPANTS, STEPS, RATINGS, ANSWERS = (
    "participants.csv", "steps.csv", "ratings.csv", "answers.csv")
SHEETS = ("score_a.csv", "score_b.csv")
RECORD = "export.json"  # what was written, so that the analysis knows where numbers come from

COLUMNS = {
    PARTICIPANTS: ["participant", "conditions", "year_of_study", "status", "stop_reason", "seconds"],
    STEPS: ["participant", "position", "kind", "case", "condition", "opened_s", "finished_s",
            "seconds", "said_back", "checks_answered", "first_missed", "checks_failed", "restarts",
            "override", "override_reason", "facts_asked"],
    RATINGS: ["participant", "demanding", "annoying", "would_use"],
    ANSWERS: ["id", "participant", "case", "condition", "question_number", "question", "answer",
              "asked", "came_up", "slip", "answered_s"],
}
SHEET_COLUMNS = ["id", "question", "answer", "record", "sent", "right_by_record", "right_by_sent"]


def _status(person: StudyParticipant) -> str:
    if person.deleted:
        return "deleted"
    if person.stopped_at:
        return "stopped"
    return "finished" if person.finished_at else "running"


def _since(start, moment):
    """Seconds since consent. The export holds no date, so no diary can tell who it was."""
    return None if start is None or moment is None else round((moment - start).total_seconds(), 1)


def _plain(value: str) -> str:
    """A spreadsheet runs a cell that begins like a formula."""
    return f"'{value}" if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def _quoted(value: str) -> str:
    """For the scorers' sheets: in quotes "7.30" stays 7.30, and "=1" is no formula."""
    return f"\u201c{value}\u201d"


def _write(path: Path, columns: List[str], rows: Iterable[list]) -> None:
    # with a mark at the start, or Excel reads accents wrongly
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)


def _step_row(step: StudyStep, consent) -> list:
    opened, finished = _since(consent, step.opened_at), _since(consent, step.finished_at)
    seconds = None if finished is None or opened is None else round(
        (step.finished_at - step.opened_at).total_seconds(), 1)
    return [step.participant, step.position, step.kind, step.case_id, step.condition, opened,
            finished, seconds, int(step.said_back), step.checks_answered, step.first_missed,
            step.checks_failed, step.restarts, int(step.override_reason is not None),
            _plain(step.override_reason or ""), None if step.asked is None else len(step.asked)]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(db: Session, cases: Dict[str, StudyCase], out: Path, database: str = "") -> List[str]:
    """Write every file into ``out``. Refused if one is there: a sheet may be scored already.
    ``database`` is what place.database_name says of the file the data comes from."""
    there = [name for name in (*COLUMNS, *SHEETS, RECORD) if (out / name).exists()]
    if there:
        raise StudyRefused(f"{out} already holds {', '.join(there)}. Nothing was written. "
                           "Give --out a new folder.")
    people = {p.number: p for p in db.query(StudyParticipant).order_by(StudyParticipant.number)}
    steps = db.query(StudyStep).order_by(StudyStep.participant, StudyStep.position).all()
    done = {(s.participant, s.case_id): s for s in steps if s.kind == "CASE"}
    answers = db.query(StudyAnswer).order_by(
        StudyAnswer.participant, StudyAnswer.case_id, StudyAnswer.question).all()

    def answer_row(a: StudyAnswer) -> list:
        step, fact = done[a.participant, a.case_id], cases[a.case_id].facts[a.question - 1]
        return [a.id, a.participant, a.case_id, step.condition, a.question, fact.question,
                _plain(a.answer), int(a.question in step.asked), int(a.question in step.came_up),
                int(fact.is_slip), _since(people[a.participant].consent_at, a.answered_at)]

    def sheet_row(a: StudyAnswer) -> list:
        fact = cases[a.case_id].facts[a.question - 1]
        return [a.id, fact.question, *map(_quoted, (a.answer, fact.record, fact.sent)), "", ""]

    out.mkdir(parents=True, exist_ok=True)
    _write(out / PARTICIPANTS, COLUMNS[PARTICIPANTS], [
        [p.number, p.conditions, p.year_of_study, _status(p), p.stop_reason,
         _since(p.consent_at, p.finished_at or p.stopped_at)] for p in people.values()])
    _write(out / STEPS, COLUMNS[STEPS],
           [_step_row(s, people[s.participant].consent_at) for s in steps])
    _write(out / RATINGS, COLUMNS[RATINGS], [
        [r.participant, r.demanding, r.annoying, r.would_use]
        for r in db.query(StudyRatings).order_by(StudyRatings.participant)])
    _write(out / ANSWERS, COLUMNS[ANSWERS], map(answer_row, answers))
    # the ids are random, so their order says nothing. An empty answer needs no scorer.
    to_score = [sheet_row(a) for a in sorted(answers, key=lambda a: a.id) if a.answer]
    for sheet in SHEETS:
        _write(out / sheet, SHEET_COLUMNS, to_score)
    # not the sheets: they are there to be filled in
    (out / RECORD).write_text(json.dumps(
        {"database": database, "files": {name: digest(out / name) for name in COLUMNS}},
        indent=1) + "\n", encoding="utf-8", newline="\n")
    return [*COLUMNS, *SHEETS]


def delete(db: Session, number: int) -> None:
    """Remove everything of one participant but the number, which stays used.

    Commits, and then rewrites the file, so that nothing is left in its free pages.
    """
    person = db.get(StudyParticipant, number)
    if person is None or person.deleted:
        raise StudyRefused(f"There is no data of participant {number}.")
    if not (person.finished_at or person.stopped_at):
        raise StudyRefused(f"The session of participant {number} is still running. Stop it first.")

    handoffs = [s.handoff_id for s in db.query(StudyStep).filter(
        StudyStep.participant == number, StudyStep.handoff_id.is_not(None))]
    about = handoffs + [row.id for table in (HandoffItem, ReceiverCheck)
                        for row in db.query(table.id).filter(table.handoff_id.in_(handoffs))]
    db.execute(sql_delete(AuditLog).where(AuditLog.entity_id.in_(about)))
    # their facts, tasks, checks and questions go with them
    db.execute(sql_delete(Handoff).where(Handoff.id.in_(handoffs)))
    for table in (StudyAnswer, StudyRatings, StudyStep):
        db.execute(sql_delete(table).where(table.participant == number))
    for column in ("year_of_study", "timezone", "consent_at", "started_at", "finished_at",
                   "stopped_at", "stop_reason", "closed_at"):
        setattr(person, column, None)
    person.deleted = True
    db.commit()
    with db.get_bind().connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("VACUUM"))
