"""Behaviour 4: a 0006 database (current app, then the one step down) upgraded to 0007."""
import lib
lib.migrate("head")
client, Session = lib.app_parts()
from tests.integration.common import Ward, ok
db = Session(); w = Ward(client, db)
ids = w.ids
name = lambda i: next((k for k, v in ids.items() if v == i), i)
def made():
    url = w.create(); w.submit(url)
    for t in w.items(url, "receiver"): w.decide(url, t, "ACCEPT")
    return url
H = {}
H["accepted"] = made(); ok(w.accept(H["accepted"], override=True, reason="Emergency in the next bay"))
H["passed check"] = made(); db.expire_all(); w.pass_check(H["passed check"]); ok(w.accept(H["passed check"]))
for key, resolve in (("accepted, escalated", False), ("accepted, escalated, resolved", True)):
    url = H[key] = made(); ok(w.accept(url, override=True, reason="Emergency in the next bay"))
    ok(w.call("sender", "POST", f"{url}/escalate", {"reason": "Condition worsening today"}))
    if resolve: ok(w.call("sender", "POST", f"{url}/resolve-escalation", {"action_taken": "Seen by a senior"}))
H["not accepted, opened"] = made(); w.handoff(H["not accepted, opened"], "receiver")
url = H["never accepted, escalated, then handoff reassigned"] = made()
ok(w.call("admin", "POST", f"{url}/reassign", {"to": ids["colleague"], "reason": "Cover for leave"}), 200)
db.close()

def listing(url):
    e = next(x for x in ok(w.call("receiver", "GET", "/handoffs"))["items"] if x["id"] == url.split("/")[-1])
    return {k: e.get(k) for k in ("opened", "diagnosis_summary", "priority", "status")}
def table():
    return {k: (lib.q("select status, accepted_at is not null, responsible_id from handoffs where id=?", u.split("/")[-1])[0],
                [name(r[0]) for r in lib.q("select user_id from handoff_openings where handoff_id=?", u.split("/")[-1])])
            for k, u in H.items()}
before_list = {k: listing(u) for k, u in H.items()}
full = lib.dump()
lib.migrate("0006", down=True)
at6 = lib.dump()
lib.migrate("head")
up = lib.dump()
lib.migrate("0006", down=True); again6 = lib.dump(); lib.migrate("head"); up2 = lib.dump()
strip = lambda d: {t: r for t, r in d[1].items() if t not in ("handoff_openings", "alembic_version")}
print("down/up/down/up: other tables unchanged:", strip(full) == strip(at6) == strip(up) == strip(again6) == strip(up2),
      "| schema same after:", full[0] == up[0] == up2[0], "| 0006 schema same twice:", at6[0] == again6[0])
for k, (row, openers) in table().items():
    st, has_at, resp = row
    print(f"\n{k}: status={st} accepted_at_set={bool(has_at)} responsible={name(resp)} openings after upgrade={openers}")
    print("   receiver's list before down/up:", before_list[k])
    print("   receiver's list after        :", listing(H[k]))
print("\nforeign_key_check:", lib.q("PRAGMA foreign_key_check"))
# models against migrated tables
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect
from app.db.base import Base
import app.models
e = create_engine("sqlite:///" + lib.PATH)
with e.connect() as c:
    print("compare_metadata (with types and server defaults):", compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}), Base.metadata))
fresh = create_engine("sqlite:///" + lib.new_db("models")); Base.metadata.create_all(fresh)
def shape(en, t):
    i = inspect(en)
    return ([(x["name"], str(x["type"]), x["nullable"]) for x in i.get_columns(t)], i.get_pk_constraint(t)["constrained_columns"],
            sorted((f["constrained_columns"][0], f["referred_table"], str(f["options"])) for f in i.get_foreign_keys(t)),
            sorted((x["name"], tuple(x["column_names"]), x["unique"]) for x in i.get_indexes(t)))
print("handoff_openings migrated == models:", shape(e, "handoff_openings") == shape(fresh, "handoff_openings"), shape(e, "handoff_openings"))
