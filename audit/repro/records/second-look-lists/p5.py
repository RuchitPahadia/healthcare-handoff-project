"""(a) old failed check's attempts_left after new content; (b) priority-only change after opening."""
from audit.repro.common import ok, ward

with ward() as w:
    h = w.create(tasks=()); w.submit(h)
    for n in range(3):
        c = w.finish(w.start_check(h), miss_first=True)
        print("attempt", n + 1, c["status"], "attempts_left", c["attempts_left"])
    last = c["id"]
    ok(w.call("receiver", "POST", f"{h}/return", {"reason": "please fix"}))
    ok(w.call("sender", "PATCH", h, {"diagnosis_summary": "Changed text for a new content version."}))
    w.submit(h)
    print("after new content: GET /checks/{old} attempts_left =", ok(w.call("receiver", "GET", f"/checks/{last}"))["attempts_left"],
          "| handoff check.attempts_left =", w.handoff(h)["check"]["attempts_left"])

with ward() as w:
    h = w.create(tasks=(), priority="LOW"); w.submit(h)
    ok(w.call("receiver", "GET", h))
    ok(w.call("receiver", "POST", f"{h}/return", {"reason": "please fix"}))
    before = w.handoff(h)
    ok(w.call("sender", "PATCH", h, {"priority": "CRITICAL"})); w.submit(h)
    after = w.handoff(h)
    e = ok(w.call("receiver", "GET", "/handoffs"))["items"][0]
    print("content_version", before["content_version"], "->", after["content_version"])
    print("list, receiver has not fetched it since: opened =", e["opened"], "priority =", e["priority"])
    c = w.start_check(h)
    texts = []
    while c["question"] is not None:
        q = c["question"]
        texts.append(q.get("text") or q.get("prompt") or str(q))
        c = w.answer(c)["check"]
    print("questions of the next check:", texts)
