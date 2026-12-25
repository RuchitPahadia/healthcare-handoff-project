"""E4: the four versions on the records that somebody else wrote (Amendment 4).

    python -m experiments.outside.score --out experiments/results     # both halves
    python -m experiments.outside.score --dev --out <scratch folder>  # development half only

It runs only when the conversion rules are those of commit 3c543ce and nothing under
experiments/outside or app/domain is uncommitted. The files hold ids, counts, codes and
headings, never a word of a record.
"""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path
from random import Random

from experiments.benchmark import gates
from experiments.benchmark.matching import canonical
from experiments.outside import convert, records
from experiments.outside.plant import ERRORS, Donor, plant
from experiments.stats import ROOT, git, meta, rate, show

SEED = 20261227
FROZEN = "3c543ce"  # the conversion rules as they were approved
FROZEN_FILES = tuple(f"experiments/outside/{name}.py" for name in ("convert", "rules", "records"))
MUST_BE_COMMITTED = ("experiments/outside", "app/domain")
MAIN_SHARE = (26, 51)  # of the held-out records, one error is planted in this many
HELD_OUT, DEVELOPMENT = "held-out", "development"
VERSIONS = ("no_gate", "original", "present", "present_and_check")
NAMES = {"no_gate": "1 no gate", "original": "2 original seven rules",
         "present": "3 present rules", "present_and_check": "4 present rules + receiver check"}

# The right kind of finding for each error. The place is the one the planting names, compared
# as experiments/benchmark/matching.py does. Empty: neither gate has a rule that says this, so
# the error cannot be found, by construction.
RIGHT = {
    "summary gone": {"EMPTY_SUMMARY", "SUMMARY"},
    "receiver is the sender": set(),
    "receiver switched off": {"RECEIVER_INACTIVE"},
    "task to the sender": set(),
    "task due in the past": {"TASK_DUE_PAST"},
    "task says nothing": {"VAGUE_WORDING", "VAGUE"},
    "start and stop": {"START_AND_STOP"},
    "dose ten times too high": set(),
    "medicine swapped": {"DRUG_ALLERGY"},
    "other patient's summary": set(),
    # as for a missing list entry in E1: "there are no tasks" counts, when it was the only one
    "task gone": {"NO_TASKS", "NO_ITEMS"},
}
# Findings about something missing: on an unaltered record they are neither right nor wrong.
# Not here, so false alarms: the two notes without an entry, vague wording, items still open.
MISSING = frozenset((
    # the present rules
    "NO_SEVERITY", "EMPTY_SUMMARY", "ALLERGY_UNKNOWN", "ALLERGY_NOT_LISTED", "NO_DEADLINE",
    "MEDICATION_INCOMPLETE", "DOSE_MISSING", "LAB_NO_DUE_DATE", "MEDICATION_NO_REASON",
    "PRN_NO_INDICATION", "NO_TASKS", "NO_CONTINGENCY", "STABLE_NO_CONTINGENCY",
    # the original rules
    "SUMMARY", "DEADLINE", "RATIONALE", "LAB_DUE", "NO_ITEMS", "FOLLOW_UP_UNASSIGNED",
    "CRITICAL_UNOWNED"))


class NotFrozen(RuntimeError):
    """The rules are not the approved ones, or something is uncommitted."""


def guard(root: Path = ROOT, frozen: str = FROZEN) -> None:
    def run(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)

    changed = run("diff", "--quiet", frozen, "--", *FROZEN_FILES)
    if changed.returncode:
        raise NotFrozen(f"the conversion rules differ from commit {frozen}; nothing was run")
    status = run("status", "--porcelain", "--", *MUST_BE_COMMITTED)
    if status.returncode or status.stdout.strip():
        raise NotFrozen("uncommitted changes under " + " or ".join(MUST_BE_COMMITTED)
                        + "; nothing was run")


def missing_data() -> list:
    """The halves whose folder is not there. Looks at no file."""
    return [half for half in (HELD_OUT, DEVELOPMENT)
            if not (convert.data_folder() / half).is_dir()]


