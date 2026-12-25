"""Migrations 0002 to 0007 on a database that already holds rows."""

import json

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.receiver_check import Entry
from app.services.check_service import CheckService
from tests.test_migrations import alembic_config, empty_database, schema_differences  # noqa: F401

# id, status, accepted
HANDOFFS = (
    ("draft", "DRAFT", False),
    ("pending", "PENDING_REVIEW", False),
    ("accepted", "ACCEPTED", True),
    ("completed", "COMPLETED", True),
    ("esc_before", "ESCALATED", False),
    ("esc_after", "ESCALATED", True),
)
WHEN = "2026-01-01 00:00:00.000000"


def rows(engine, sql):
    with engine.connect() as connection:
        return {row[0]: tuple(row[1:]) for row in connection.execute(text(sql))}


def run(engine, sql, **values):
    with engine.begin() as connection:
        connection.execute(text(sql), values)


@pytest.fixture
def old_database(empty_database):
    command.upgrade(alembic_config(), "0001")
    for user in ("sender", "receiver", "other"):
        run(empty_database,
            "INSERT INTO users (id, email, hashed_password, role, is_active, created_at) "
            "VALUES (:id, :id || '@example.com', 'x', 'DOCTOR', 1, :at)", id=user, at=WHEN)
    run(empty_database,
        "INSERT INTO patients (id, mrn, name, created_by, created_at) "
        "VALUES ('p', 'MRN-1', 'Synthetic Patient', 'sender', :at)", at=WHEN)
    for handoff, state, accepted in HANDOFFS:
        run(empty_database,
            "INSERT INTO handoffs (id, patient_id, created_by, assigned_to, status, priority, "
            "created_at, accepted_at) VALUES (:id, 'p', 'sender', 'receiver', :status, 'MEDIUM', :at, :accepted)",
            id=handoff, status=state, at=WHEN, accepted=WHEN if accepted else None)
        # assigned to somebody who is neither sender nor receiver
        run(empty_database,
            "INSERT INTO handoff_items (id, handoff_id, title, item_type, assigned_to, status, created_at) "
            "VALUES (:id, :handoff, 'Task', 'OTHER', 'other', 'OPEN', :at)",
            id=f"item_{handoff}", handoff=handoff, at=WHEN)
    run(empty_database,
        "INSERT INTO audit_logs (id, entity_type, entity_id, action, created_at) "
        "VALUES ('a', 'HANDOFF', 'draft', 'CREATE', :at)", at=WHEN)
    return empty_database


def test_old_rows_are_given_an_owner_and_a_responsible_person(old_database):
    command.upgrade(alembic_config(), "head")

    handoffs = rows(old_database,
                    "SELECT id, responsible_id, allergy_status, content_version, version FROM handoffs")
    items = rows(old_database, "SELECT id, owner_id, proposed_to, transfer_state FROM handoff_items")
    for handoff, _, accepted in HANDOFFS:
        assert handoffs[handoff] == ("receiver" if accepted else "sender", "UNKNOWN", 1, 1)
        expected = ("other", None, "ACCEPTED") if accepted else ("sender", "receiver", "PROPOSED")
        assert items[f"item_{handoff}"] == expected
    assert schema_differences(old_database) == []


HOLDS, DOES_NOT = ("receiver", ("other", None, "ACCEPTED")), ("sender", ("sender", "receiver", "PROPOSED"))


@pytest.mark.parametrize("action, new, by, expected", [
    # what the app of 0001 wrote (cefacd9): an accept was an UPDATE of the status
    ("UPDATE", {"status": "ACCEPTED"}, "receiver", HOLDS),
    ("UPDATE", {"status": "PENDING_REVIEW"}, "receiver", DOES_NOT),
    # a database that a newer version wrote and that was taken down to 0001
    ("ACCEPT", {"status": "ACCEPTED", "responsible": "receiver"}, "receiver", HOLDS),
    ("ACCEPT", None, "receiver", HOLDS),
    # somebody who received it before, and returned it: they hold it until the present receiver
    # accepts, as in the running app (test_migration_histories.py)
    ("UPDATE", {"status": "ACCEPTED"}, "other", ("other", ("other", "receiver", "PROPOSED"))),
    ("ACCEPT", None, "other", ("other", ("other", "receiver", "PROPOSED"))),
])
def test_who_accepted_before_an_escalation_was_resolved_still_holds_it(
        old_database, action, new, by, expected):
    """The app of 0001 cleared accepted_at then. The record of the accept stayed."""
    holder, task = expected
    run(old_database,
        "INSERT INTO audit_logs (id, user_id, entity_type, entity_id, action, new_values, created_at) "
        "VALUES ('b', :by, 'HANDOFF', 'pending', :action, :new, :at)",
        by=by, action=action, new=json.dumps(new), at=WHEN)

    command.upgrade(alembic_config(), "head")

    assert rows(old_database, "SELECT id, responsible_id FROM handoffs")["pending"] == (holder,)
    assert rows(old_database, "SELECT id, owner_id, proposed_to, transfer_state "
                              "FROM handoff_items")["item_pending"] == task


