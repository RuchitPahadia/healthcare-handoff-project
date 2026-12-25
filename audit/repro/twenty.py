"""Part D: a shift handover of 20 patients with an override, a return and a late patient.

What it expects is worked out from the database and the audit trail, not from the page. Ward 5
and a nurse without a ward try to see or change anything, and one pass is tried on the others.
"""

import collections
import random

from app.models.audit_log import AuditLog
from app.models.handoff import Handoff
from audit.repro.common import ok, shift_ward, verdict
from tests import helpers

faults = []
rng = random.Random(20261225)
RANK = {"UNSTABLE": 0, "WATCHER": 1, "STABLE": 2, None: 3}


def expect(what, seen, wanted):
    print(f"{'ok   ' if seen == wanted else 'FAULT'} {what}" + ("" if seen == wanted else f": {seen}, not {wanted}"))
    if seen != wanted:
        faults.append(what)


with shift_ward(patients=20) as w:
    url = w.start(w.patients[:19])
    late, handoffs, plan = w.patients[19], {}, {}
    for number, patient in enumerate(w.patients[:19]):
        plan[patient] = (rng.choice(["STABLE", "WATCHER", "UNSTABLE"]), rng.randint(1, 9))
        handoffs[patient] = w.draft_of(url, patient)
        w.send(handoffs[patient], *plan[patient])

    def in_order(what):
        rows = {h.patient_id: h for h in w.db.query(Handoff).populate_existing()}
        def key(patient):
            row = rows[patient]
            severity = getattr(row.illness_severity, "value", row.illness_severity)
            return (RANK[severity], row.follow_up_deadline is None, row.follow_up_deadline or 0)
        for who in ("sender", "receiver"):
            shown = [h["patient_id"] for h in w.page(url, who)["items"]]
            expect(f"{what}: {who} sees all, sickest first, then by deadline",
                   [key(p) for p in shown], sorted(key(p) for p in shown))
    in_order("19 sent")

    # one pass is worth one patient
    order = [h["patient_id"] for h in w.page(url, "receiver")["items"]]
    first = order[0]
    passed = w.pass_check(handoffs[first])
    others = [w.accept(handoffs[p]) for p in order[1:]]
    expect("one pass accepts none of the other 18", {(r.status_code, r.json()["error"]) for r in others},
           {(409, "CHECK_REQUIRED")})
    expect("nor when its number is sent along", w.accept(handoffs[order[1]], check_id=passed["id"]).status_code, 422)
    ok(w.accept(handoffs[first]))
    everything = {"handoff_ids": [h.rsplit("/", 1)[1] for h in handoffs.values()], "all": True, "override": True,
                  "reason": "Emergency in the next bay"}
    tries = [("POST", f"{url}/{p}") for p in ("accept", "accept-all", "submit", "override", "checks")]
    tries += [("POST", f"/handoffs/{p}") for p in ("accept", "accept-all", "bulk", "submit")] + [("PATCH", url), ("PATCH", "/handoffs")]
    expect("no address accepts several at once",
           {w.call("receiver", m, a, everything).status_code for m, a in tries} <= {404, 405, 422}, True)
    expect("and nothing was accepted by trying", w.db.query(Handoff).filter(Handoff.status == "ACCEPTED").count(), 1)

    overridden, returned = order[3], order[8]
    w.override(handoffs[overridden])
    w.send_back(handoffs[returned])
    in_order("one override, one return")
    ok(w.call("sender", "POST", f"{url}/patients", {"patient_ids": [late]}))
    handoffs[late] = w.draft_of(url, late)
    in_order("a late draft")
    w.send(handoffs[late], "UNSTABLE", 1)
    in_order("the late one sent")

    # ward 5, and a nurse without a ward
    ids = [h.rsplit("/", 1)[1] for h in handoffs.values()]
    for who in ("stranger", "loose"):
        answers = [w.call(who, "GET", a) for a in (url, f"{url}/patients", f"/handoffs/{ids[0]}", f"/handoffs/{ids[0]}/items",
                                                   f"/handoffs/{ids[0]}/history", f"/patients/{w.patients[0]}", f"/checks/{passed['id']}")]
        expect(f"{who} is refused every address", {r.status_code for r in answers} <= {403, 404, 405}, True)
        lists = [w.call(who, "GET", a) for a in ("/handoffs", "/handoffs?sort=urgent&limit=100", "/handoffs?q=Synthetic", "/patients?q=Synthetic",
                                                 "/patients", "/me/tasks", "/shift-sessions", "/shift-sessions/candidates", "/me/missed-facts")]
        text = " ".join(r.text for r in lists)
        expect(f"{who} finds no patient of ward 4 in any list", [p for p in w.patients if p in text] + ["name"] * ("Synthetic Patient" in text), [])
        writes = [w.call(who, "POST", f"{url}/end", {}), w.call(who, "POST", f"{url}/patients", {"patient_ids": w.patients[:1]}),
                  w.call(who, "POST", f"{url}/take-out", {"handoff_id": ids[0]}), w.call(who, "POST", f"{handoffs[late]}/accept", {"override": True, "reason": "Emergency in the next bay"}),
                  w.call(who, "POST", "/handoffs", helpers.handoff_body(w.patients[0], w.ids["receiver"])),
                  w.call(who, "POST", "/shift-sessions", {"receiver_id": w.ids["receiver"], "patient_ids": w.patients[:1]})]
        expect(f"{who} changes nothing of ward 4", {r.status_code for r in writes} <= {403, 404, 422}, True)
    made = [w.call("loose", "POST", "/patients", {"mrn": "MRN-L1", "name": "Synthetic Loose"}).status_code]
    expect("without a ward a nurse creates no patient", made, [403])

    for patient in order[1:] + [late]:
        if patient not in (overridden, returned):
            w.take_over(handoffs[patient])
    page = ok(w.end(url))
    w.db.expire_all()
    rows = w.db.query(Handoff).all()
    names = {i: n for n, i in w.ids.items()}
    expect("20 handoffs, each with one responsible person", collections.Counter(names[h.responsible_id] for h in rows),
           collections.Counter(receiver=19, sender=1))
    counted = collections.Counter(getattr(a.action, "value", a.action) for a in w.db.query(AuditLog))
    expect("the trail has 18 passes, 18 acceptances, 1 override, 1 return",
           [counted[a] for a in ("CHECK_PASS", "ACCEPT", "ACCEPT_OVERRIDE", "RETURN")], [18, 18, 1, 1])
    expect("the end page says the same", {h["patient_id"]: h["responsible_name"] for h in page["items"]},
           {h.patient_id: names[h.responsible_id] for h in rows})
verdict(bool(faults))
