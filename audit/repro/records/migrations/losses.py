"""Values that the round trip changes without the migrations saying so."""
import common, logging, json
path = common.setup("loss", copy_from="filled.db"); logging.disable(logging.CRITICAL)
info = json.load(open(common.OUT + "/ids.json", encoding="utf-8"))
from fastapi.testclient import TestClient
from app.main import app
from app.db.database import get_db
app.dependency_overrides[get_db] = get_db
from tests import helpers
c = TestClient(app, raise_server_exceptions=False)
h = {n: helpers.login(c, f"{n}@example.com") for n in ("sender", "admin")}
import sqlite3
def x(sql):
    k = sqlite3.connect(path); r = k.execute(sql).fetchall(); k.commit(); k.close(); return r
# a name an admin typed, not the start of the address (as app.seed demo stores "Meera Iyer")
x("update users set display_name='Dr. Meera Iyer' where email='receiver@example.com'")
def look():
    u = info["ids"]["returned"]; r = c.get(u, headers=h["sender"]).json()
    a = c.get(info["ids"]["accepted"], headers=h["sender"]).json()
    print("  receiver name:", x("select display_name from users where email='receiver@example.com'")[0][0])
    print("  returned draft, fields about the return:", {k: v for k, v in r.items() if "return" in k})
    print("  accepted handoff: allergy_status", a.get("allergy_status"), "| severity", a.get("illness_severity"), "| facts", len(a.get("facts") or []))
    print("  audit RETURN rows", x("select count(*) from audit_logs where action='RETURN'")[0][0])
print("before:"); look()
common.alembic("downgrade", "0001"); common.alembic("upgrade", "head")
print("after down to 0001 and up to head:"); look()
import re
for f in ("0001_initial_schema", "0002_receiver_check_and_custody", "0003_display_names"):
    src = open(f"migrations/versions/{f}.py", encoding="utf-8").read()
    m = re.search(r'def downgrade\(\) -> None:\s*("""[\s\S]*?""")?', src)
    print(f, "downgrade docstring:", m.group(1))
