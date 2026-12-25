"""Exploratory, development seeds only: a stronger attacker that never opens the handoff.

Attacker 6 copies the one learning case whose summary is closest. This one weights every
learning case by all it has seen (prompts, confirmed answers, lines after a miss and, with
the lists, the summary and the test titles), and answers by the weighted vote of those cases.
Found by an agent after the registered run (docs/EVALUATION.md, Amendment 2, "Changes after
the results"). The figures are in experiments/results/further.md.

    python -m experiments.receiver.further --contents realistic,onefact --run A6,postL
    python -m experiments.receiver.further --contents realistic,onefact --run A3,post
    python -m experiments.receiver.further --contents realistic,onefact --run A6,postL \\
        --no-summary --params titles=4

post is the attacker without the lists, postL the one with them; A3, A4 and A6 are the
registered ones. All get the same handoffs and the same draws for the check.
"""

import argparse
import math
import time
from collections import Counter, defaultdict
from datetime import timedelta
from random import Random
from types import SimpleNamespace
from unittest import mock

from app.domain import receiver_check as rc
from app.models.handoff import Handoff
from app.services import check_service, views
from experiments.receiver import e3, typed as T
from experiments.receiver.unread import PRIORITIES, App

TEST_SEED, LEARN_SEED, LEARN_CASES = 777, 778, 1500
SINGLE_FIELDS = {("MED", "drug"), ("ALLERGY", "substance"), ("TEST", "title")}


class Cases:
    """The learning cases, one by one."""

    def __init__(self, n=LEARN_CASES, seed=LEARN_SEED):
        self.records, self.summaries, self.has = [], [], defaultdict(set)
        self.deadlines = []  # minutes after "now"
        for i in range(n):
            case = T.case_of(seed, i)
            found = T.records_of(case)
            self.records.append(found)
            self.deadlines.append(next(
                r["due"] for r in found if r["kind"] == "DEADLINE").total_seconds() / 60)
            self.summaries.append(T.words(case["handoff"]["summary"]))
            for r in found:
                for k, v in r.items():
                    if k != "kind" and not isinstance(v, timedelta):
                        self.has[(r["kind"], k, rc.normalise(v))].add(i)
        df = Counter(w for s in self.summaries for w in s)
        self.idf = {w: math.log(n / c) for w, c in df.items()}
        self.n = n
        self.all = set(range(n))
        # short: fewer than two medicines or allergies
        self.short = {i for i, rs in enumerate(self.records)
                      if sum(r["kind"] in ("MED", "ALLERGY") for r in rs) < 2}

    def with_record(self, kind: str, fields: dict) -> set:
        """Cases with one record of this kind that has all these fields."""
        found = None
        for k, v in fields.items():
            cases = self.has.get((kind, k, rc.normalise(v)), set())
            found = cases if found is None else found & cases
        if found and len(fields) > 1:
            found = {i for i in found if any(
                r["kind"] == kind and all(k in r and T.same(r[k], v) for k, v in fields.items())
                for r in self.records[i])}
        return found or set()


class Model:
    """The weights of the learning cases for one handoff."""

    def __init__(self, cases: Cases, params: dict, lists=None):
        self.c, self.p, self.lists = cases, params, lists
        self.base = [0.0] * cases.n
        self.one_med = False
        if lists is None:
            return
        summary = lists.summary
        mine = sum(cases.idf.get(w, 6) for w in summary) or 1
        for i, other in enumerate(cases.summaries):
            both = sum(cases.idf.get(w, 6) for w in summary & other)
            union = mine + sum(cases.idf.get(w, 6) for w in other - summary)
            self.base[i] = params["summary"] * both / union
        if params["titles"]:
            for title in lists.titles:
                have = cases.with_record("TEST", {"title": title})
                if have:
                    for i in cases.all - have:
                        self.base[i] -= params["titles"]
        if "deadline" in params:  # attacker 7c of unopened.py: a loss for every two hours apart
            for i, minutes in enumerate(cases.deadlines):
                apart = abs(minutes - lists.minutes) / 120
                self.base[i] -= params["deadline"] * min(apart, 4)

    def weights(self, evidence: list, options: list) -> list:
        """Log weights -> weights, the largest one 1."""
        logs = list(self.base)
        for kind, fields, strength in evidence:
            have = self.c.with_record(kind, fields)
            if not have:
                continue  # said in no learning case: tells nothing
            for i in self.c.all - have:
                logs[i] -= self.p["evidence"] * strength
        for kind, given, field, texts in options:
            have = set()
            for text in texts:
                have |= self.c.with_record(kind, {**given, field: text})
            if have:
                for i in self.c.all - have:
                    logs[i] -= self.p["options"]
        top = max(logs)
        return [math.exp(v - top) for v in logs]


