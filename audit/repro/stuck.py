"""Handoffs that nobody can move or close after the steps the app itself asks for.

An admin may switch an account off only after moving its work (OWNS_OPEN_WORK). The move gives
the new person the responsibility, but none of the sender's or the receiver's rights.
"""

from audit.repro.common import ok, verdict, ward
from tests import helpers

OVERRIDE = {"override": True, "reason": "Nobody else is left here"}


def ways(w, url, people):
    """What each of these people gets from every way to move or close it."""
    moved = []
    for who in people:
        for call, body in (("submit", {}), ("return", {"reason": "sender has left"}), ("accept", OVERRIDE), ("complete", None)):
            answer = w.call(who, "POST", f"{url}/{call}", body)
            print(f"    {who} {call}: {answer.status_code} {answer.json().get('error', '')}")
            moved += [f"{who} {call}"] if answer.status_code == 200 else []
        edited = w.call(who, "PATCH", url, {"diagnosis_summary": "Pneumonia on day three. Monitor closely."})
        print(f"    {who} edit: {edited.status_code} {edited.json().get('error', '')}")
        moved += [f"{who} edit"] if edited.status_code == 200 else []
    return moved


stuck = []
with ward() as w:
    print("1. a draft, its sender leaves")
    url = w.create()
    off = lambda name: w.call("admin", "PATCH", f"/users/{w.ids[name]}", {"is_active": False})
    print("    switch the sender off:", off("sender").json().get("error"))
    ok(w.call("admin", "POST", f"{url}/reassign", {"to": w.ids["colleague"], "reason": "sender has left"}))
    print("    after moving the work:", off("sender").status_code)
    stuck.append(not ways(w, url, ("colleague", "admin", "receiver")))
    print("    now:", w.handoff(url, "colleague")["status"], "responsible", w.handoff(url, "colleague")["responsible_name"])
    ok(w.call("admin", "PATCH", f"/users/{w.ids['sender']}", {"is_active": True}))
    print("    way out, the sender's account is switched on again:", w.submit(url)["status"])
with ward() as w:
    print("2. under review, sender and receiver leave")
    url = w.create(tasks=())
    w.submit(url)
    off = lambda name: w.call("admin", "PATCH", f"/users/{w.ids[name]}", {"is_active": False})
    ok(w.call("admin", "POST", f"{url}/reassign", {"to": w.ids["colleague"], "reason": "sender has left"}))
    print("    switch both off:", off("sender").status_code, off("receiver").status_code)
    stuck.append(not ways(w, url, ("colleague", "admin")))
with ward() as w:
    print("3. a task stays offered to an account that is switched off")
    url = w.create(tasks=())
    w.submit(url)
    w.pass_check(url)
    ok(w.accept(url))
    task = ok(w.call("receiver", "POST", f"{url}/items", helpers.item_body(title="Ring the family")), 201)["id"]
    ok(w.call("receiver", "POST", f"{url}/items/{task}/propose"))
    print("    switch the sender off:", w.call("admin", "PATCH", f"/users/{w.ids['sender']}", {"is_active": False}).status_code)
    again = w.call("receiver", "POST", f"{url}/items/{task}/propose")
    print("    the owner offers it again:", again.status_code, again.json().get("message"))
    print("    the owner completes it:", w.call("receiver", "PATCH", f"{url}/items/{task}", {"status": "COMPLETED"}).status_code)
verdict(any(stuck) or again.status_code != 200)
