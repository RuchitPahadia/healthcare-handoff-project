"""Nothing secret may reach the audit trail, and nothing in it changes."""

import json
import logging

import pytest

from app.models.audit_log import AuditLog
from app.services.audit_service import AuditService
from tests import helpers


def test_secrets_are_removed_at_any_depth(db_session):
    log = AuditService(db_session).log_action(
        user_id=None,
        entity_type="USER",
        entity_id="u1",
        action="UPDATE",
        old_values={"hashed_password": "$2b$04$secret", "role": "nurse"},
        new_values={
            "password": "Secret-Pass-123",
            "nested": [{"access_token": "eyJ.secret", "Authorization": "Bearer secret"}],
            "medication_changes": "kept",
        },
    )

    assert log.old_values == {"role": "nurse"}
    assert log.new_values == {"nested": [{}], "medication_changes": "kept"}


def test_account_actions_leave_no_hash_or_token_in_the_trail(client, db_session):
    admin_id, admin = helpers.user(client, "admin@example.com", "admin")
    signup = client.post(
        "/auth/signup", json={"email": "n@example.com", "password": helpers.PASSWORD}
    )
    client.patch(f"/users/{signup.json()['id']}", json={"role": "nurse"}, headers=admin)

    logs = db_session.query(AuditLog).all()
    trail = json.dumps([log.to_dict() for log in logs])

    assert len(logs) == 2
    for secret in ("hashed_password", "$2b$", helpers.PASSWORD, admin["Authorization"][7:]):
        assert secret not in trail


@pytest.mark.parametrize("change", [
    lambda db, row: setattr(row, "reason", "Another reason"),
    lambda db, row: db.delete(row),
])
def test_the_app_cannot_change_or_delete_a_row_of_the_trail(db_session, change):
    row = AuditService(db_session).log_action(
        user_id=None, entity_type="USER", entity_id="u1", action="UPDATE", reason="As it was")
    db_session.commit()

    change(db_session, row)
    with pytest.raises(RuntimeError, match="audit"):
        db_session.flush()
    db_session.rollback()
    assert db_session.query(AuditLog.reason).all() == [("As it was",)]


def test_a_refused_sign_in_is_in_the_log_without_what_was_typed(client, caplog):
    user_id, _ = helpers.user(client, "n@example.com", "nurse")
    tries = [("n@example.com", "Wrong-Pass-123"), ("zebra@example.com", helpers.PASSWORD)]
    with caplog.at_level(logging.WARNING, logger="app.auth.routes"):
        for email, password in tries:
            assert client.post(
                "/auth/login", json={"email": email, "password": password}).status_code == 401

    lines = [r.getMessage() for r in caplog.records if r.name == "app.auth.routes"]
    assert len(lines) == 2
    assert user_id in lines[0] and "no such account" in lines[1]
    for typed in ("n@example", "zebra", "Wrong-Pass", helpers.PASSWORD):
        assert typed not in " ".join(lines)
