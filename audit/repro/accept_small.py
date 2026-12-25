"""Four small faults around accepting. Each prints what was promised and what happened."""

from unittest import mock

from app.services.check_service import CheckService
from audit.repro.common import ok, verdict, ward

faults = []

print('1. An override needs "at least 10 visible characters". Twelve that draw as nothing:')
for name, letter in (("U+200B", "\u200b"), ("U+2800", "\u2800"), ("U+1D159", "\U0001d159")):
    with ward() as w:
        url = w.create(tasks=())
        w.submit(url)
        code = w.accept(url, override=True, reason=letter * 12).status_code
        print(f"   {name}: {code}")
        faults.append(code == 200)

print("2. A check with a wrong answer uses up one of three attempts. Six, each ended by the sender's escalation:")
with ward() as w:
    url = w.create(tasks=())
    w.submit(url)
    for _ in range(6):
        w.answer(w.start_check(url), right=False)
        ok(w.call("sender", "POST", f"{url}/escalate", {"reason": "late"}))
        ok(w.call("sender", "POST", f"{url}/resolve-escalation", {"action_taken": "rang"}))
    state = w.handoff(url)["check"]
    print("  ", state)
    faults.append(state["attempts_left"] == 3)

print("3. A pass stays valid when an admin moves a task afterwards, whose owner the check may have asked about:")
with ward() as w:
    url = w.create(tasks=("Repeat chest film",))
    w.submit(url)
    w.decide(url, "Repeat chest film", "ACCEPT")
    w.pass_check(url)
    task = w.items(url)["Repeat chest film"]
    ok(w.call("admin", "POST", f"{url}/items/{task['id']}/reassign",
              {"to": w.ids["colleague"], "reason": "sender is off duty"}))
    code = w.accept(url).status_code
    print("   accept afterwards:", code)
    faults.append(code == 200)

print("4. An override that finds the pass just used is told to pass the check first:")
with ward() as w:
    url = w.create(tasks=())
    w.submit(url)
    w.pass_check(url)
    with mock.patch.object(CheckService, "consume_passed", return_value=False):
        answer = w.accept(url, override=True, reason="Emergency in the next bay")
    print("  ", answer.status_code, answer.json())
    faults.append(answer.json().get("error") == "CHECK_REQUIRED")
verdict(any(faults))