def load(half: str) -> list:
    """Each record of a half, by number: its case, account and medicines."""
    files = (convert.data_folder() / half).glob("*.labels.txt")
    loaded = []
    for number, path in sorted((int(f.name.split(".")[0]), f) for f in files):
        record = convert.filled(number, records.read(path))
        medicines = [text for piece, text in zip(record.pieces, record.texts)
                     if piece.heading == convert.MEDICINE and text]
        loaded.append({"case": record.case(), "account": record.account(),
                       "medicines": medicines})
    if not loaded:
        raise FileNotFoundError(f"no records in the {half} folder")
    return loaded


# ------------------------------------------------------------- matching

def said(findings: list) -> set:
    return {(f["code"], canonical(f["field"])) for f in findings}


def found(error: str, planted: dict, findings: list, unaltered: list) -> bool:
    """A finding of the right kind at the right place that the unaltered record did not have."""
    before = said(unaltered)
    places = {canonical(field) for field in planted["fields"]}
    return any(code in RIGHT[error] and field in places and (code, field) not in before
               for code, field in said(findings))


def asks(case: dict, place: dict) -> bool:
    """Whether the receiver check asks about one of the faulty entries. Not a find."""
    return bool(set(place["entries"]) & gates.asked_refs(gates.blind(case), SEED))


def false_alarms(findings: list) -> list:
    return [f for f in findings if f["code"] not in MISSING]


# ------------------------------------------------------------- scoring one half

def run_gates(case: dict, arms: dict) -> dict:
    findings = {name: gate(gates.blind(case)) for name, gate in arms.items()}
    findings["present_and_check"] = findings["present"]  # a check raises no finding
    return findings


def unaltered_summary(rows: list) -> dict:
    """What one version says about the records as they are. rows: the findings of each."""
    codes = Counter(code for findings in rows for code in {f["code"] for f in findings})
    return {
        "records": len(rows),
        "with a finding": sum(bool(r) for r in rows),
        "with a block": sum(any(f["level"] == "BLOCK" for f in r) for r in rows),
        "with a false alarm": sum(bool(false_alarms(r)) for r in rows),
        "codes": dict(sorted(codes.items()))}


def main_measure(half: list, base: list, planted: list, arms: dict) -> dict:
    """One error in 26 of every 51 records; the others show the false alarms."""
    size = round(len(half) * MAIN_SHARE[0] / MAIN_SHARE[1])
    rng = Random(SEED)
    chosen = rng.sample(range(len(half)), size)
    drawn, hits, asked = [], Counter(), []
    for index in chosen:
        error = rng.choice([e for e in ERRORS if planted[index][e]])
        case, place = planted[index][error]
        findings = run_gates(case, arms)
        by_version = {v: found(error, place, findings[v], base[index][v]) for v in VERSIONS}
        hits.update(v for v in VERSIONS if by_version[v])
        if place["entries"]:
            asked.append(asks(case, place))
        drawn.append({"case": half[index]["case"]["case_id"], "error": error, **place,
                      "found": [v for v in VERSIONS if by_version[v]]})
    others = [i for i in range(len(half)) if i not in chosen]
    versions = {}
    for v in VERSIONS:
        alarms = [false_alarms(base[i][v]) for i in others]
        blocked = [any(f["level"] == "BLOCK" for f in a) for a in alarms]
        codes = Counter(code for a in alarms for code in {f["code"] for f in a})
        versions[v] = {
            "found": rate(hits[v], size),
            "false_alarms": rate(sum(map(bool, alarms)), len(others)),
            "false_by_block": rate(sum(blocked), len(others)),
            "false_by_warnings_only": rate(
                sum(bool(a) and not b for a, b in zip(alarms, blocked)), len(others)),
            "false_alarm_codes": dict(sorted(codes.items()))}
    return {"planted_in": size, "left_unaltered": len(others), "versions": versions,
            "drawn": drawn,
            "check_asks": rate(sum(asked), len(asked))}


