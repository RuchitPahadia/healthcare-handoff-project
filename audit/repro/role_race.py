"""Two admins change one account at once: does each entry of the trail name what it replaced?

A second admin's change is put before every statement of the first one's, one after the other.
"""

import json
import tempfile
from pathlib import Path

from audit.repro.common import get_db, verdict  # noqa: F401
from app.main import app
from app.models.audit_log import AuditLog
from app.models.user import RoleEnum
from app.services.user_service import UserService
from fastapi.testclient import TestClient
from tests import helpers
from tests.test_race_regressions import Lab, attempt

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    lab = Lab(Path(folder))

    def session():
        db = lab.sessions()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = session
    with TestClient(app, raise_server_exceptions=False) as client:
        first, heads = helpers.user(client, "a@example.com", "admin")
        second, _ = helpers.user(client, "b@example.com", "admin")
        person, _ = helpers.user(client, "c@example.com", "intern")
        template, broken = lab.save(), []
        for at in range(1, 60):
            lab.restore(template)
            lab.arm(at, lambda: attempt(lab.sessions, lambda db: UserService(db).update_user(person, second, role=RoleEnum.NURSE)))
            client.patch(f"/users/{person}", json={"role": "doctor"}, headers=heads)
            if lab.before is not None:
                break
            db = lab.sessions()
            chain = [(a.old_values, a.new_values) for a in db.query(AuditLog).filter(AuditLog.entity_id == person, AuditLog.action == "UPDATE").order_by(AuditLog.created_at)]
            db.close()
            chain = [tuple(json.loads(v)["role"] if isinstance(v, str) else v["role"] for v in pair) for pair in chain]
            if any(chain[i][0] != chain[i - 1][1] for i in range(1, len(chain))):
                broken.append((at, chain))
        lab.before = None
    app.dependency_overrides.clear()
    lab.engine.dispose()
print(f"{at - 1} moments tried, trail wrong at {len(broken)}, for example {broken[:2]}")
verdict(bool(broken))