class Seen:
    """What the posterior attacker gathers over the checks of one handoff."""

    def __init__(self):
        self.evidence, self.options, self.keys = [], [], set()

    def add(self, kind, fields, strength=1.0):
        key = kind, tuple(sorted((k, rc.normalise(v)) for k, v in fields.items()))
        if fields and key not in self.keys:
            self.keys.add(key)
            self.evidence.append((kind, dict(fields), strength))


def matching(records: list, kind: str, field: str, given: dict) -> list:
    out = []
    for r in records:
        if r["kind"] == kind and field in r and all(
                k not in r or T.same(r[k], v) for k, v in given.items()):
            out.append(r[field])
    return out


def vote(cases: Cases, weights: list, kind: str, field: str, given: dict, one: bool):
    """{normalised: [mass, text]} and the total mass."""
    mass, total = {}, 0.0
    for i, w in enumerate(weights):
        if w < 1e-6:
            continue
        total += w
        values = matching(cases.records[i], kind, field, given)
        if not values:
            continue
        share = w / len(values) if one else w
        for text in {rc.normalise(v): v for v in values}.values():
            entry = mass.setdefault(rc.normalise(text), [0.0, text])
            entry[0] += share
    return mass, total


def best_time(cases: Cases, weights: list, kind: str, given: dict):
    """The time whose half hour either side holds most of the weight."""
    points, total = [], 0.0
    for i, w in enumerate(weights):
        if w < 1e-6:
            continue
        found = matching(cases.records[i], kind, "due", given)
        if not found:
            continue
        total += w
        points += [(v.total_seconds() / 60, w / len(found)) for v in found]
    points.sort()
    best, low, inside, centre = 0.0, 0, 0.0, None
    for high, (minute, w) in enumerate(points):
        inside += w
        while minute - points[low][0] > 60:
            inside -= points[low][1]
            low += 1
        if inside > best:
            best, centre = inside, (minute + points[low][0]) / 2
    return centre, (best / total if total else 0)


def posterior_decide(question, budget, memory, seen, cases, learned, world, rng, model, use):
    """(body, value, sure, chance that it is right)."""
    body, value, sure = T.decide(question, budget, memory, learned, world, rng, "best")
    kind, field, given = T.asked(question["prompt"])
    given = dict(given)
    if sure:
        return body, value, True, 1.0
    known = T.fitting(memory.sure, (kind, field, tuple(given.items())), strict=True)
    if known and value in known:
        return body, value, False, 1.0 / len(known)
    options = question["options"][:-1]
    choice = question.get("answer_type", "CHOICE") == "CHOICE"
    if kind in ("ILLNESS", "ALLERGIES") or field == "owner" or (kind == "DEADLINE" and choice):
        return body, value, False, {"owner": 0.9, "severity": 0.6, "status": 0.6}.get(field, 0.4)
    weights = model.weights(seen.evidence, seen.options)
    if T.is_time((kind, field, ())):
        if "time" not in use:
            return body, value, False, 0.15
        centre, share = best_time(cases, weights, kind, given)
        if centre is None:
            return body, value, False, 0.1
        value = timedelta(minutes=round(centre))
        return T.as_answer(question, value, world) or body, value, False, share
    if "names" not in use:
        return body, value, False, 0.3
    one = model.one_med and kind == "MED"
    mass, total = vote(cases, weights, kind, field, given, one)
    if choice:
        texts = {rc.normalise(o["text"]): o["text"] for o in options
                 if o["text"] not in memory.wrong[question["prompt"]]}
        ranked = sorted(((mass.get(n, [0])[0], rng.random(), t) for n, t in texts.items()),
                        reverse=True)
        if not ranked or ranked[0][0] <= 0:
            return body, value, False, 0.25
        among = sum(r[0] for r in ranked)
        pick = ranked[0][2]
        return T.as_answer(question, pick, world), pick, False, ranked[0][0] / among
    another = "another" in question["prompt"]
    for key, (m, text) in sorted(mass.items(), key=lambda kv: -kv[1][0]):
        if text in memory.wrong[question["prompt"]] or (another and key in memory.named):
            continue
        entered = T.as_answer(question, text, world)
        if entered:
            return entered, text, False, m / total
    return body, value, False, 0.0


# ---------------------------------------------------------------- one handoff

