"""How many typed answers do the marking rules get wrong? (Amendment 2)

    python -m experiments.receiver.marking --out experiments/results

Every case of tests/check/answer_cases.json is run through app/domain/answers.py. The cases
were labelled by what a clinician would call the answer, not by the rules. A case whose
written name or dose cannot be asked by typing is counted apart: it is neither refused nor
accepted, because the check would ask for something else.
"""

import argparse
import json
from pathlib import Path

from app.domain import answers
from experiments.stats import MASTER_SEED, ROOT, meta, rate, show

CASES = ROOT / "tests" / "check" / "answer_cases.json"


def outcome(case: dict) -> str:
    """"accepted", "refused" or "not_askable"."""
    field, written, entered = case["field"], case["written"], case["entered"]
    if field == "DOSE":
        if not answers.askable_dose(written):
            return "not_askable"
        right = answers.same_dose(written, entered["amount"], entered["unit"])
    else:
        if not answers.askable_name(field, written):
            return "not_askable"
        right = answers.same_name(field, written, entered)
    return "accepted" if right else "refused"


def count(results: list) -> dict:
    """Right answers refused and wrong answers accepted, among (case, outcome) pairs."""
    report = {"cases": len(results)}
    for label, right, bad, key in (("right", True, "refused", "right_refused"),
                                   ("wrong", False, "accepted", "wrong_accepted")):
        here = [(c, o) for c, o in results if c["right"] is right]
        asked = [(c, o) for c, o in here if o != "not_askable"]
        ids = [c["id"] for c, o in asked if o == bad]
        report[label] = {
            "total": len(here), "askable": len(asked), key: rate(len(ids), len(asked)),
            "ids": ids, "not_askable_ids": [c["id"] for c, o in here if o == "not_askable"]}
    return report


def marking(cases: list = None) -> dict:
    if cases is None:
        cases = json.loads(CASES.read_text(encoding="utf-8"))
    results = [(case, outcome(case)) for case in cases]
    groups = dict.fromkeys(case["group"] for case in cases)
    return {"meta": meta(MASTER_SEED), "total": count(results),
            "groups": {g: count([r for r in results if r[0]["group"] == g]) for g in groups}}


def markdown(report: dict) -> str:
    total = report["total"]
    lines = ["## Marking of typed answers", "",
             f"{total['cases']} hand-written cases, no people involved. Each was labelled by what "
             "a clinician would call the answer. They are not a sample of what people type, so "
             "the shares describe these cases only. Shares are over the askable cases, with "
             "their 95% Wilson interval.", "",
             "| group | right answers refused | wrong answers accepted | not askable |",
             "|---|---|---|---|"]
    for name, part in list(report["groups"].items()) + [("all", total)]:
        apart = len(part["right"]["not_askable_ids"]) + len(part["wrong"]["not_askable_ids"])
        lines.append(f"| {name} | {show(part['right']['right_refused'])} | "
                     f"{show(part['wrong']['wrong_accepted'])} | {apart} |")
    lines.append("")
    for title, label, key in (("Right answers refused", "right", "ids"),
                              ("Wrong answers accepted", "wrong", "ids"),
                              ("Right answers not askable", "right", "not_askable_ids"),
                              ("Wrong answers not askable", "wrong", "not_askable_ids")):
        lines.append(f"- {title}: {', '.join(total[label][key]) or 'none'}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", default="marking")
    args = parser.parse_args(argv)
    report = marking()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.name}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (args.out / f"{args.name}.md").write_text(markdown(report), encoding="utf-8")
    print(f"{args.name}: {report['total']['cases']} cases -> {args.out / args.name}.json")


if __name__ == "__main__":
    main()