def test_downgrade_restores_the_old_shape_and_upgrades_again(old_database):
    command.upgrade(alembic_config(), "head")
    run(old_database,
        "INSERT INTO audit_logs (id, entity_type, entity_id, action, reason, created_at) "
        "VALUES ('b', 'HANDOFF', 'accepted', 'ACCEPT_OVERRIDE', 'urgent', :at)", at=WHEN)

    # offered back to the sender after acceptance, so still the owner's task
    run(old_database, "UPDATE handoff_items SET transfer_state = 'PROPOSED', proposed_to = 'sender' "
                      "WHERE id = 'item_accepted'")

    command.downgrade(alembic_config(), "0001")

    items = rows(old_database, "SELECT id, assigned_to FROM handoff_items")
    for handoff, _, accepted in HANDOFFS:
        # an unaccepted task was offered to the receiver; its third-party assignee is not kept
        assert items[f"item_{handoff}"] == ("other" if accepted else "receiver",)
    assert rows(old_database, "SELECT id, action, reason FROM audit_logs") == {
        "a": ("CREATE", None), "b": ("ACCEPT", "[ACCEPT_OVERRIDE] urgent")}
    assert "handoff_facts" not in inspect(old_database).get_table_names()
    assert "responsible_id" not in {c["name"] for c in inspect(old_database).get_columns("handoffs")}

    command.upgrade(alembic_config(), "head")
    assert schema_differences(old_database) == []


@pytest.mark.parametrize("action", ["ACCEPT", "ACCEPT_OVERRIDE"])
def test_downgrade_keeps_the_owner_after_an_accept_that_resolve_cleared(old_database, action):
    """Accepted, escalated and resolved: accepted_at is empty, and a later offer of a task
    is still only an offer."""
    command.upgrade(alembic_config(), "head")
    run(old_database,
        "INSERT INTO audit_logs (id, entity_type, entity_id, action, created_at) "
        "VALUES ('b', 'HANDOFF', 'pending', :action, :at)", action=action, at=WHEN)
    run(old_database, "UPDATE handoff_items SET owner_id = 'other', proposed_to = 'sender', "
                      "transfer_state = 'PROPOSED' WHERE id = 'item_pending'")

    command.downgrade(alembic_config(), "0001")

    items = rows(old_database, "SELECT id, assigned_to FROM handoff_items")
    assert items["item_pending"] == ("other",)
    assert items["item_draft"] == ("receiver",)  # never accepted, as before


TOOK = ("ACCEPT", "receiver", {"status": "ACCEPTED", "responsible_id": "receiver"})
GIVEN = ("REASSIGN", "sender", {"responsible_id": "other"})
ESCALATED = [("ESCALATE", "sender", {"status": "ESCALATED"}),
             ("RESOLVE", "sender", {"status": "PENDING_REVIEW"})]
RETURNED = ("RETURN", "receiver", {"status": "DRAFT"})
KEPT, OFFERED = ("other", None, "ACCEPTED"), ("other", "receiver", "PROPOSED")


