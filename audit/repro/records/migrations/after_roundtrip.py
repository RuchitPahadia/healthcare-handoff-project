"""Down to TARGET and back to head, then use the app. after_roundtrip.py 0001|0004"""
import common, sys, json, sqlite3, logging
target = sys.argv[1]
path = common.setup("after", copy_from="filled.db")
logging.disable(logging.CRITICAL)
info = json.load(open(common.OUT + "/ids.json", encoding="utf-8")); ids = info["ids"]
from fastapi.testclient import TestClient
from app.main import app
from app.db.database import get_db, SessionLocal
app.dependency_overrides[get_db] = get_db
from tests import helpers
from tests.integration.common import Ward
client = TestClient(app, raise_server_exceptions=False)
heads = {n: helpers.login(client, f"{n}@example.com") for n in ("sender", "receiver", "colleague", "admin")}
def call(who, m, u, b=None): return client.request(m, u, json=b, headers=heads[who])
def who(uid): return next((n for n, i in info["users"].items() if i == uid), uid)
def snapshot(key):
    u = ids[key]; h = call("sender", "GET", u).json(); it = call("sender", "GET", u + "/items").json().get("items", [])
    return (h.get("status"), "responsible=" + str(who(h.get("responsible_id"))), [(i["title"], "owner=" + who(i["owner_id"]), i["transfer_state"]) for i in it])
keys = ["esc_resolved", "accepted", "pending"]
before = {k: snapshot(k) for k in keys}
own = call("receiver", "GET", "/handoffs?limit=100")
common.alembic("downgrade", target); common.alembic("upgrade", "head")
for k in keys:
    print(f"[{k}]\n  before: {before[k]}\n  after : {snapshot(k)}")
fails = []; n = 0
for w in heads:
    urls = ["/handoffs", "/handoffs/mine" , "/patients", "/users", "/wards", "/shift-sessions", "/me/work", "/auth/me"]
    for key, u in ids.items():
        if not u: continue
        urls += [u, u + "/items", u + "/questions", u + "/history", u + "/checks", u + "/escalations", u + "/summary"]
    for url in urls:
        r = call(w, "GET", url); n += 1
        if r.status_code >= 500: fails.append((w, url, r.status_code))
print("GETs:", n, "server errors:", len(fails), fails[:6])
for p in app.openapi()["paths"]:
    pass
W = Ward.__new__(Ward); W.client = client; W.db = SessionLocal(); W.heads = heads; W.ids = info["users"]
for key in ("open_check", "passed_check", "failed_check", "pending"):
    u = ids[key]
    try:
        for t, i in W.items(u, "receiver").items():
            if i["transfer_state"] == "PROPOSED": W.decide(u, t, "ACCEPT")
        c = call("receiver", "POST", u + "/checks")
        if c.status_code == 200:
            W.finish(c.json()); a = W.accept(u); print(key, "new check + accept ->", a.status_code)
        else: print(key, "start check ->", c.status_code, c.text[:120])
    except AssertionError as e: print(key, "AssertionError", str(e)[:200])
    except Exception as e: print(key, type(e).__name__, str(e)[:200])