def by_kind(half: list, base: list, planted: list, arms: dict) -> dict:
    """Every error once in every record that allows it."""
    table = {}
    for error, (_, expected) in ERRORS.items():
        hits, asked, askable, allowed = Counter(), 0, 0, 0
        notes = Counter()
        for index in range(len(half)):
            if not planted[index][error]:
                continue
            case, place = planted[index][error]
            allowed += 1
            findings = run_gates(case, arms)
            hits.update(v for v in VERSIONS
                        if found(error, place, findings[v], base[index][v]))
            if "place" in place:
                notes[f"in the {place['place']}"] += 1
            if place.get("only_task"):
                notes["it was the only task"] += 1
            # a check can only ask about an entry that is there
            if place["entries"]:
                askable += 1
                asked += asks(case, place)
        table[error] = {
            "expected": expected, "codes_that_count": sorted(RIGHT[error]), "allowed": allowed,
            "found": {v: rate(hits[v], allowed) for v in VERSIONS},
            "check_asks": rate(asked, askable), "notes": dict(notes)}
    return table


def score_half(half: list, arms: dict) -> dict:
    everyone = [Donor(r["case"], r["medicines"]) for r in half]
    base = [run_gates(r["case"], arms) for r in half]
    planted = []
    for index, record in enumerate(half):
        case_id = record["case"]["case_id"]
        donors = everyone[:index] + everyone[index + 1:]
        planted.append({error: plant(error, record["case"], record["medicines"], donors,
                                     Random(f"{SEED}:{error}:{case_id}"))
                        for error in ERRORS})
    account = convert.totals([(r["case"], r["account"]) for r in half])
    return {
        "records": len(half),
        "cases": [r["case"]["case_id"] for r in half],
        "main": main_measure(half, base, planted, arms),
        "by_kind": by_kind(half, base, planted, arms),
        "unaltered": {v: unaltered_summary([b[v] for b in base]) for v in VERSIONS},
        # asked_refs gives an empty set when no check can be built
        "no_check_can_be_built": sum(not gates.asked_refs(gates.blind(r["case"]), SEED)
                                     for r in half),
        "account": {heading: dict(row) for heading, row in account.items()}}


def report(dev: bool = False) -> dict:
    guard()
    halves = [DEVELOPMENT] if dev else [HELD_OUT, DEVELOPMENT]
    loaded = {half: load(half) for half in halves}
    with gates.OriginalGate() as original:
        arms = {"no_gate": gates.no_gate, "original": original, "present": gates.present_gate}
        scored = {half: score_half(loaded[half], arms) for half in halves}
    return {"meta": meta(SEED), "rules_frozen_at": git("rev-parse", FROZEN),
            "gate_commit": git("log", "-1", "--format=%H", "--", gates.GATE_FILE),
            "original_commit": gates.ORIGINAL_COMMIT, "development_only": dev,
            "halves": scored}


# ------------------------------------------------------------- the report in words

CAVEATS = """**What this test cannot cover.** The records have no heading for severity or \
contingency plans, and next to nothing for allergies, doses or a time for the next review. It \
says nothing about the rules for those fields. What a record does not say stays empty and is \
not filled in, so the gates stop unaltered records for what is missing. That is reported on \
its own, and is counted neither as a right nor as a wrong alarm.

**Set 3 is not in the archive.** The archive describes it but does not hold it. The final \
figures are therefore from the held-out half of Set 1, not from a separate set. Both halves \
have the same authors and style.

The records are synthetic. These figures say nothing about real handovers or patients. No \
difference between two versions is called significant."""


def table(header: list, rows: list) -> list:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows] + [""]