@pytest.mark.parametrize("handoff, entries, holder, task, opened", [
    # an admin gives it to somebody else: the receiver stays the receiver
    ("accepted", [TOOK, GIVEN], "other", KEPT, True),
    ("accepted", [TOOK, GIVEN, ("REASSIGN", "sender", {"responsible_id": "receiver"})],
     "receiver", KEPT, True),
    ("pending", [GIVEN], "other", OFFERED, False),
    ("pending", [TOOK, GIVEN, *ESCALATED], "other", KEPT, True),
    # accepted, resolved and returned: the receiver has held it since
    ("draft", [TOOK, *ESCALATED, RETURNED], "receiver", KEPT, False),
    # and sent again, perhaps with other content
    ("pending", [TOOK, *ESCALATED, RETURNED, ("SUBMIT", "sender", {"status": "PENDING_REVIEW"})],
     "receiver", KEPT, False),
])
def test_down_to_the_first_version_and_up_again_keeps_who_holds_a_handoff(
        old_database, handoff, entries, holder, task, opened):
    """0001 has no column for the responsible person, but the audit trail names them."""
    command.upgrade(alembic_config(), "head")
    for number, (action, by, new) in enumerate(entries):
        run(old_database,
            "INSERT INTO audit_logs (id, user_id, entity_type, entity_id, action, new_values, "
            "created_at) VALUES (:id, :by, 'HANDOFF', :handoff, :action, :new, :at)",
            id=str(9 - number), by=by, handoff=handoff, action=action, new=json.dumps(new),
            at=f"2026-01-0{number + 2} 00:00:00.000000")
    run(old_database, "UPDATE handoffs SET responsible_id = :holder WHERE id = :id",
        holder=holder, id=handoff)
    run(old_database, "UPDATE handoff_items SET owner_id = :owner, proposed_to = :to, "
                      "transfer_state = :state WHERE handoff_id = :id",
        owner=task[0], to=task[1], state=task[2], id=handoff)

    command.downgrade(alembic_config(), "0001")
    command.upgrade(alembic_config(), "head")

    assert rows(old_database, "SELECT id, responsible_id FROM handoffs")[handoff] == (holder,)
    assert rows(old_database, "SELECT handoff_id, owner_id, proposed_to, transfer_state "
                              "FROM handoff_items")[handoff] == task
    assert (handoff in rows(old_database, "SELECT handoff_id FROM handoff_openings")) == opened


CREATED = ("CREATE", "sender", {"status": "DRAFT", "responsible_id": "sender"})
ACCEPTED_IN_0001 = ("UPDATE", "receiver", {"status": "ACCEPTED"})


@pytest.mark.parametrize("before, since", [
    ([CREATED], [ACCEPTED_IN_0001]),
    # an admin had given it to somebody else, and then its receiver accepted
    ([CREATED, GIVEN], [ACCEPTED_IN_0001]),
    # another receiver had accepted and returned it; the sender gave it to this one
    ([("ACCEPT", "other", {"status": "ACCEPTED", "responsible_id": "other"}),
      ("RETURN", "other", {"status": "DRAFT"})],
     [("UPDATE", "sender", {"status": "DRAFT"}), ACCEPTED_IN_0001]),
])
def test_an_accept_in_the_first_version_counts_more_than_an_older_name(old_database, before, since):
    """The first version writes no name beside its accept, so the names in the trail are older."""
    def log(entries, first):
        for number, (action, by, new) in enumerate(entries, first):
            run(old_database,
                "INSERT INTO audit_logs (id, user_id, entity_type, entity_id, action, new_values, "
                "created_at) VALUES (:id, :by, 'HANDOFF', 'accepted', :action, :new, :at)",
                id=str(9 - number), by=by, action=action, new=json.dumps(new),
                at=f"2026-01-0{number + 2} 00:00:00.000000")

    command.upgrade(alembic_config(), "head")
    log(before, 0)
    command.downgrade(alembic_config(), "0001")
    log(since, len(before))

    command.upgrade(alembic_config(), "head")

    assert rows(old_database, "SELECT id, responsible_id FROM handoffs")["accepted"] == ("receiver",)
    assert rows(old_database, "SELECT handoff_id, transfer_state FROM handoff_items")[
        "accepted"] == ("ACCEPTED",)


def test_only_one_check_of_a_handoff_can_be_open(old_database):
    command.upgrade(alembic_config(), "head")
    insert = ("INSERT INTO receiver_checks (id, handoff_id, receiver_id, content_version, status, budget, "
              "created_at) VALUES (:id, 'pending', 'receiver', 1, :status, 2, :at)")
    run(old_database, insert, id="one", status="OPEN", at=WHEN)
    run(old_database, insert, id="two", status="FAILED", at=WHEN)

    with pytest.raises(IntegrityError):
        run(old_database, insert, id="three", status="OPEN", at=WHEN)


