"""Passing without opening the handoff, before and after the lists stopped showing its content.

Registered in docs/EVALUATION.md, Amendments 5 and 6.

    python -m experiments.receiver.unopened --out experiments/results [--keep FOLDER --minutes 9]

Both sides are played on the same code and the same handoffs, because only the lists changed
and not the check. Attackers 1 to 6 are played by typed.py as it is; 6b, 7, 7b and 7c are added
here. "Before" is the best of 1 to 4, 6 and 7, and "after" the best of 1 to 4, 6b, 7b and 7c.
"""

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from types import SimpleNamespace
from unittest import mock

from app.domain import receiver_check as rc
from app.services import check_service, views
from experiments.receiver import e3, further as F, typed as T
from experiments.receiver.unread import CONTENTS, PRIORITIES, App
from experiments.stats import MASTER_SEED, meta, rate, show

NAME = "unopened"
WEIGHED_CASES = 1500  # attacker 7 goes through all of its learning cases for every question
THRESHOLD = 0.6
PARAMS = {"evidence": 5.0, "options": 1.0, "summary": 14.0, "titles": 1.5}
WITH_DEADLINE = {**PARAMS, "deadline": 4.0}
ADDED = {
    "lists_new": "6b. Attacker 6 with the new lists: severity, deadline and sender",
    "post": "7. Stronger list reader, with the old lists: weighs every learning case by all it has seen",
    "post_new": "7b. Attacker 7 with the new lists",
    "post_due": "7c. Attacker 7b, and a learning case counts for less the further its deadline "
                "is from the one shown",
}
ATTACKERS = {**T.ATTACKERS, **ADDED}
ANYWAY = ("random", "commonest", "best", "restart")  # these read no list
SIDES = {"before": (*ANYWAY, "lists", "post"), "after": (*ANYWAY, "lists_new", "post_new", "post_due")}
MEASURES = {"single": ADDED, "all": ("lists_new",)}  # what is played here


# What an attacker who sees the severity takes the priority to be. It is what the test handoffs
# have, not what the learning cases have: see the addition to amendment 5.
PRIORITY_OF = {rc.SEVERITY_LABELS[s]: rc.PRIORITY_LABELS[p] for s, p in PRIORITIES.items()}


def new_lists(world: SimpleNamespace) -> SimpleNamespace:
    """What the lists show of a handoff that is not opened: no summary, priority or task."""
    shown = []
    for record in world.lists:
        if record["kind"] == "ILLNESS":
            shown.append({k: v for k, v in record.items() if k != "priority"})
        elif record["kind"] == "DEADLINE":
            shown.append(record)
    severity = next(r["severity"] for r in shown if r["kind"] == "ILLNESS")
    due = T.read_time(next(r["due"] for r in shown if r["kind"] == "DEADLINE"))
    guess = [{"kind": "ILLNESS", "priority": PRIORITY_OF[severity]}]
    return SimpleNamespace(**{
        **vars(world), "lists": shown, "hunch": guess, "guess": guess,
        "seen_in_lists": SimpleNamespace(
            summary=frozenset(), titles=[], severity=world.seen_in_lists.severity,
            minutes=(due - world.now).total_seconds() / 60)})


def cell(job: tuple, steps: Path = None, until: float = float("inf")) -> dict:
    """6b, 7, 7b and 7c on one kind of handoff and one severity: {attacker: {measure: rate}}."""
    seed, learning, single, everything, content, severity = job
    done = json.loads(steps.read_text(encoding="utf-8")) if steps and steps.exists() else {}
    weighed = learning[0], min(WEIGHED_CASES, learning[1])
    learned, few = T.Learned(*learning), T.Learned(*weighed)
    cases = F.Cases(weighed[1], weighed[0])
    app = App(seed)
    ids = [app.handoff(severity, content, i) for i in range(max(single, everything))]
    names = views.labels(app.db)
    olds = []
    for i in range(len(ids)):
        case = T.case_of(seed, i)
        world = T.world_of(case, content, severity, learned, names, names[app.sender])
        world.seen_in_lists = SimpleNamespace(
            summary=T.words(case["handoff"]["summary"]), severity=severity,
            titles=[r["title"] for r in world.lists if r["kind"] == "TEST"])
        olds.append(world)
    news = [new_lists(world) for world in olds]
    specs = {"post": F.spec_of("postL", "single", THRESHOLD, PARAMS),
             "post_new": F.spec_of("postL", "single", THRESHOLD, PARAMS),
             "post_due": F.spec_of("postL", "single", THRESHOLD, WITH_DEADLINE)}

    def option_rng(handoff_id):
        return lambda ref, field: Random(f"{seed}:options:{handoff_id}:{ref}:{field}")

    def passes(attacker: str, measure: str, i: int) -> bool:
        rng = Random(f"{seed}:{attacker[:4]}:{measure}:{severity}:{content}:{i}")
        world = (olds if attacker == "post" else news)[i]
        if attacker == "lists_new":
            return T.attack(app, ids[i], world, learned, "lists", measure, rng)
        return F.attack(app, ids[i], world, few, cases, specs[attacker], rng)

    with mock.patch.object(check_service, "_option_rng", option_rng), \
            mock.patch.object(views, "labels", lambda db: names), e3.cached_text():
        for measure, attackers in MEASURES.items():
            n = everything if measure == "all" else single
            for attacker in attackers:
                step = f"{attacker} {measure}"
                if step in done:
                    continue
                if time.time() > until:
                    raise T.OutOfTime(f"{content} {severity}: {len(done)} steps kept")
                won = 0
                for i in range(n):
                    # the same questions for all
                    draws = Random(f"{seed}:unopened:{measure}:{severity}:{content}:{i}")
                    fake = SimpleNamespace(SystemRandom=lambda: draws,
                                           token_hex=lambda size: draws.randbytes(size).hex())
                    with mock.patch.object(check_service, "secrets", fake):
                        won += passes(attacker, measure, i)
                done[step] = rate(won, n)
                app.forget_checks()
                if steps:
                    T.save(steps, done)
    result = {}
    for step, found in done.items():
        attacker, measure = step.split()
        result.setdefault(attacker, {})[measure] = found
    return result