def half_markdown(half: dict) -> list:
    main_, kinds = half["main"], half["by_kind"]
    lines = [f"Records: {half['records']}. One error planted in {main_['planted_in']}; "
             f"{main_['left_unaltered']} left as they were.", "", "#### Main", ""]
    lines += table(
        ["version", "errors found", "false alarms", "of these by a block", "by warnings only"],
        [[NAMES[v], show(r["found"]), show(r["false_alarms"]), show(r["false_by_block"]),
          show(r["false_by_warnings_only"])] for v, r in main_["versions"].items()])
    lines += ["A false alarm is a record with a finding that is not about something missing. "
              "Version 4 has the findings of version 3 by design.", "",
              "Among the drawn errors that are in an entry, the check of version 4 asks about "
              f"the faulty entry: {show(main_['check_asks'])}. That is not a find.", ""]
    codes = sorted({c for r in main_["versions"].values() for c in r["false_alarm_codes"]})
    lines += table(["false alarm code (records)", *(NAMES[v] for v in VERSIONS)],
                   [[c, *(main_["versions"][v]["false_alarm_codes"].get(c, 0)
                          for v in VERSIONS)] for c in codes])
    lines += ["The errors drawn for the main figure: " + ", ".join(
        f"{e} {n}" for e, n in sorted(Counter(d["error"] for d in main_["drawn"]).items()))
        + ".", "", "#### By kind of error", ""]
    lines += table(
        ["error", "protocol expects", "codes that count", "records that allow it",
         "original rules found", "present rules found", "check asks about the faulty entry"],
        [[error, k["expected"], ", ".join(k["codes_that_count"]) or "none: no rule exists",
          k["allowed"], show(k["found"]["original"]), show(k["found"]["present"]),
          show(k["check_asks"])] for error, k in kinds.items()])
    lines += ["The records repeat across kinds, so the kinds are not added up. A check that "
              "asks about the entry has not found the error. \"-\" means that there is no "
              "entry to ask about.", ""]
    lines += [f"- {error}: " + ", ".join(f"{n} {what}" for what, n in k["notes"].items())
              for error, k in kinds.items() if k["notes"]] + [""]

    lines += ["#### The records as they are, with nothing planted", ""]
    unaltered = half["unaltered"]
    shown = ("original", "present")
    rows = [[key, *(f"{unaltered[v][key]}/{unaltered[v]['records']}" for v in shown)]
            for key in ("with a finding", "with a block", "with a false alarm")]
    codes = sorted({c for v in shown for c in unaltered[v]["codes"]},
                   key=lambda c: (c not in MISSING, c))
    rows += [[f"{c} ({'missing' if c in MISSING else 'false alarm'})",
              *(f"{unaltered[v]['codes'].get(c, 0)}/{unaltered[v]['records']}" for v in shown)]
             for c in codes]
    lines += table(["records", *(NAMES[v] for v in shown)], rows)
    lines += [f"Records for which no receiver check can be built: "
              f"{half['no_check_can_be_built']}.", "", "#### What the conversion kept", ""]
    account = half["account"]
    total = Counter()
    for row in account.values():
        total.update(row)
    lines += table(
        ["heading", "pieces found", "own field", "free text", "did not fit"],
        [[heading, row["found"], row["field"], row["free"], row["lost"]]
         for heading, row in [*account.items(), ("all", total)]])
    lines += [f"- did not fit, {key[8:]}: {n}" for key, n in total.items()
              if key.startswith("reason: ")]
    return lines + [""]


def markdown(data: dict) -> str:
    lines = ["## E4. Records that somebody else wrote", "", CAVEATS, "",
             f"Conversion rules frozen at {data['rules_frozen_at'][:7]}, present rules at "
             f"{data['gate_commit'][:7]}, original rules at {data['original_commit']}. "
             "Intervals are 95% Wilson.", "",
             "Receiver is the sender, task to the sender and a task called \"Follow up\": the "
             "protocol expects a rule for these three. Neither gate has a rule for the first "
             "two, and neither gate's list of vague phrases contains \"Follow up\". All three "
             "are therefore missed by construction. The app itself refuses a handoff sent to "
             "its own sender (app/policy.py), which is not a gate and is not counted.", ""]
    for name, half in data["halves"].items():
        title = ("Held-out half of Set 1: the final figures" if name == HELD_OUT else
                 "DEVELOPMENT HALF: the rules were written on it. Not a final figure")
        lines += [f"### {title}", "", *half_markdown(half)]
    return "\n".join(lines)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dev", action="store_true", help="the development half only")
    args = parser.parse_args(argv)
    try:
        data = report(args.dev)
        text = markdown(data)
    except NotFrozen:
        raise
    except Exception as error:
        if args.dev:
            raise
        # a message may quote a record, and run_all stores what is printed
        raise SystemExit(f"outside: {type(error).__name__} while scoring; "
                         "the message is withheld") from None
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "outside.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    (args.out / "outside.md").write_text(text, encoding="utf-8")
    print(f"E4: {', '.join(data['halves'])} -> {args.out / 'outside.json'}")


if __name__ == "__main__":
    main()
