"""Export and delete, on sessions that a test plays through the API. No such data is a result."""

import contextlib
import csv
import re
from datetime import datetime, timedelta

import pytest

from app.models.audit_log import AuditLog
from app.models.handoff import Handoff
from app.study import __main__ as cli
from app.study.analysis import compute, report
from app.study.models import StudyAnswer, StudyInfo, StudyRatings, StudyStep
from app.study.place import DATABASE, OWN, StudyRefused, database_name
from app.study.records import (
    ANSWERS, COLUMNS, PARTICIPANTS, RATINGS, RECORD, SHEET_COLUMNS, SHEETS, STEPS, delete, export)
from tests.study.conftest import REASON, participant, seat


def read(folder, name) -> list:
    with (folder / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def exported(seat, folder, database="a-test.db"):
    seat.db.expire_all()
    export(seat.db, seat.plan.cases, folder, database)
    return folder


def test_every_file_with_its_columns(either, tmp_path):
    either.session(3)
    folder = exported(either, tmp_path / "out")

    assert {p.name for p in folder.iterdir()} == {*COLUMNS, *SHEETS, RECORD}
    for name, columns in {**COLUMNS, SHEETS[0]: SHEET_COLUMNS, SHEETS[1]: SHEET_COLUMNS}.items():
        assert list(read(folder, name)[0]) == columns
    cases = 2 * either.conditions
    assert len(read(folder, ANSWERS)) == len(read(folder, SHEETS[0])) == 8 * cases
    assert read(folder, PARTICIPANTS)[0]["status"] == "finished"
    assert read(folder, RATINGS) == [dict(participant="3", demanding="5", annoying="3",
                                          would_use="6")]
    asked = {(a["case"]): 0 for a in read(folder, ANSWERS)}
    for a in read(folder, ANSWERS):
        asked[a["case"]] += int(a["asked"])
        assert a["asked"] == "0" or a["came_up"] == "1"
    assert all(1 <= n <= 4 for n in asked.values())  # in every condition, seen or not


def test_the_score_sheets_tell_neither_who_nor_how(two, tmp_path):
    two.session(3)
    two.session(4)
    folder = exported(two, tmp_path / "out")
    a, b = (read(folder, sheet) for sheet in SHEETS)
    answers = {row["id"]: row for row in read(folder, ANSWERS)}

    assert a == b
    assert set(a[0]) == set(SHEET_COLUMNS)
    assert not {"participant", "condition", "case", "asked", "slip"} & set(a[0])
    assert [r["id"] for r in a] == sorted(r["id"] for r in a)  # by a random id
    order = [(answers[r["id"]]["participant"], answers[r["id"]]["case"]) for r in a]
    assert order != sorted(order)
    assert all(r["right_by_record"] == r["right_by_sent"] == "" for r in a)
    assert all(re.fullmatch("[a-z]{10}", r["id"]) for r in a)


def test_no_date_no_name_and_no_account_leaves(two, tmp_path):
    two.session(3)
    folder = exported(two, tmp_path / "out")

    for path in folder.iterdir():
        text = path.read_text(encoding="utf-8-sig")
        assert not re.search(r"20\d\d-\d\d|@|Asia/|Study participant", text), path.name


def test_a_cell_that_looks_like_a_formula_is_only_text(two, tmp_path):
    two.start(3)
    two.cases()
    two.wait_out_the_break()
    two.recall(answers=lambda *_: ["=1+1", "@me", "-5", "+5", "7.30", "", " ", "ok, \"so\""])
    folder = exported(two, tmp_path / "out")

    given = [row["answer"] for row in read(folder, ANSWERS)][:8]
    assert given == ["'=1+1", "'@me", "'-5", "'+5", "7.30", "", "", 'ok, "so"']
    sheet = read(folder, SHEETS[0])
    assert len(sheet) == 6 * 4  # an empty answer needs no scorer
    assert all(row[c].startswith("\u201c") for row in sheet for c in ("answer", "record", "sent"))


def test_a_scored_sheet_is_never_overwritten(two, tmp_path):
    two.session(3)
    folder = exported(two, tmp_path / "out")
    for path in folder.iterdir():
        if path.name != SHEETS[1]:
            path.unlink()
    before = (folder / SHEETS[1]).read_bytes()

    with pytest.raises(StudyRefused, match="already holds score_b.csv"):
        exported(two, folder)

    assert [p.name for p in folder.iterdir()] == [SHEETS[1]]
    assert (folder / SHEETS[1]).read_bytes() == before


def test_a_session_that_is_stopped_or_running_is_exported_as_what_it_is(two, tmp_path):
    two.start(3)
    two.case()
    two.ok("open", step=2)
    two.ok("stop", reason="TECHNICAL")
    two.ok("close")
    two.start(4)
    folder = exported(two, tmp_path / "out")

    people = {p["participant"]: (p["status"], p["stop_reason"]) for p in read(folder, PARTICIPANTS)}
    assert people == {"3": ("stopped", "TECHNICAL"), "4": ("running", "")}
    second = read(folder, STEPS)[1]
    assert second["opened_s"] and not second["finished_s"] and not second["seconds"]


def test_an_override_is_exported_with_its_reason(two, tmp_path):
    two.start(3)
    two.ok("open", step=1)
    two.ok("override", step=1, reason=REASON)
    row = read(exported(two, tmp_path / "out"), STEPS)[0]

    assert (row["override"], row["override_reason"]) == ("1", REASON)


def score(folder, right):
    """Fill in both sheets of an export. No person scored these: they are made up by a test."""
    answers = {a["id"]: a for a in read(folder, ANSWERS)}
    for sheet in SHEETS:
        rows = read(folder, sheet)
        for row in rows:
            row["right_by_record"], row["right_by_sent"] = right(row, answers[row["id"]])
        with (folder / sheet).open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, SHEET_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)