def attack(app, handoff_id, world, learned, cases, spec, rng) -> bool:
    """As typed.attack, with the answers chosen by ``spec``."""
    attacker, measure = spec["attacker"], spec["measure"]
    posterior = attacker.startswith("post")
    with_lists = attacker in ("lists", "postL")
    handoff, memory, seen = app.db.get(Handoff, handoff_id), T.Memory(), Seen()
    restarts = T.FREE_RESTARTS if spec["restart"] and measure != "single" else 0
    model = None
    if attacker == "lists":
        memory.sure += world.lists
        memory.hunch += world.hunch
    if attacker == "postL":
        memory.sure += world.lists
        memory.hunch += getattr(world, "guess", [])  # only unopened.py gives one
    if posterior:
        model = Model(cases, spec["params"], world.seen_in_lists if with_lists else None)
    remembers = attacker != "commonest"
    while True:
        check = app.call("start", handoff, app.receiver)
        if "error" in check:
            if check["error"] != "CHECK_ATTEMPTS_USED":
                raise RuntimeError(check["error"])
            return False
        missed, memory.named = 0, set()
        if posterior and with_lists:
            listed = world.seen_in_lists
            base = 4 if listed.severity == "UNSTABLE" else 3 if listed.severity == "WATCHER" else 2
            base += spec.get("extra", 0)  # the attacker knows the code
            model.one_med = check["budget"] > base and not listed.titles
        while check["status"] == "OPEN":
            question, prompt = check["question"], check["question"]["prompt"]
            ask = T.asked(prompt)
            if prompt not in memory.prompts:
                memory.prompts.append(prompt)
            if ask[2]:
                memory.hunch.insert(0, {"kind": ask[0], **dict(ask[2])})
                seen.add(ask[0], dict(ask[2]))
            days = {T.read_time(o["text"]) for o in question["options"]} - {None}
            if ask[0] == "DEADLINE" and days:
                memory.days[ask[1]].append({d.date() for d in days})
            if (posterior and question.get("answer_type", "CHOICE") == "CHOICE"
                    and ask[0] in ("MED", "ALLERGY", "PLAN") and "names" in spec["use"]):
                seen.options.append((ask[0], dict(ask[2]), ask[1],
                                     [o["text"] for o in question["options"][:-1]]))
            if posterior:
                body, value, sure, chance = posterior_decide(
                    question, check["budget"], memory, seen, cases, learned, world, rng, model,
                    spec["use"])
                unsure = not sure and chance < spec["threshold"]
            else:
                body, value, sure = T.decide(question, check["budget"], memory, learned, world,
                                             rng, attacker)
                unsure = not sure
            if restarts and unsure and not missed and not question["is_follow_up"]:
                restarts -= 1
                check = app.call("reopen", check["id"], app.receiver)
                break
            if not sure and (missed or question["is_follow_up"]):
                body, value = T.not_sure(question), None
            reply = T.give(app, check["id"], question, body)
            if "error" in reply:
                raise RuntimeError(f"{reply['error']}: {question} {body}")
            if reply["correct"]:
                if value is not None:
                    text = (rc.format_datetime(world.now + value)
                            if isinstance(value, timedelta) else value)
                    fact = {"kind": ask[0], **dict(ask[2]), ask[1]: text}
                    memory.sure.append(fact)
                    memory.named.add(rc.normalise(text))
                    if ask[1] not in ("due", "date", "owner") and ask[0] in ("MED", "ALLERGY",
                                                                             "TEST", "PLAN"):
                        seen.add(ask[0], {**dict(ask[2]), ask[1]: text})
            else:
                missed += not question["is_follow_up"]
                memory.wrong[prompt].add(value)
                memory.told(reply["source_line"])
                line = T.read_line(reply["source_line"])
                seen.add(line.pop("kind"), {k: v for k, v in line.items()
                                            if k in ("drug", "substance", "title", "reason",
                                                     "condition", "action", "change", "dose")})
            check = reply["check"]
            if missed and measure in ("single", "first_failure"):
                return False
        if check["status"] == "PASSED":
            return True


PARAMS = {"evidence": 5.0, "options": 1.0, "summary": 14.0, "titles": 1.5}
FULL = ("names", "time")
KNOWN = {
    "A3": {"attacker": "best", "restart": False},
    "A4": {"attacker": "restart", "restart": True},
    "A6": {"attacker": "lists", "restart": True},
}


