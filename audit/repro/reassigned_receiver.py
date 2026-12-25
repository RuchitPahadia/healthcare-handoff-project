"""After an admin moves an accepted handoff from A to B, who can take it, and can B finish it?

The admin's reassignment changes `responsible_id` but not `assigned_to`. A stays "the receiver".
1. A escalates, resolves, and accepts again: responsibility goes from B back to A.
2. B escalates and resolves the same way: B may neither check, accept, return nor complete.
"""

from app.models.handoff import Handoff
from audit.repro.common import ok, verdict, ward

REASON = "Patient is crashing, no time"


def who(w, url):
    w.db.expire_all()
    handoff = w.db.get(Handoff, url.rsplit("/", 1)[-1])
    names = {id_: name for name, id_ in w.ids.items()}
    return f"{handoff.status.value}, responsible {names[handoff.responsible_id]}, receiver {names[handoff.assigned_to]}"


def moved(w):
    url = w.create(tasks=())
    w.submit(url)
    w.pass_check(url)
    ok(w.accept(url))
    ok(w.call("admin", "POST", f"{url}/reassign", {"to": w.ids["colleague"], "reason": "receiver is off duty"}))
    print("after the admin's reassignment:", who(w, url))
    return url


def again(w, url, person):
    for call, body in (("escalate", {"reason": "late"}), ("resolve-escalation", {"action_taken": "rang"})):
        answer = w.call(person, "POST", f"{url}/{call}", body)
        print(f"  {person} {call}: {answer.status_code} {answer.json().get('error', '')}")
    print("  now:", who(w, url))


with ward() as w:
    url = moved(w)
    again(w, url, "receiver")
    answer = w.accept(url, override=True, reason=REASON)
    print("  receiver accepts by override:", answer.status_code, who(w, url))
    back = "responsible receiver" in who(w, url)
with ward() as w:
    url = moved(w)
    again(w, url, "colleague")
    stuck = True
    for call, body in (("checks", {"timezone": "Asia/Kolkata"}), ("accept", {"override": True, "reason": REASON}),
                       ("return", {"reason": "wrong"}), ("complete", None)):
        answer = w.call("colleague", "POST", f"{url}/{call}", body)
        stuck &= answer.status_code >= 400
        print(f"  colleague {call}: {answer.status_code} {answer.json().get('error', '')}")
    for person, call, body in (("admin", "return", {"reason": "x y z"}), ("admin", "complete", None), ("sender", "return", {"reason": "sent back"})):
        answer = w.call(person, "POST", f"{url}/{call}", body)
        print(f"  way out, {person} {call}: {answer.status_code} {answer.json().get('error', '')}")
verdict(back or stuck)
