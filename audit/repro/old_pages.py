"""Writes from a page that is out of date, with the bodies the web app really sends.

`web/src/api/client.ts` leaves `expected_version` out for a task decision, a task reassignment and
a handoff reassignment, so the server cannot see that the page is old.
"""

import re

from audit.repro.common import ok, verdict, ward

source = open("web/src/api/client.ts", encoding="utf-8").read()
unversioned = [name for name in ("decideItem", "reassignHandoff", "reassignItem")
               if "ersion" not in re.search(rf"  {name}: .*?\n  \w", source, re.S).group(0)]
print("the web app sends no version for:", unversioned)

with ward() as w:
    url = w.create(tasks=("Recheck potassium at 6h",))
    w.submit(url)
    seen = w.items(url, "receiver")["Recheck potassium at 6h"]
    ok(w.call("sender", "POST", f"{url}/return", {"reason": "the task is wrong"}))
    ok(w.call("sender", "PATCH", f"{url}/items/{seen['id']}", {"title": "Stop the potassium infusion now"}))
    w.submit(url)
    address = f"{url}/items/{seen['id']}/decision"
    print("with the version of the old page:", w.call("receiver", "POST", address, {
        "decision": "ACCEPT", "expected_version": seen["version"]}).json().get("error"))
    decided = ok(w.call("receiver", "POST", address, {"decision": "ACCEPT"}))
    print(f"the receiver read {seen['title']!r}; recorded: {decided['pending_decision']} for {decided['title']!r}")
with ward() as w:
    url = w.create()
    for to in ("colleague", "receiver"):  # the second admin still reads "responsible: sender"
        ok(w.call("admin", "POST", f"{url}/reassign", {"to": w.ids[to], "reason": "the sender is off duty"}))
        print("reassigned to", to, "- responsible now:", w.handoff(url)["responsible_name"])
verdict(bool(unversioned))