def test_old_accounts_are_named_after_their_address(old_database):
    command.upgrade(alembic_config(), "head")
    assert rows(old_database, "SELECT id, display_name, email FROM users") == {
        user: (user, f"{user}@example.com") for user in ("sender", "receiver", "other")}

    # nothing hanging from an account is lost when the table is rebuilt
    command.downgrade(alembic_config(), "0002")
    assert "display_name" not in {c["name"] for c in inspect(old_database).get_columns("users")}
    assert len(rows(old_database, "SELECT id, created_by FROM handoffs")) == len(HANDOFFS)


def test_questions_are_dropped_and_their_audit_rows_stay_readable(old_database):
    command.upgrade(alembic_config(), "head")
    run(old_database,
        "INSERT INTO handoff_questions (id, handoff_id, text, content_version, asked_by, asked_at) "
        "VALUES ('q', 'pending', 'Which dose?', 1, 'receiver', :at)", at=WHEN)
    for row, action in (("b", "QUESTION_ASK"), ("c", "QUESTION_ANSWER")):
        run(old_database,
            "INSERT INTO audit_logs (id, entity_type, entity_id, action, created_at) "
            "VALUES (:id, 'HANDOFF_QUESTION', 'q', :action, :at)", id=row, action=action, at=WHEN)

    command.downgrade(alembic_config(), "0003")

    assert "handoff_questions" not in inspect(old_database).get_table_names()
    assert rows(old_database, "SELECT id, action, reason FROM audit_logs") == {
        "a": ("CREATE", None), "b": ("UPDATE", "[QUESTION_ASK] "),
        "c": ("UPDATE", "[QUESTION_ANSWER] ")}

    command.upgrade(alembic_config(), "head")
    assert schema_differences(old_database) == []
    assert len(rows(old_database, "SELECT id, created_by FROM handoffs")) == len(HANDOFFS)


OPTIONS = json.dumps([{"id": "yes", "text": "Stable"}, {"id": "no", "text": "I am not sure"}])


def add_check(engine, check, handoff, status, answered=0):
    """A choice check of two questions, as the 0004 code wrote it."""
    run(engine,
        "INSERT INTO receiver_checks (id, handoff_id, receiver_id, content_version, status, "
        "budget, created_at) VALUES (:id, :handoff, 'receiver', 1, :status, 2, :at)",
        id=check, handoff=handoff, status=status, at=WHEN)
    for position in range(2):
        done = position < answered
        run(engine,
            "INSERT INTO receiver_check_questions (id, check_id, position, fact_ref, kind, field, "
            "prompt, options, correct_option_id, is_follow_up, selected_option_id, is_correct, "
            "source_line, asked_at, answered_at) VALUES (:id, :check, :position, :ref, "
            "'ILLNESS_SEVERITY', 'severity', 'How ill?', :options, 'yes', 0, :chosen, :right, "
            "'Illness severity: Stable', :asked, :answered)",
            id=f"{check}-{position}", check=check, position=position,
            ref="illness_severity", options=OPTIONS,
            chosen="yes" if done else None, right=True if done else None,
            asked=WHEN if position <= answered else None, answered=WHEN if done else None)


def answer(engine, check, question, option):
    with Session(engine, autoflush=False) as db:
        reply = CheckService(db).answer(check, "receiver", question, Entry(option_id=option))
        db.commit()
        return reply


def test_checks_from_before_typed_answers_go_on_as_they_were(old_database):
    command.upgrade(alembic_config(), "0004")
    add_check(old_database, "open", "pending", "OPEN", answered=1)
    add_check(old_database, "passed", "accepted", "PASSED", answered=2)

    command.upgrade(alembic_config(), "head")

    assert rows(old_database, "SELECT id, status, timezone FROM receiver_checks") == {
        "open": ("OPEN", "UTC"), "passed": ("PASSED", "UTC")}
    assert set(rows(old_database, "SELECT id, answer_type, expected, given FROM "
                                  "receiver_check_questions").values()) == {("CHOICE", None, None)}
    reply = answer(old_database, "open", "open-1", "yes")
    assert reply.correct and reply.check.status == "PASSED"
    assert schema_differences(old_database) == []