def whole_cell(job: tuple, folder: str = "", until: float = float("inf")) -> dict:
    """All attackers on one cell. With ``folder``, a run that was stopped goes on from there."""
    if not folder:
        row, added = T.cell(job), cell(job)
    else:
        row = T.kept(folder, until, job)
        name = f"unopened {job[0]} {job[2]} {job[3]} {job[4]} {job[5]}".replace(" ", "-")
        added = cell(job, Path(folder) / f"{name}.steps", until)
    row["attackers"].update(added)
    for side, attackers in SIDES.items():
        row[side] = max(attackers, key=lambda a: row["attackers"][a]["single"]["rate"])
    return row


def play(jobs: list, processes: int, keep: str = "", until: float = float("inf")) -> list:
    if processes == 1:
        return [whole_cell(job, keep, until) for job in jobs]
    with ProcessPoolExecutor(processes) as pool:
        return list(pool.map(whole_cell, jobs, [keep] * len(jobs), [until] * len(jobs)))


def markdown(report: dict) -> str:
    lines = ["## Passing without opening the handoff, before and after the lists hid its content "
             f"({report['name']})", "",
             "Registered in docs/EVALUATION.md, Amendments 5 and 6. Simulated, not a finding about "
             "people. Shares with 95% Wilson intervals. **These are the attacks we know, not an "
             "upper bound.** They never open the handoff: somebody who opens it and does not "
             "read it has all of it back in the lists.", ""]
    lines += [f"- {text}" for text in ATTACKERS.values()]
    lines += ["", f"### Single check ({report['single']:,} handoffs a cell)", "",
              "| handoffs | patient | " + " | ".join(ATTACKERS) + " | best before | best after | target |",
              "|" + "---|" * (len(ATTACKERS) + 5)]
    for row in report["cells"]:
        rates = {a: row["attackers"][a]["single"] for a in ATTACKERS}
        lines.append(
            f"| {row['content']} | {row['severity']} | "
            + " | ".join(show(rates[a]) for a in ATTACKERS)
            + f" | {row['before']} {rates[row['before']]['rate']:.1%}"
              f" | {row['after']} {rates[row['after']]['rate']:.1%}"
              f" | {T.verdict(rates[row['after']])} |")
    with_all = [a for a in ATTACKERS if "all" in report["cells"][0]["attackers"][a]]
    lines += ["", f"### All attempts ({report['all']:,} handoffs a cell; not played for 7, 7b and 7c)", "",
              "| handoffs | patient | " + " | ".join(with_all) + " |",
              "|" + "---|" * (len(with_all) + 2)]
    for row in report["cells"]:
        lines.append(f"| {row['content']} | {row['severity']} | " + " | ".join(
            show(row["attackers"][a]["all"]) for a in with_all) + " |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=MASTER_SEED)
    parser.add_argument("--single", type=int, default=T.SINGLE)
    parser.add_argument("--all", type=int, default=T.ALL)
    parser.add_argument("--learning-seed", type=int, default=T.LEARNING_SEED)
    parser.add_argument("--learning-cases", type=int, default=T.LEARNING_CASES)
    parser.add_argument("--processes", type=int, default=3)
    parser.add_argument("--keep", default="", help="a new folder for finished steps, so that a "
                        "run that was stopped can go on; never use one twice for changed code")
    parser.add_argument("--minutes", type=float, help="start no step after this long; the same "
                        "command goes on from what --keep holds")
    args = parser.parse_args(argv)
    until = time.time() + 60 * args.minutes if args.minutes else float("inf")
    learning = args.learning_seed, args.learning_cases
    jobs = [(args.seed, learning, args.single, args.all, content, severity)
            for content in CONTENTS for severity in PRIORITIES]
    try:
        cells = play(jobs, args.processes, args.keep, until)
    except T.OutOfTime as stopped:
        print(f"stopped: {stopped}", file=sys.stderr)
        sys.exit(3)
    report = {"meta": meta(args.seed), "name": NAME, "single": args.single, "all": args.all,
              "learning": {"seed": args.learning_seed, "cases": args.learning_cases,
                           "weighed": min(WEIGHED_CASES, args.learning_cases)},
              "attacker_7": {"params": PARAMS, "threshold": THRESHOLD,
                             "7c": WITH_DEADLINE}, "cells": cells}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{NAME}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (args.out / f"{NAME}.md").write_text(markdown(report), encoding="utf-8")
    print(f"{NAME}: {len(cells)} cells -> {args.out / NAME}.json")


if __name__ == "__main__":
    main()