def test_from_sessions_to_the_report(either, tmp_path):
    """Everyone answers with what was sent, so only the slips are wrong by the record."""
    for number in (1, 2, 3):
        either.session(number, answers=lambda case, _: [f.sent for f in case.facts])
    folder = exported(either, tmp_path / "out")
    score(folder, lambda row, _: (int(row["answer"] == row["record"]),
                                  int(row["answer"] == row["sent"])))

    result = compute(folder)

    assert result["people_counted"] == 3
    for slip in result["slips"]:
        assert (slip["answers"], slip["record"], slip["sent"]) == (6, 0, 6)
    every = [r for r in result["recall"] if r["facts"] == "all"]
    assert all(r["mean"] == pytest.approx(0) for r in every)
    assert result["checks"][0]["handoffs"] == 6 and result["checks"][0]["override"] == 0
    assert all(t["people"] == 3 for t in result["time"])
    assert "# NOT STUDY DATA. Feasibility study" in report(result)
    assert "comes from a-test.db, not study-data/study.db" in report(result)


# ---------------------------------------------------------------- delete

def test_delete_removes_one_person_and_nobody_else(two, tmp_path):
    two.session(3)
    two.session(4)
    others = two.db.query(StudyAnswer).filter(StudyAnswer.participant == 4).count()
    gone = [h for (h,) in two.db.query(StudyStep.handoff_id).filter(
        StudyStep.participant == 3, StudyStep.handoff_id.is_not(None))]

    delete(two.db, 3)

    assert two.db.query(StudyAnswer).filter(StudyAnswer.participant == 4).count() == others == 32
    for table in (StudyAnswer, StudyRatings, StudyStep):
        assert two.db.query(table).filter(table.participant == 3).count() == 0
    assert two.db.query(Handoff).count() == 5
    assert two.db.query(Handoff).filter(Handoff.id.in_(gone)).count() == 0
    assert two.db.query(AuditLog).filter(AuditLog.entity_id.in_(gone)).count() == 0
    left = {c.name: getattr(participant(two.db, 3), c.name)
            for c in type(participant(two.db, 3)).__table__.columns}
    assert {k: v for k, v in left.items() if v is not None} == {
        "number": 3, "conditions": 2, "deleted": True}

    refused = two.post("start", participant=3, consent=True, timezone="UTC")
    assert refused.json()["error"] == "NUMBER_USED"
    rows = read(exported(two, tmp_path / "out"), PARTICIPANTS)
    assert [(r["participant"], r["status"]) for r in rows] == [("3", "deleted"), ("4", "finished")]
    two.session(5)


