"""Rules of docs/API_CONTRACT.md that the server does not keep.

1. "Spaces around a text are dropped", names of patients included, and "a duplicate MRN is 409".
2. Until the receiver has opened a handoff they get no version, because it counts the tasks.
3. Who may return a handoff, when tasks may be added, and the address nobody wrote down.
"""

from audit.repro.common import ok, shift_ward, verdict, ward
from tests import helpers

faults = []
with ward() as w:
    for mrn, name in (("MRN-7", "Asha Rao"), ("MRN-7 ", "Asha Rao"), (" MRN-7", " Asha Rao"), ("   ", "   "), ("\u200b", "\u0301")):
        answer = w.call("sender", "POST", "/patients", {"mrn": mrn, "name": name})
        print(f"patient {mrn!a}, {name!a}: {answer.status_code}")
        if mrn != "MRN-7" and answer.status_code == 201:
            faults.append(mrn)
seen = []
for tasks in ((), ("A", "B", "C")):
    with ward() as w:
        url = w.create(tasks=tasks)
        w.submit(url)
        listed = ok(w.call("receiver", "GET", "/handoffs"))["items"][0]
        answer = w.accept(url, expected_version=0)
        seen.append(answer.json()["details"])
        print(f"{len(tasks)} tasks, never opened: the list says version {listed['version']}, accepting with version 0 says {answer.status_code} {seen[-1]}")
if seen[0] != seen[1]:
    faults.append("version")
with ward() as w:
    url = w.create(tasks=())
    w.submit(url)
    print("an admin returns it (contract, shift handover: 'returned by the receiver or an admin'):",
          w.call("admin", "POST", f"{url}/return", {"reason": "wrong"}).status_code)
    print("the sender adds a task under review (contract: 'never when COMPLETED'):",
          w.call("sender", "POST", f"{url}/items", helpers.item_body()).status_code)
    print("GET /auth/health without signing in, not in the contract:", w.client.get("/auth/health").status_code)
verdict(bool(faults))
