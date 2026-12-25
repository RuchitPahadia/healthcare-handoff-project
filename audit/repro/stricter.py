"""Amendments 6 and 7: the marking accepts nothing that the one before the audit refused, but
for two kinds that Amendment 7 names. Old and new are asked about every pair of a few hundred
names, and about 6,000 written names drawn from the lists in 28 forms. Since the third addition
to Amendment 7 a gate decides which names are asked by typing at all: how many it stops is
printed, and it may stop none that our lists, made-up handoffs or demo data hold. Last come the
429 cases of the reviewer who found the faults of Amendment 6 (second_look_cases.json). They
are not blind: the reviewer had seen the tests of Amendment 6.

usage: stricter [commit of the old rules, default 6579496] [-v: every pair newly refused]
                [-a: every name no longer asked]
"""

import json
import random
import re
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
for field, texts in universe["every pair"].items():
    asked = [t for t in texts if askable_name(field, t)]
    pairs = [(w, e) for w in asked for e in texts]
    for w, *entered in universe["drawn"][field] + universe["reviewer"][field]:
        if askable_name(field, w):
            asked.append(w)
            pairs += [(w, e) for e in entered]
    found[field] = {"asked": asked, "accepted": [p for p in pairs if same_name(field, *p)],
                    "no copy": [w for w in asked if not same_name(field, w, w)]}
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


def drawn() -> dict:
    """{field: [[written, typed, ...]]}: two listed names in one of these forms, and what might
    be typed for them."""
    from app.domain import check_pools as pools, known_names as names

    every = sorted({*names.KNOWN_MEDICINES, *names.DRUG_CLASSES, *names.BRANDS_ONLY, *pools.ALLERGENS,
                    *pools.TESTS, *names.LOOK_ALIKES, "normal saline", "half-normal saline", *(
                        name for groups in (names.OTHER_NAMES, names.ALLERGEN_OTHER_NAMES,
                                            names.TEST_OTHER_NAMES) for g in groups for name in g)})
    forms = ("{a}", "{a} ({b})", "{a} (with {b})", "{a} (plus {b})", "{a} (with {b} cover)",
             "{a} and {b}", "{a} ({b}) 5 mg", "Type A {a}", "{a} type A", "{a} B and A", "{a} (A)",
             "{a} 5/1.25", "{a} .125 mg", "{a} 2.5 mg", "{a} 10 mg/5 ml", "IV {a}", "{a} (oral)",
             "{a} 0.45%", "{a} + 5% dextrose", "{a} group A vaccine", "A {a} {b}", "{a} 0,125 mg",
             "{a} 5,000 units", "{a} tab.5 mg", "{a} (with codeine) ({b})", "{a} (with {b} and food)",
             "{a} (with codeine) from own supply", "1/2 {a}")
    rng, found = random.Random(7), {}
    for field in FIELDS:
        found[field] = []
        for _ in range(2000):
            a, b = rng.choice(every), rng.choice(every)
            w = rng.choice(forms).format(a=a, b=b)
            found[field].append([w, w, a, b, f"{a} {b}", f"{a} and {b}", a[:-1], f"{a}s", f"IV {a}",
                                 f"PO {a}", f"{a} 1.25 mg", f"{a} 25 mg", f"{a} 5 mg", f"{a} 125 mg",
                                 f"{a} 0,125 mg", f"{a} 5,000", f"{a} tab.5 mg",
                                 f"{a} 10 mg/ml", w.replace("A ", "", 1), "normal saline"])
    return found


def as_before(text: str) -> str:
    """What Amendment 7 says is newly right, in words that the rules before it could read:
    "5,000" is 5000, "(plus codeine)" is "(with codeine)", and "5/1.25" is 5 mg and 1.25 mg."""
    text = re.sub(r"\b([1-9][0-9]{0,2}),([0-9]{3})\b(?!,)", r"\1\2", text)
    text = re.sub(r"([(\[]\s*)plus\b", r"\1with", text, flags=re.I)
    return re.sub(r"\b([0-9.]+)/([0-9.]*\.[0-9]+)(?![0-9])", r"\1 mg \2 mg", text)


def ours() -> dict:
    """{field: names}: the lists, 3,000 made-up handoffs and the demo data, as they stand."""
    from app import seed
    from app.domain import check_pools as pools, known_names as names
    from experiments.receiver import typed as T

    groups = names.OTHER_NAMES
    found = {"MEDICATION": {*names.KNOWN_MEDICINES, *names.BRANDS_ONLY, *pools.DRUGS,
                            *(n for g in groups for n in g)},
             "ALLERGY": {*names.DRUG_CLASSES, *pools.ALLERGENS,
                         *(n for g in names.ALLERGEN_OTHER_NAMES for n in g)}}
    records = [r for i in range(3000) for r in T.case_of(T.LEARNING_SEED, i)["handoff"].get("facts", ())]
    for record in records:
        for key, field in (("drug", "MEDICATION"), ("substance", "ALLERGY")):
            if record["payload"].get(key):
                found[field].add(record["payload"][key])
    text = Path(seed.__file__).read_text(encoding="utf-8")
    for key, field in (("drug", "MEDICATION"), ("substance", "ALLERGY")):
        found[field] |= set(re.findall(rf'"{key}": "([^"]+)"', text))
    return {field: sorted(texts) for field, texts in found.items()}