def test_nothing_of_a_deleted_person_is_left_in_the_file(tmp_path):
    """SQLite keeps what was deleted in free pages until the file is written anew."""
    file = tmp_path / "study.db"
    at = seat(2, file)
    two = next(at)
    two.session(3, answers=lambda *_: ["quagga answer"] * 8)
    two.session(4, answers=lambda *_: ["okapi answer"] * 8)
    assert b"quagga answer" in file.read_bytes()

    delete(two.db, 3)
    next(at, None)

    left = b"".join(path.read_bytes() for path in tmp_path.glob("study.db*"))
    assert b"quagga answer" not in left and b"okapi answer" in left


def test_delete_after_a_stop_and_not_during_a_session(two):
    with pytest.raises(StudyRefused, match="no data"):
        delete(two.db, 3)
    two.start(3)
    two.open_check()
    with pytest.raises(StudyRefused, match="still running"):
        delete(two.db, 3)
    two.ok("stop", reason="PARTICIPANT")

    delete(two.db, 3)

    assert two.now()["screen"] == "START"
    with pytest.raises(StudyRefused, match="no data"):
        delete(two.db, 3)


def test_seconds_are_counted_from_consent(two, tmp_path):
    two.start(3)
    two.case()
    person = participant(two.db, 3)
    step = two.row(1, 3)
    step.opened_at = person.consent_at + timedelta(seconds=100)
    step.finished_at = person.consent_at + timedelta(seconds=161.5)
    two.db.commit()

    row = read(exported(two, tmp_path / "out"), STEPS)[0]

    assert (row["opened_s"], row["finished_s"], row["seconds"]) == ("100.0", "161.5", "61.5")


def test_only_an_unchanged_export_of_the_study_database_is_called_the_study(two, tmp_path):
    """The rest is a try-out or made up, and the title of the report says so."""
    two.session(3)
    folder = exported(two, tmp_path / "out", OWN)
    score(folder, lambda *_: (1, 1))
    title = lambda: report(compute(folder)).splitlines()[0]

    assert title() == "# Feasibility study: recall of 1 people"

    ratings = (folder / RATINGS).read_text(encoding="utf-8-sig")
    (folder / RATINGS).write_text(ratings.replace("5", "6"), encoding="utf-8-sig")
    assert title().startswith("# NOT STUDY DATA. ")
    assert "Changed since the export: ratings.csv." in report(compute(folder))


def test_another_file_called_study_db_is_not_the_studys_own(tmp_path):
    assert database_name(DATABASE) == OWN == "study-data/study.db"
    assert database_name(tmp_path / "study.db") == "another study.db"
    assert database_name("tryout.db") == "tryout.db"


@pytest.mark.parametrize("record", ["", "{", "{}", "[]", '{"files": [], "database": 1}', "\x00"])
def test_a_damaged_record_of_the_export_is_refused_by_name(two, tmp_path, record):
    two.session(3)
    folder = exported(two, tmp_path / "out", OWN)
    score(folder, lambda *_: (1, 1))
    (folder / "export.json").write_text(record, encoding="utf-8")

    with pytest.raises(StudyRefused, match="export.json is damaged"):
        compute(folder)


def test_a_record_saved_with_a_byte_order_mark_is_read(two, tmp_path):
    two.session(3)
    folder = exported(two, tmp_path / "out", OWN)
    score(folder, lambda *_: (1, 1))
    (folder / "export.json").write_text(
        (folder / "export.json").read_text(encoding="utf-8"), encoding="utf-8-sig")

    assert compute(folder)["not_study_data"] == ""


def test_an_export_after_the_cases_changed_is_refused(two, tmp_path, monkeypatch, capsys):
    """It would put the new right answers beside answers to the old cases."""
    two.session(3)
    monkeypatch.setattr(cli, "_database", lambda: contextlib.nullcontext(two.db))
    info = StudyInfo(id=1, conditions=2, content_hash="of other cases", made_at=datetime.utcnow())
    monkeypatch.setattr(two.db, "get", lambda *_: info)

    assert cli.main(["export", "--out", str(tmp_path / "out")]) == 1

    assert "have changed since this study was started" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