def test_downgrade_leaves_rows_the_code_before_typed_answers_can_read(old_database):
    command.upgrade(alembic_config(), "head")
    add_check(old_database, "choice", "draft", "OPEN")
    add_check(old_database, "typed", "pending", "OPEN")
    add_check(old_database, "passed", "accepted", "PASSED", answered=2)
    # an open check with one typed question, even one not yet asked, and a finished one
    typed = ("UPDATE receiver_check_questions SET answer_type = 'NAME', options = '[]', "
             "correct_option_id = NULL, expected = :expected, selected_option_id = NULL, "
             "given = :given, is_correct = :right WHERE id = :id")
    run(old_database, typed, id="typed-1", expected="{}", given=None, right=None)
    run(old_database, typed, id="passed-0", expected="{}", given='{"text": "Latex"}', right=True)
    run(old_database, typed, id="passed-1", expected="{}", given='{"not_sure": true}', right=False)

    command.downgrade(alembic_config(), "0004")

    assert rows(old_database, "SELECT id, status, finished_at IS NOT NULL FROM receiver_checks") == {
        "choice": ("OPEN", 0), "typed": ("VOID", 1), "passed": ("PASSED", 0)}
    stored = rows(old_database, "SELECT id, options, correct_option_id, selected_option_id "
                                "FROM receiver_check_questions")
    assert len(stored) == 6
    assert stored["typed-0"] == (OPTIONS, "yes", None)  # a choice row is left as it was
    assert stored["typed-1"] == ("[]", "typed-right", None)
    assert stored["passed-0"] == ("[]", "typed-right", "typed-right")
    assert stored["passed-1"] == ("[]", "typed-right", "typed-wrong")
    (log,) = rows(old_database, "SELECT entity_id, user_id, action, old_values, new_values "
                                "FROM audit_logs WHERE entity_type = 'RECEIVER_CHECK'").items()
    assert log[0] == "typed" and log[1][:2] == (None, "CHECK_VOID")
    assert json.loads(log[1][2]) == {"status": "OPEN"}
    assert json.loads(log[1][3]) == {
        "status": "VOID", "handoff_id": "pending", "content_version": 1}
    columns = {c["name"] for c in inspect(old_database).get_columns("receiver_check_questions")}
    assert not columns & {"answer_type", "expected", "given"}

    # the index that allows one open check is still only about open ones
    with pytest.raises(IntegrityError):
        add_check(old_database, "second", "draft", "OPEN")
    add_check_row = ("INSERT INTO receiver_checks (id, handoff_id, receiver_id, content_version, "
                     "status, budget, created_at) VALUES ('old', 'draft', 'receiver', 1, "
                     "'FAILED', 2, :at)")
    run(old_database, add_check_row, at=WHEN)

    command.upgrade(alembic_config(), "head")
    assert schema_differences(old_database) == []


def every_row(engine):
    """{table: rows}, of all tables but the one that names the revision."""
    tables = [t for t in inspect(engine).get_table_names() if t != "alembic_version"]
    with engine.connect() as connection:
        return {table: [dict(row._mapping) for row in connection.execute(
            text(f"SELECT * FROM {table} ORDER BY id"))] for table in tables}


