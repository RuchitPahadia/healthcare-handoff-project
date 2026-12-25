"""During a check, does the refusal of an override tell how many tasks the hidden handoff has?

An override passes the lock on purpose. With a wrong expected_version it is refused with
`current_version`, which starts at 1 and grows by one for every task and edit. Nothing is
written, so the check goes on. Promise, docs/API_CONTRACT.md: "No other response or error detail
may show content of that handoff"; decision 111 hides the version in lists for this very reason.
"""

from audit.repro.common import ok, verdict, ward

seen = {}
for tasks in (0, 1, 3):
    with ward() as w:
        url = w.create(tasks=[f"Task {n}" for n in range(tasks)])
        w.submit(url)
        check = w.start_check(url)
        answer = w.call("receiver", "POST", f"{url}/accept", {
            "override": True, "reason": "Emergency in the next bay", "expected_version": 999999})
        # an accepted handoff is the receiver's to read, so only a refusal is compared
        seen[tasks] = answer.json() if answer.status_code != 200 else "accepted"
        print(f"hidden handoff with {tasks} tasks: {answer.status_code} {seen[tasks]}")
verdict(len({str(body) for body in seen.values()}) > 1)
