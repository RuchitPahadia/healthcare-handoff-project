"""The ways out that docs/KNOWN_ISSUES.md names for F-14 and F-17: do they work?"""

from app.models.handoff import Handoff
from audit.repro.common import ok, verdict, ward

works = []


def note(what: str, answer) -> None:
    works.append(answer.status_code < 400)
    print(f"  {what}: {answer.status_code} {answer.json().get('error', '')}")


def responsible(w, url) -> str:
    w.db.expire_all()
    handoff = w.db.get(Handoff, url.rsplit("/", 1)[-1])
    return next(n for n, i in w.ids.items() if i == handoff.responsible_id)


def left_waiting(w) -> str:
    """Accepted, moved by an admin to the colleague, escalated by them, and resolved."""
    url = w.create(tasks=())
    w.submit(url)
    w.pass_check(url)
    ok(w.accept(url))
    ok(w.call("admin", "POST", f"{url}/reassign", {"to": w.ids["colleague"], "reason": "off duty"}))
    ok(w.call("colleague", "POST", f"{url}/escalate", {"reason": "late"}))
    ok(w.call("colleague", "POST", f"{url}/resolve-escalation", {"action_taken": "rang"}))
    return url


print("F-14, the old receiver accepts again")
with ward() as w:
    url = left_waiting(w)
    w.pass_check(url)
    note("receiver accepts", w.accept(url))
    print("  responsible:", responsible(w, url))

print("F-14, the sender takes it back and sends it to the new person")
with ward() as w:
    url = left_waiting(w)
    note("sender returns it", w.call("sender", "POST", f"{url}/return", {"reason": "goes to somebody else"}))
    print("  responsible meanwhile:", responsible(w, url))
    note("sender changes the receiver", w.call("sender", "PATCH", url, {"assigned_to": w.ids["colleague"]}))
    print("  sender sends it:", w.submit(url)["status"])  # gives every warning a reason
    note("colleague accepts by override", w.call(
        "colleague", "POST", f"{url}/accept", {"override": True, "reason": "It was moved to me already"}))
    works.append(responsible(w, url) == "colleague")
    print("  responsible:", responsible(w, url))

print("F-17, one entry with the new route")
with ward() as w:
    drug = {"drug": "Metronidazole", "action": "START", "route": "PO", "dose": "400 mg",
            "frequency": "q12h", "reason": "Changed from IV, can take tablets again"}
    plan = {"condition": "Temperature above 38.5 C", "action": "Take blood cultures"}
    url = w.create(allergy_status="NONE_KNOWN", facts=[
        {"kind": "MEDICATION", "payload": drug}, {"kind": "CONTINGENCY", "payload": plan}])
    print("  sender sends it:", w.submit(url)["status"])
verdict(not all(works))
