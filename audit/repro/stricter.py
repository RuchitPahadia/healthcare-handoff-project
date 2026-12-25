"""Amendment 6: the new marking accepts nothing that the old one refused, and the check can
ask for the same names as before. Old and new are asked about every pair of a few hundred names.

usage: stricter [commit of the old rules, default 6579496]
"""

import json
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ("MEDICATION", "ALLERGY", "TEST")
ASK = """
import json, sys
from app.domain.answers import askable_name, same_name
universe = json.load(open(sys.argv[1], encoding="utf-8"))
found = {}
for field, texts in universe.items():
    asked = [t for t in texts if askable_name(field, t)]
    found[field] = {"asked": asked,
                    "accepted": [[w, e] for w in asked for e in texts if same_name(field, w, e)]}
json.dump(found, open(sys.argv[2], "w", encoding="utf-8"))
"""


def universe() -> dict:
    """{field: names}: the lists of both sets of cases, my own wrong pairs, every name of the
    made-up handoffs, the pools, and a few names with every strength, route and bracket."""
    from app.domain import check_pools as pools, known_names as names
    from audit.repro.marking import RIGHT, WRONG
    from experiments.receiver import typed as T

    found = {field: set() for field in FIELDS}
    blind = {"drug": "MEDICATION", "substance": "ALLERGY", "title": "TEST"}
    for path in ("tests/check/answer_cases.json", "audit/repro/blind_cases.json"):
        for case in json.loads((ROOT / path).read_text(encoding="utf-8")):
            field = blind.get(case["field"], case["field"])
            if field in found:
                found[field] |= {case["written"], case["entered"]}
    for row in WRONG:
        found[row[1]] |= {row[2], row[3]}
    for field, written, typed in RIGHT:
        found[field] |= {written, typed}
    for i in range(300):
        for record in T.case_of(T.LEARNING_SEED, i)["handoff"].get("facts", ()):
            payload = record["payload"]
            found[record["kind"] if record["kind"] in found else "MEDICATION"] |= {
                payload[k] for k in ("drug", "substance") if payload.get(k)}
    found["TEST"] |= {*pools.TESTS, *names.LOOK_ALIKES}
    found["ALLERGY"] |= {*pools.ALLERGENS, *names.LOOK_ALIKES}
    around = ("{}", "{} 10 mg", "{} 10 mg/5 ml", "{} 10 mg/ml", "{} 10 ml", "{} 10 units",
              "{} 0.125", "{} 125 micrograms", "{} 1 g", "{} 1000", "{} 30/500", "{} 0.9%",
              "{} 3%", "{} 1:1000", "{} 1 in 10,000", "{} 5 units/hour", "{} 5 units/h",
              "IV {}", "PO {}", "{} (oral)", "{} (with codeine)", "{} (with food)", "{} with codeine",
              "{} (codeine)", "{} MR", "{} (Tazocin)")
    found["MEDICATION"] |= {form.format(name) for form, name in product(around, (
        "paracetamol", "normal saline", "sodium chloride", "saline", "adrenaline", "piperacillin",
        "tazobactam", "codeine"))}
    return {field: sorted(texts) for field, texts in found.items()}


def ask(folder: Path, questions: Path) -> dict:
    out = questions.with_name("answers.json")
    subprocess.run([sys.executable, "-c", ASK, str(questions), str(out)], cwd=folder, check=True)
    return json.loads(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    commit = sys.argv[1] if len(sys.argv) > 1 else "6579496"
    with tempfile.TemporaryDirectory() as temporary:
        old_code = Path(temporary) / "old"
        archive = subprocess.run(["git", "archive", commit, "app"], cwd=ROOT, check=True,
                                 capture_output=True).stdout
        tarfile.open(fileobj=BytesIO(archive)).extractall(old_code, filter="data")
        questions = Path(temporary) / "names.json"
        questions.write_text(json.dumps(universe()), encoding="utf-8")
        old, new = ask(old_code, questions), ask(ROOT, questions)
    fault = False
    for field in FIELDS:
        was, now = ({tuple(p) for p in found[field]["accepted"]} for found in (old, new))
        print(f"{field}: {len(old[field]['asked'])} names can be asked, before {len(was)} pairs "
              f"accepted, now {len(now)}; newly accepted {len(now - was)}, "
              f"newly refused {len(was - now)}, asked the same: {old[field]['asked'] == new[field]['asked']}")
        for pair in sorted(now - was)[:20]:
            print("  newly ACCEPTED", pair)
        if "-v" in sys.argv:
            for pair in sorted(was - now):
                print("  newly refused", pair)
        fault |= bool(now - was) or old[field]["asked"] != new[field]["asked"]
    print("FAULT" if fault else "OK")