def test_wards_come_and_go_without_touching_a_row(old_database):
    """A table that was rebuilt with foreign keys on would take its facts and checks along."""
    command.upgrade(alembic_config(), "0005")
    add_check(old_database, "open", "pending", "OPEN", answered=1)
    run(old_database, "INSERT INTO handoff_facts (id, handoff_id, kind, payload, position, "
                      "created_at) VALUES ('f', 'pending', 'ALLERGY', '{}', 0, :at)", at=WHEN)
    before = every_row(old_database)
    assert all(before[t] for t in ("handoff_facts", "handoff_items", "receiver_check_questions"))

    command.upgrade(alembic_config(), "0006")

    # only what 0007 adds is missing
    assert {d[1].name for d in schema_differences(old_database)} == {
        "handoff_openings", "ix_handoff_openings_user_id"}
    after = every_row(old_database)
    assert (after.pop("wards"), after.pop("shift_sessions")) == ([], [])
    for table, column in (("users", "ward_id"), ("patients", "ward_id"),
                          ("handoffs", "session_id")):
        assert {row.pop(column) for row in after[table]} == {None}
    assert after == before

    run(old_database, "INSERT INTO wards (id, name, name_key, created_at) "
                      "VALUES ('w', 'Ward 4', 'ward 4', :at)", at=WHEN)
    run(old_database, "INSERT INTO shift_sessions (id, ward_id, sender_id, receiver_id, "
                      "started_at) VALUES ('s', 'w', 'sender', 'receiver', :at)", at=WHEN)
    run(old_database, "UPDATE handoffs SET session_id = 's'")
    run(old_database, "UPDATE users SET ward_id = 'w'")
    run(old_database, "UPDATE patients SET ward_id = 'w'")
    actions = ("SESSION_START", "SESSION_ADD", "SESSION_TAKE_OUT", "SESSION_END")
    for action in actions:
        run(old_database, "INSERT INTO audit_logs (id, entity_type, entity_id, action, reason, "
                          "created_at) VALUES (:id, 'SHIFT_SESSION', 's', :id, 'why', :at)",
            id=action, at=WHEN)

    command.downgrade(alembic_config(), "0005")

    after = every_row(old_database)
    renamed = {row["id"]: (row["action"], row["reason"]) for row in after["audit_logs"]
               if row["entity_type"] == "SHIFT_SESSION"}
    assert renamed == {action: ("UPDATE", f"[{action}] why") for action in actions}
    after["audit_logs"] = [row for row in after["audit_logs"] if row["id"] not in actions]
    assert after == before

    command.upgrade(alembic_config(), "head")
    assert schema_differences(old_database) == []


def test_whoever_accepted_has_opened_and_nobody_else(old_database):
    """Nothing says who read what before 0007. The rows of the other tables stay as they are."""
    command.upgrade(alembic_config(), "0006")
    run(old_database, "UPDATE handoffs SET content_version = 4 WHERE id = 'accepted'")
    before = every_row(old_database)

    command.upgrade(alembic_config(), "0007")

    assert schema_differences(old_database) == []
    opened = rows(old_database, "SELECT handoff_id, user_id, content_version FROM handoff_openings")
    assert opened == {"accepted": ("receiver", 4), "completed": ("receiver", 1),
                      "esc_after": ("receiver", 1)}

    command.downgrade(alembic_config(), "0006")
    assert every_row(old_database) == before
    command.upgrade(alembic_config(), "head")
    assert len(rows(old_database, "SELECT handoff_id, user_id FROM handoff_openings")) == 3


@pytest.mark.parametrize("entries, opened", [
    ([("ACCEPT", "receiver")], True), ([("ACCEPT_OVERRIDE", "receiver")], True),
    ([("UPDATE", "receiver")], True), ([("UPDATE", "other")], False),  # of the first version
    ([], False), ([("SUBMIT", "receiver")], False),
    # an admin gave it to somebody else since: they were sent nothing
    ([("ACCEPT", "other")], False),
    # returned and sent again: the content may be new
    ([("ACCEPT", "receiver"), ("RETURN", "receiver")], False),
    # edited or returned before it was accepted: what was accepted is still the content
    ([("EDIT", "sender"), ("ACCEPT", "receiver")], True),
    ([("RETURN", "receiver"), ("EDIT", "sender"), ("ACCEPT", "receiver")], True),
    ([("ACCEPT", "receiver"), ("EDIT", "sender")], False),
])
def test_whoever_accepted_has_opened_it_also_after_an_escalation(old_database, entries, opened):
    """Resolving an escalation clears accepted_at, and the person who accepted stays responsible."""
    command.upgrade(alembic_config(), "0006")
    times = [f"2026-01-0{number + 2} 00:00:00.000000" for number in range(len(entries))]
    for number, (action, by) in enumerate(entries):
        status = {"UPDATE": "ACCEPTED", "EDIT": "DRAFT"}.get(action)
        run(old_database, "INSERT INTO audit_logs (id, user_id, entity_type, entity_id, action, "
                          "new_values, created_at) VALUES (:id, :by, 'HANDOFF', 'pending', "
                          ":action, :new, :at)", id=str(number), by=by,
            action="UPDATE" if action == "EDIT" else action,
            new=json.dumps({"status": status}) if status else None, at=times[number])

    command.upgrade(alembic_config(), "0007")

    found = rows(old_database, "SELECT handoff_id, user_id, opened_at FROM handoff_openings")
    accepted = [at for at, (action, _) in zip(times, entries) if action not in ("EDIT", "RETURN")]
    assert found.get("pending") == (("receiver", accepted[-1]) if opened else None)