def ask(folder: Path, questions: Path) -> dict:
    out = questions.with_name("answers.json")
    subprocess.run([sys.executable, "-c", ASK, str(questions), str(out)], cwd=folder, check=True)
    return json.loads(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    commit = next((a for a in sys.argv[1:] if not a.startswith("-")), "6579496")
    reviewer = json.loads((ROOT / "audit/repro/second_look_cases.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temporary:
        old_code = Path(temporary) / "old"
        archive = subprocess.run(["git", "archive", commit, "app"], cwd=ROOT, check=True,
                                 capture_output=True).stdout
        tarfile.open(fileobj=BytesIO(archive)).extractall(old_code, filter="data")
        questions = Path(temporary) / "names.json"
        questions.write_text(json.dumps({
            "every pair": universe(), "drawn": drawn(), "reviewer": {
                f: [[c["written"], c["written"], c["entered"]] for c in reviewer if c["field"] == f]
                for f in FIELDS}}), encoding="utf-8")
        old, new = ask(old_code, questions), ask(ROOT, questions)
        # a pair may be newly right if the old rules accepted it in the words of as_before
        more = {f: [p for p in new[f]["accepted"] if p not in old[f]["accepted"]] for f in FIELDS}
        questions.write_text(json.dumps({
            "every pair": {f: [] for f in FIELDS}, "reviewer": {f: [] for f in FIELDS},
            "drawn": {f: [[as_before(t) for t in p] for p in more[f]] for f in FIELDS}}),
            encoding="utf-8")
        reworded = ask(old_code, questions)
        foreseen = {f: {tuple(p) for p in more[f] if [as_before(t) for t in p]
                        in reworded[f]["accepted"]} for f in FIELDS}
        own = ours()
        questions.write_text(json.dumps({
            "every pair": {f: [] for f in FIELDS}, "reviewer": {f: [] for f in FIELDS},
            "drawn": {f: [[n, n] for n in own.get(f, ())] for f in FIELDS}}), encoding="utf-8")
        own_old, own_new = ask(old_code, questions), ask(ROOT, questions)
    fault = False
    for field in FIELDS:
        was, now = ({tuple(p) for p in found[field]["accepted"]} for found in (old, new))
        new_ones = now - was - foreseen[field]
        # as app/domain/receiver_check.py does: "Naproxen (macrolide)" is not asked by typing
        asks = [set(found[field]["asked"]) - set(found[field]["no copy"]) for found in (old, new)]
        lost, others = asks[0] - asks[1], asks[1] - asks[0]
        kept = [set(found[field]["asked"]) - set(found[field]["no copy"]) for found in (own_old, own_new)]
        print(f"{field}: {len(asks[0])} names could be asked, now {len(lost)} fewer and {len(others)} "
              f"others; before {len(was)} pairs accepted, now {len(now)}; newly refused "
              f"{len(was - now)}, newly accepted {len(now - was)}, of them not foreseen {len(new_ones)}")
        print(f"  of the {len(kept[0])} names in our own lists and data that could be asked, "
              f"lost: {sorted(kept[0] - kept[1])}")
        for pair in sorted(new_ones)[:20]:
            print("  newly ACCEPTED", pair)
        if "-a" in sys.argv:
            for name in sorted(lost):
                print("  no longer asked", name)
        if "-v" in sys.argv:
            for pair in sorted(was - now):
                print("  newly refused", pair)
        fault |= bool(new_ones or kept[0] - kept[1] or others)
    for name, found in (("before", old), ("now", new)):
        marked = [(c, c["written"] in found[c["field"]]["asked"],
                   [c["written"], c["entered"]] in found[c["field"]]["accepted"]) for c in reviewer]
        asked = [(c, accepted) for c, can_be_asked, accepted in marked if can_be_asked]
        print(f"the reviewer's cases, {name}: "
              f"{sum(a for c, a in asked if not c['right'])} of {sum(not c['right'] for c, _ in asked)} "
              f"wrong answers accepted, {sum(not a for c, a in asked if c['right'])} of "
              f"{sum(c['right'] for c, _ in asked)} right ones refused")
        if name == "now" and "-c" in sys.argv:
            for c, accepted in asked:
                if accepted != c["right"]:
                    print("  accepted" if accepted else "  refused ", c["field"], c["written"], "|", c["entered"])
    print("FAULT" if fault else "OK")
