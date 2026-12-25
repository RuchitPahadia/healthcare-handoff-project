"""A database of revision 0001: accepted, escalated and resolved. The app of that time (cefacd9)
cleared accepted_at when it resolved. Its audit entry of the accept was an UPDATE of the status.
Who holds the patient after the upgrade?"""

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.config import settings
from audit.repro.common import verdict

folder = Path(tempfile.mkdtemp())
path = folder / "old.db"
config = Config()
config.set_main_option("script_location", "migrations")
settings.database_url = f"sqlite:///{path.as_posix()}"
command.upgrade(config, "0001")
AT = "2026-01-01 00:00:00.000000"
with sqlite3.connect(path) as db:
    for user in ("sender", "receiver"):
        db.execute("INSERT INTO users(id, email, hashed_password, role, is_active, created_at) VALUES (?, ?, 'x', 'DOCTOR', 1, ?)", (user, f"{user}@example.com", AT))
    db.execute("INSERT INTO patients(id, mrn, name, created_by, created_at) VALUES ('p', 'MRN-1', 'Synthetic', 'sender', ?)", (AT,))
    db.execute("INSERT INTO handoffs(id, patient_id, created_by, assigned_to, status, priority, created_at) VALUES ('h', 'p', 'sender', 'receiver', 'PENDING_REVIEW', 'MEDIUM', ?)", (AT,))
    for number, (action, status) in enumerate((("CREATE", "DRAFT"), ("UPDATE", "PENDING_REVIEW"), ("UPDATE", "ACCEPTED"), ("ESCALATE", "ESCALATED"), ("UPDATE", "PENDING_REVIEW"))):
        db.execute("INSERT INTO audit_logs(id, user_id, entity_type, entity_id, action, new_values, created_at) VALUES (?, 'receiver', 'HANDOFF', 'h', ?, ?, ?)", (str(number), action, json.dumps({"status": status}), AT))
    db.execute("INSERT INTO handoff_items(id, handoff_id, title, item_type, assigned_to, status, created_at) VALUES ('t', 'h', 'done by the receiver', 'OTHER', 'receiver', 'COMPLETED', ?)", (AT,))
db.close()
command.upgrade(config, "head")
db = sqlite3.connect(path)
holder = db.execute("SELECT responsible_id FROM handoffs").fetchone()[0]
owner, state = db.execute("SELECT owner_id, transfer_state FROM handoff_items").fetchone()
db.close()
shutil.rmtree(folder, ignore_errors=True)
print(f"the receiver had accepted; after the upgrade {holder} holds the patient, and the finished task is with {owner}, {state}")
verdict(holder != "receiver" or owner != "receiver")
