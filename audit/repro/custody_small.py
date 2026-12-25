"""Two small things about tasks: a decision that disappears without an entry, and a sentence of
the contract (line 87) that is not true.
"""

from app.models.audit_log import AuditLog
from audit.repro.common import ok, verdict, ward
from tests import helpers


def trail(w, entity):
    return [a.action.value for a in w.db.query(AuditLog).filter(AuditLog.entity_id == entity).order_by(AuditLog.created_at)]


with ward() as w:
    url = w.create(tasks=("Ring the family",))
    w.submit(url)
    w.decide(url, "Ring the family", "DECLINE", "not mine")
    task = w.items(url)["Ring the family"]
    before = trail(w, task["id"])
    ok(w.call("sender", "POST", f"{url}/return", {"reason": "a mistake in it"}))
    now = w.items(url)["Ring the family"]
    print("decision before the return:", task["pending_decision"], "| after it:", now["pending_decision"],
          "| new entries for the task:", trail(w, task["id"])[len(before):])
    silent = task["pending_decision"] != now["pending_decision"] and trail(w, task["id"]) == before
with ward() as w:
    url = w.create(tasks=())
    w.submit(url)
    w.pass_check(url)
    ok(w.accept(url))
    task = ok(w.call("receiver", "POST", f"{url}/items", helpers.item_body(title="Ring the family")), 201)["id"]
    ok(w.call("receiver", "POST", f"{url}/escalate", {"reason": "late"}))
    ok(w.call("receiver", "POST", f"{url}/resolve-escalation", {"action_taken": "rang"}))
    ok(w.call("sender", "POST", f"{url}/return", {"reason": "another receiver"}))
    ok(w.call("sender", "PATCH", url, {"assigned_to": w.ids["colleague"]}))
    item = w.items(url)["Ring the family"]
    names = {i: n for n, i in w.ids.items()}
    print("after a new receiver: owner", names[item["owner_id"]], "| offered to", names[item["proposed_to"]],
          "| the contract says the new one owns it, recorded as REASSIGN:", trail(w, task))
verdict(silent or names[item["owner_id"]] != "colleague")