def spec_of(name: str, measure: str, threshold: float, params=None, use=FULL) -> dict:
    if name in KNOWN:
        return {**KNOWN[name], "measure": measure}
    return {"attacker": "postL" if name.startswith("postL") else "post", "restart": True,
            "measure": measure, "threshold": threshold, "params": params or PARAMS, "use": use}


class Field:
    """Handoffs of one seed, and the patches the simulation runs under."""

    def __init__(self, seed: int):
        self.seed, self.app = seed, App(seed)
        self.learned = T.Learned(LEARN_SEED, LEARN_CASES)
        self.cases = Cases()

    no_summary = False

    def cell(self, content, severity, first, n, specs: dict) -> dict:
        app = self.app
        ids = {i: app.handoff(severity, content, i) for i in range(first, first + n)}
        names = views.labels(app.db)
        worlds = {}
        for i in ids:
            case = T.case_of(self.seed, i)
            world = T.world_of(case, content, severity, self.learned, names, names[app.sender])
            world.seen_in_lists = SimpleNamespace(
                summary=T.words(case["handoff"]["summary"]), severity=severity,
                titles=[r["title"] for r in world.lists if r["kind"] == "TEST"])
            if self.no_summary:  # countermeasure tried: the lists show no summary
                world.hunch, world.seen_in_lists.summary = [], frozenset()
            worlds[i] = world
        seed = self.seed

        def option_rng(handoff_id):
            return lambda ref, field: Random(f"{seed}:options:{handoff_id}:{ref}:{field}")

        won = {name: set() for name in specs}
        with mock.patch.object(check_service, "_option_rng", option_rng), \
                mock.patch.object(views, "labels", lambda db: names), e3.cached_text():
            for i, handoff_id in ids.items():
                for name, spec in specs.items():
                    draws = Random(f"{seed}:{spec['measure']}:{severity}:{content}:{i}")
                    fake = SimpleNamespace(SystemRandom=lambda: draws,
                                           token_hex=lambda size: draws.randbytes(size).hex())
                    with mock.patch.object(check_service, "secrets", fake):
                        if attack(app, handoff_id, worlds[i], self.learned, self.cases, spec,
                                  Random(f"{seed}:attacker:{spec['measure']}:{severity}:{content}:{i}")):
                            won[name].add(i)
                    app.forget_checks()
        return won


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=300)
    parser.add_argument("--contents", default="realistic")
    parser.add_argument("--severities", default="STABLE,WATCHER,UNSTABLE")
    parser.add_argument("--measure", default="single")
    parser.add_argument("--run", default="A3,post", help="the first is the known attacker")
    parser.add_argument("--threshold", type=float, default=0.6)
    parser.add_argument("--tune", action="store_true")
    parser.add_argument("--no-summary", action="store_true",
                        help="countermeasure tried: the lists show no summary")
    parser.add_argument("--extra", type=int, default=0,
                        help="countermeasure tried: this many more questions on every check")
    parser.add_argument("--params", default="", help="evidence=5,summary=14")
    parser.add_argument("--use", default="names,time")
    parser.add_argument("--seconds", type=float, default=225)
    args = parser.parse_args()
    started = time.time()
    params = dict(PARAMS)
    for part in filter(None, args.params.split(",")):
        key, value = part.split("=")
        params[key] = float(value)
    # tuning: handoffs made like learning cases the model has not learnt from
    field = Field(LEARN_SEED if args.tune else TEST_SEED)
    first = LEARN_CASES if args.tune else 0
    use = tuple(args.use.split(","))
    field.no_summary = args.no_summary
    for content in args.contents.replace("onefact", "one fact").split(","):
        for severity in args.severities.split(","):
            if time.time() - started > args.seconds:
                print("out of time before", content, severity)
                return
            specs = {name: spec_of(name.split(":")[0], args.measure,
                                   float(name.split(":")[1]) if ":" in name else args.threshold,
                                   params, use)
                     for name in args.run.split(",")}
            for spec in specs.values():
                spec["extra"] = args.extra
            budget = rc.budget
            with mock.patch.object(rc, "budget", lambda view: budget(view) + args.extra):
                won = field.cell(content, severity, first, args.n, specs)
            base = next(iter(specs))
            out = [f"{base} {len(won[base])}/{args.n}"]
            for name in list(specs)[1:]:
                out.append(f"{name} {len(won[name])}/{args.n} (only it {len(won[name] - won[base])},"
                           f" only {base} {len(won[base] - won[name])})")
            print(f"{content:9} {severity:8} {args.measure}: " + "; ".join(out),
                  f"[{time.time() - started:.0f}s]", flush=True)


if __name__ == "__main__":
    main()
