"""During a check, does /me/tasks show whether the hidden handoff has a task?

Promise, docs/API_CONTRACT.md, One lock for a patient: "the entries in GET /me/tasks hold one
reduced entry for each locked handoff".
"""

from audit.repro.common import ok, verdict, ward

seen = {}
for tasks in ((), ("Repeat chest film",)):
    with ward() as w:
        url = w.create(tasks=tasks)
        w.submit(url)
        w.start_check(url)
        answer = ok(w.call("receiver", "GET", "/me/tasks"))
        seen[len(tasks)] = {part: len(answer[part]) for part in ("owned", "proposed")}
        print(f"hidden handoff with {len(tasks)} offered tasks: {seen[len(tasks)]}")
verdict(seen[0] != seen[1])
