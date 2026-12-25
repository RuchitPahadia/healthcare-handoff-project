"""Two questions about the gate and its published numbers.

1. A change from an IV to an oral drug, written as STOP and START: may it be sent?
2. How many of the 282 catches of the registered gate also fire on the same handoff without
   the planted fault, and how often does a clean handoff of the benchmark name a drug twice?
"""

import json

from audit.repro.common import ok, verdict, ward
from experiments.benchmark import gates
from experiments.benchmark.classes import NOT_REPRESENTABLE, TARGETED_BY
from experiments.benchmark.generator import build_pairs
from experiments.benchmark.matching import matches


def change(drug, action, route, dose):
    return {"kind": "MEDICATION", "payload": {"drug": drug, "action": action, "route": route, "dose": dose,
                                              "frequency": "q12h", "reason": "Can take tablets again"}}


with ward() as w:
    url = w.create(allergy_status="NONE_KNOWN", facts=[
        change("Metronidazole", "STOP", "IV", "500 mg"), change("Metronidazole", "START", "PO", "400 mg"),
        {"kind": "CONTINGENCY", "payload": {"condition": "Temperature above 38.5 C", "action": "Take blood cultures"}}])
    found = ok(w.call("sender", "POST", f"{url}/readiness-check"))
    blocks = [f["code"] for f in found["blocks"]] if "blocks" in found else found
    print("stop metronidazole IV, start metronidazole PO:", blocks, "- sending:",
          w.call("sender", "POST", f"{url}/submit", {}).status_code)

pairs = build_pairs(20261224, 200, 600)
hits, also, kinds = 0, 0, {"representable": [0, 0], "no rule written": [0, 0]}
for case, parent, _ in pairs:
    if parent is None:
        continue
    caught = [f for f in gates.registered_gate(gates.blind(case)) if matches(f, case)]
    if not caught:
        continue
    before = {(f["code"], f["field"]) for f in gates.registered_gate(gates.blind(parent))}
    same = all((f["code"], f["field"]) in before for f in caught)
    hits, also = hits + 1, also + same
    variant = case["label"]["variant"]
    for name, belongs in (("representable", variant not in NOT_REPRESENTABLE), ("no rule written", variant not in TARGETED_BY)):
        kinds[name][0] += belongs
        kinds[name][1] += belongs and same
published = json.load(open("experiments/results/e1.json", encoding="utf-8"))["arms"]["new_gate"]["recall"]["all"]["caught"]["k"]
print(f"registered gate: {hits} caught (published {published}); {also} of them say the same without the fault; {kinds}")
twice = sum(len({f['payload']['drug'] for f in m}) < len(m) for m in (
    [f for f in case["handoff"]["facts"] if f["kind"] == "MEDICATION"] for case, parent, _ in pairs if parent is None))
print("clean handoffs that name a drug twice:", twice, "of 600")
verdict(bool(blocks) or also > 0)
