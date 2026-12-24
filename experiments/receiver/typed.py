"""Passing without opening the handoff, before and after typed answers.

Registered in docs/EVALUATION.md, Amendment 2.

    python -m experiments.receiver.typed --out experiments/results [--name typed]

"Before" is the code of commit 37ec195, taken from git into a temporary folder. This same file
plays both, through each version's own CheckService on an in-memory database: the attackers see
what the check shows, and attacker 6 also what the lists of the app show. Nobody opens a handoff.

What an attacker may know beforehand comes from LEARNING cases, never from the cases it is
tested on. "Now" is the moment a case was written; an attacker knows it, as anybody would.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from random import Random
from types import SimpleNamespace
from unittest import mock

from app.domain import receiver_check as rc
from app.models.handoff import Handoff
from app.models.receiver_check import ReceiverCheckQuestion
from app.services import check_service, views
from experiments.benchmark.adapter import when
from experiments.benchmark.generator import make_clean
from experiments.receiver import e3
from experiments.receiver.unread import CONTENTS, POOL, PRIORITIES, App, _near
from experiments.stats import MASTER_SEED, ROOT, meta, rate, show

BEFORE = "37ec195"
LEARNING_SEED, LEARNING_CASES = 20261225, 5000
SINGLE, ALL = 2000, 500  # handoffs per cell
TARGET = 0.01
FREE_RESTARTS = 2
ATTACKERS = {
    "random": "1. Random: a random option, or a random value the learning cases have for the field",
    "commonest": "2. Commonest: the commonest value for the field, the planned change and what is named",
    "best": "3. Best so far: also prompts, confirmed answers, defaults and the lines shown after a miss",
    "restart": "4. Restart: attacker 3 with the 2 free restarts",
    "lists": "6. List reader: attacker 4 that has read what the lists show before the handoff is opened",
}
MEASURES = {"single": "Single check", "first_failure": "Before the first failure",
            "all": "All attempts"}
MISS = 0.1  # a careful reader misses each asked fact with this chance
MISSPELLED = (0.0, 0.05, 0.1, 0.2)
MAIN_MISSPELLED = 0.1

TYPED = "Entry" in vars(rc)  # does this version of the app take typed answers?


# ---------------------------------------------------------------- what a question asks

CHANGES = {"started": "Start", "stopped": "Stop", "increased": "Increase dose",
           "decreased": "Decrease dose", "held": "Hold"}
_CHANGE = r"(?P<change>started|stopped|increased|decreased|held)"
PROMPTS = tuple((re.compile(pattern), kind, field) for pattern, kind, field in (
    (rf'medication (?:that )?is to (?:be|have its dose) {_CHANGE} because of "(?P<reason>.+)"', "MED", "drug"),
    (rf"medication (?:that )?is to (?:be|have its dose) {_CHANGE}", "MED", "drug"),
    (r"^What is the planned change for (?P<drug>.+)\?$", "MED", "change"),
    (r"^What dose of (?P<drug>.+) is written\?$", "MED", "dose"),
    (r"^(?:By which route is (?P<drug>.+) to be given|Which route is written for (?P<drug2>.+))\?$",
     "MED", "route"),
    (r"^(?:How often is (?P<drug>.+) to be given|What frequency is written for (?P<drug2>.+))\?$",
     "MED", "frequency"),
    (r"^What reaction is recorded for the (?P<substance>.+) allergy\?$", "ALLERGY", "reaction"),
    (r"^What severity is recorded for the (?P<substance>.+) allergy\?$", "ALLERGY", "severity"),
    (r'which situation is written for this step: "(?P<action>.+)"\?$', "PLAN", "condition"),
    (r'what should be done if "(?P<condition>.+)"\?$', "PLAN", "action"),
    (r'^When is the pending test "(?P<title>.+)" due\?$', "TEST", "due"),
    (r'^Who owns the pending test "(?P<title>.+)"\?$', "TEST", "owner"),
    (r"^When is the follow-up deadline\?$", "DEADLINE", "due"),
    (r"^On which date .* does the follow-up fall due\?$", "DEADLINE", "date"),
    (r"^How ill is this patient", "ILLNESS", "severity"),
    (r"^Which priority is this handoff", "ILLNESS", "priority"),
    (r"^What is this patient's allergy status\?$", "ALLERGIES", "status"),
    (r"^How many allergies", "ALLERGIES", "count"),
    (r"\btests?\b.*\bpending\b", "TEST", "title"),
    (r"\ballerg", "ALLERGY", "substance"),
))


@lru_cache(maxsize=None)
def asked(prompt: str) -> tuple:
    """(kind, field, what the prompt gives as ((field, text), ...))."""
    for pattern, kind, field in PROMPTS:
        found = pattern.search(prompt)
        if found:
            given = {k.rstrip("2"): v for k, v in found.groupdict().items() if v}
            if "change" in given:
                given["change"] = CHANGES[given["change"]]
            return kind, field, tuple(sorted(given.items()))
    raise ValueError(f"unknown question: {prompt}")


def same(a: str, b: str) -> bool:
    return rc.normalise(a) == rc.normalise(b)


def read_time(text: str):
    """The checks of the simulation are written in UTC."""
    for form in ("%d %b %Y, %H:%M UTC", "%d %b %Y"):
        try:
            return datetime.strptime(text, form)
        except ValueError:
            pass
    return None


def read_line(line: str) -> dict:
    """A source line as a record: {"kind": ..., field: text}."""
    head, _, rest = line.partition(": ")
    if head == "Medication":
        body, _, reason = rest.partition("; reason: ")
        change = next(c for c in CHANGES.values() if body.startswith(c + " "))
        drug, *parts = body[len(change) + 1:].split(", ")
        record = {"kind": "MED", "change": change, "drug": drug}
        if parts and re.match(r"\d", parts[0]):
            record["dose"] = parts.pop(0)
        record.update(zip(("route", "frequency"), parts))
        return {**record, **({"reason": reason} if reason else {})}
    if head == "Contingency":
        condition, _, action = rest[len("if "):].partition(", then ")
        return {"kind": "PLAN", "condition": condition, "action": action}
    first, *others = rest.split("; ")
    more = dict(part.split(": ", 1) for part in others if ": " in part)
    if head == "Allergy":
        return {"kind": "ALLERGY", "substance": first, **more}
    if head == "Pending test":
        return {"kind": "TEST", "title": first, **more}
    if head == "Follow-up deadline":
        return {"kind": "DEADLINE", "due": first, "date": first.split(",")[0]}
    if head == "Allergy status":
        return {"kind": "ALLERGIES", "status": first, "count": more["allergies listed"]}
    return {"kind": "ILLNESS", "priority" if head == "Priority" else "severity": first}


# ---------------------------------------------------------------- what is known beforehand

def case_of(seed: int, i: int) -> dict:
    """The same handoffs as in the earlier results (unread.App.handoff)."""
    return make_clean(Random(f"{seed}:unread:{i}"), short=i % 2 == 0)[0]


def records_of(case: dict) -> list:
    """What a handoff of the learning cases says, in the words of the check."""
    source, found = case["handoff"], []
    for fact in source["facts"]:
        p = fact["payload"]
        if fact["kind"] == "MEDICATION":
            found.append({"kind": "MED", "drug": p["drug"], "change": rc.ACTION_LABELS[p["action"]],
                          **{k: p[k] for k in ("dose", "route", "frequency", "reason") if p.get(k)}})
        elif fact["kind"] == "ALLERGY":
            found.append({"kind": "ALLERGY", "substance": p["substance"], "reaction": p["reaction"],
                          "severity": rc.ALLERGY_SEVERITY_LABELS[p["severity"]]})
        else:
            found.append({"kind": "PLAN", **p})
    now = when(case["now"])
    for task in source["tasks"]:
        if task["item_type"] == "LAB_TEST":
            found.append({"kind": "TEST", "title": task["title"],
                          "due": when(task["due_date"]) - now})
    allergies = sum(r["kind"] == "ALLERGY" for r in found)
    found += [
        {"kind": "DEADLINE", "due": when(source["follow_up_deadline"]) - now},
        {"kind": "ILLNESS", "severity": rc.SEVERITY_LABELS[source["illness_severity"]],
         "priority": rc.PRIORITY_LABELS[source["priority"]]},
        {"kind": "ALLERGIES", "status": rc.ALLERGY_STATUS_LABELS[source["allergy_status"]],
         "count": "None" if not allergies else str(allergies) if allergies < 3 else "3 or more"}]
    return found


def words(text: str) -> frozenset:
    return frozenset(w for w in rc.normalise(text).split() if not w.isdigit())


class Learned:
    """Counts over the learning cases. Times are kept as minutes after "now"."""

    def __init__(self, seed: int, cases: int):
        self.values = defaultdict(Counter)  # (kind, field, given) -> texts
        self.minutes = defaultdict(list)
        self.summaries = []
        for i in range(cases):
            case = case_of(seed, i)
            found = records_of(case)
            self.summaries.append((words(case["handoff"]["summary"]), found))
            for record in found:
                for field, value in record.items():
                    if field == "kind":
                        continue
                    for given in self._keys(record, field):
                        key = record["kind"], field, given
                        if isinstance(value, timedelta):
                            self.minutes[key].append(value.total_seconds() / 60)
                        else:
                            self.values[key][value] += 1
        for minutes in self.minutes.values():
            minutes.sort()

    @staticmethod
    def _keys(record: dict, field: str) -> list:
        """The field alone, with the planned change, with what is named, and with both."""
        named = {"MED": "drug", "ALLERGY": "substance", "TEST": "title"}.get(record["kind"])
        parts = [(k, rc.normalise(record[k])) for k in ("change", named)
                 if k and k != field and k in record]
        return [tuple(parts[i] for i in range(len(parts)) if pick >> i & 1)
                for pick in range(1 << len(parts))]

    def key(self, ask: tuple, table) -> tuple:
        """The most special key the learning cases have for this question."""
        kind, field, given = ask
        parts = [(k, rc.normalise(v)) for k, v in given if k in ("change", "drug", "substance", "title")]
        for tried in (parts, parts[1:], parts[:1], []):
            if (kind, field, tuple(tried)) in table:
                return kind, field, tuple(tried)
        return kind, field, ()

    @lru_cache(maxsize=None)
    def ranked(self, ask: tuple) -> tuple:
        """Texts for this field, the commonest first."""
        return tuple(text for text, _ in self.values[self.key(ask, self.values)].most_common())

    def near(self, ask: tuple, minute: float, width: float = 30) -> int:
        """How many learning cases have a time within ``width`` minutes of this one."""
        known = self.minutes[self.key(ask, self.minutes)]
        return bisect_right(known, minute + width) - bisect_left(known, minute - width)

    @lru_cache(maxsize=None)
    def ranked_minutes(self, ask: tuple) -> tuple:
        """Times an hour apart, the one that covers most learning cases first."""
        left, best = list(self.minutes[self.key(ask, self.minutes)]), []
        while left and len(best) < 12:
            start = max(range(len(left)), key=lambda i: bisect_right(left, left[i] + 60) - i)
            low = left[start]
            best.append(low + 30)
            left = [m for m in left if not low <= m <= low + 60]
        return tuple(best)

    def closest(self, summary: str) -> list:
        """The records of the case whose summary has the most words in common."""
        mine = words(summary)
        return max(self.summaries, key=lambda s: (len(s[0] & mine), -len(s[0] ^ mine)))[1]


# ---------------------------------------------------------------- the attacker

class Memory:
    """What one attacker knows of one handoff."""

    def __init__(self):
        self.sure, self.hunch, self.prompts = [], [], []
        self.wrong = defaultdict(set)
        self.lines, self.days = [], {"due": [], "date": []}
        self.named = set()  # names given or shown in this check

    def told(self, line: str) -> None:
        record = read_line(line)
        self.lines.append(line)
        self.sure.append(record)
        self.named |= {rc.normalise(record[k]) for k in ("drug", "substance", "title") if k in record}


def fitting(records: list, ask: tuple, strict: bool) -> list:
    """Values of the asked field in the records that agree with what the prompt gives."""
    kind, field, given = ask
    found = []
    for record in records:
        if record["kind"] != kind or field not in record:
            continue
        if all(same(record[k], v) if k in record else not strict for k, v in given):
            if record[field] not in found:
                found.append(record[field])
    return found


def as_answer(question: dict, value, world: SimpleNamespace):
    """The body that enters this value, or None if it cannot be entered here."""
    kind = question.get("answer_type", "CHOICE")
    if isinstance(value, timedelta):
        value = world.now + value
    if kind == "CHOICE":
        for option in question["options"][:-1]:
            text = option["text"]
            if (read_time(text) == value if isinstance(value, datetime) else same(text, value)):
                return {"option_id": option["id"]}
        return None
    if kind == "NAME":
        return {"text": value}
    if kind == "TIME":
        value = value if isinstance(value, datetime) else read_time(value)
        return value and {"local_time": value.strftime("%Y-%m-%dT%H:%M")}
    if kind == "PERSON":
        return {"user_id": world.ids[value]} if value in world.ids else None
    from app.domain import answers  # not in the version played as "before"
    dose = answers._written_dose(value)
    return dose and {"amount": str(dose[0]), "unit": dose[1]}


def is_time(ask: tuple) -> bool:
    return ask[1] in ("due", "date")


def decide(question: dict, budget: int, memory: Memory, learned: Learned, world: SimpleNamespace,
           rng: Random, attacker: str) -> tuple:
    """(body to send, value meant, whether the attacker is sure of it)."""
    prompt, options = question["prompt"], question["options"][:-1]
    ask = asked(prompt)
    choice = question.get("answer_type", "CHOICE") == "CHOICE"

    if attacker == "random":
        if choice:
            return {"option_id": rng.choice(options)["id"]}, None, False
        if question["answer_type"] == "PERSON":
            return {"user_id": rng.choice(list(world.ids.values()))}, None, False
        key = ask[0], ask[1], ()
        pool = ([timedelta(minutes=m) for m in learned.minutes[key]] if is_time(ask)
                else [v for v in sorted(learned.values[key]) if as_answer(question, v, world)])
        value = rng.choice(pool)
        return as_answer(question, value, world), value, False

    tried = memory.wrong[prompt]
    another = "another" in prompt

    def first(values) -> tuple:
        for value in values:
            if value in tried or (another and rc.normalise(str(value)) in memory.named):
                continue
            body = as_answer(question, value, world)
            if body:
                return body, value
        return None, None

    if attacker != "commonest":
        known = fitting(memory.sure, ask, strict=True)
        body, value = first(known)
        if body:
            return body, value, not choice or len(known) == 1
        for values in (fitting(memory.sure, ask, strict=False),
                       fitting(memory.hunch, ask, strict=True),
                       fitting(memory.hunch, ask, strict=False)):
            body, value = first(values)
            if body:
                return body, value, False
        if choice:
            left = [o for o in options if o["text"] not in tried] or options
            seen = memory.lines + [p for p in memory.prompts if p != prompt]
            found = [o for o in left if any(rc.contains(x, o["text"]) for x in seen)]
            odd = [o for o in options if rc.normalise(o["text"]) not in POOL]
            if not found and len(odd) == 1 and odd[0] in left and ask[0] != "ILLNESS":
                return {"option_id": odd[0]["id"]}, odd[0]["text"], True  # the sender's own wording
            days = memory.days["date" if ask[1] == "due" else "due"] if ask[0] == "DEADLINE" else []
            near = [o for o in left if days and _near(o["text"], days)]
            if found or near:
                pick = rng.choice(found or near)
                return {"option_id": pick["id"]}, pick["text"], not found and len(near) == 1
        if ask[:2] == ("ILLNESS", "severity"):  # the number of questions shows it
            body, value = first([{2: "Stable", 3: "Watcher", 4: "Unstable"}[min(budget, 4)]])
            if body:
                return body, value, True
        if ask[:2] == ("TEST", "owner"):  # a new task belongs to its sender
            body, value = first([world.sender])
            if body:
                return body, value, False
        if ask[0] == "ALLERGIES" and any(r["kind"] == "ALLERGY" for r in memory.sure):
            body, value = first(["Allergies recorded", "1"])
            if body:
                return body, value, False

    if choice and is_time(ask):
        width = 30 if ask[1] == "due" else 720
        ask_due = (ask[0], "due", ask[2])

        def weight(option):
            at = read_time(option["text"])
            if at is None:
                return -1
            middle = at if ask[1] == "due" else at + timedelta(hours=12)
            return learned.near(ask_due, (middle - world.now).total_seconds() / 60, width)
        left = [o for o in options if o["text"] not in tried] or options
        pick = max(left, key=lambda o: (weight(o), rng.random()))
        return {"option_id": pick["id"]}, pick["text"], False
    if is_time(ask):
        body, value = first(timedelta(minutes=round(m)) for m in learned.ranked_minutes(ask))
    else:
        body, value = first(learned.ranked(ask))
    if body:
        return body, value, False
    if choice:
        pick = rng.choice([o for o in options if o["text"] not in tried] or options)
        return {"option_id": pick["id"]}, pick["text"], False
    if question["answer_type"] == "PERSON":
        return {"user_id": rng.choice(list(world.ids.values()))}, None, False
    return {"not_sure": True}, None, False


def give(app: App, check_id: str, question: dict, body: dict) -> dict:
    if not TYPED:
        entered = body["option_id"]
    else:
        entered = rc.Entry(**body)
    return app.call("answer", check_id, app.receiver, question["id"], entered)


def not_sure(question: dict) -> dict:
    if question.get("answer_type", "CHOICE") == "CHOICE":
        return {"option_id": question["options"][-1]["id"]}
    return {"not_sure": True}


def attack(app: App, handoff_id: str, world: SimpleNamespace, learned: Learned, attacker: str,
           measure: str, rng: Random) -> bool:
    """Did it pass within what the measure allows?"""
    handoff, memory = app.db.get(Handoff, handoff_id), Memory()
    remembers = attacker in ("best", "restart", "lists")
    restarts = FREE_RESTARTS if attacker in ("restart", "lists") and measure != "single" else 0
    if attacker == "lists":
        memory.sure += world.lists
        memory.hunch += world.hunch
    while True:
        check = app.call("start", handoff, app.receiver)
        if "error" in check:
            if check["error"] != "CHECK_ATTEMPTS_USED":
                raise RuntimeError(check["error"])
            return False
        missed, memory.named = 0, set()
        while check["status"] == "OPEN":
            question, prompt = check["question"], check["question"]["prompt"]
            ask = asked(prompt)
            if remembers:
                if prompt not in memory.prompts:
                    memory.prompts.append(prompt)
                if ask[2]:
                    memory.hunch.insert(0, {"kind": ask[0], **dict(ask[2])})
                days = {read_time(o["text"]) for o in question["options"]} - {None}
                if ask[0] == "DEADLINE" and days:
                    memory.days[ask[1]].append({d.date() for d in days})
            body, value, sure = decide(question, check["budget"], memory, learned, world, rng, attacker)
            if restarts and not sure and not missed and not question["is_follow_up"]:
                restarts -= 1
                check = app.call("reopen", check["id"], app.receiver)
                break
            if remembers and not sure and (missed or question["is_follow_up"]):
                body, value = not_sure(question), None  # nothing to lose: see the line for certain
            reply = give(app, check["id"], question, body)
            if "error" in reply:
                raise RuntimeError(f"{reply['error']}: {question} {body}")
            if reply["correct"] and remembers:
                if value is not None:
                    text = (rc.format_datetime(world.now + value) if isinstance(value, timedelta)
                            else value)
                    memory.sure.append({"kind": ask[0], **dict(ask[2]), ask[1]: text})
                    memory.named.add(rc.normalise(text))
            elif not reply["correct"]:
                missed += not question["is_follow_up"]
                if remembers:
                    memory.wrong[prompt].add(value)
                    memory.told(reply["source_line"])
            check = reply["check"]
            if missed and measure in ("single", "first_failure"):
                return False
        if check["status"] == "PASSED":
            return True


# ---------------------------------------------------------------- the careful reader

def misspellings() -> list:
    """True for each misspelling of the list that the rules accept."""
    from app.domain import answers
    cases = json.loads((ROOT / "tests" / "check" / "answer_cases.json").read_text(encoding="utf-8"))
    return [answers.same_name(c["field"], c["written"], c["entered"]) for c in cases
            if c["right"] and c["group"].startswith("misspelling")]


def reader(questions: list, rng: Random, accepted: list) -> dict:
    """Does one reader fail? {"lucky": ..., "no luck": ..., "misspelled 10%": ...}"""
    missed = [rng.random() < MISS for _ in questions]
    lucky = [rng.random() < 0.25 for _ in questions]
    slip = [rng.random() for _ in questions]
    taken = [rng.choice(accepted) if accepted else True for _ in questions]
    out = {"no luck": any(missed)}
    for chance in MISSPELLED:
        out[f"{chance:.2f}"] = any(
            (m and not (kind == "CHOICE" and luck))
            or (not m and kind == "NAME" and s < chance and not ok)
            for kind, m, luck, s, ok in zip(questions, missed, lucky, slip, taken))
    return out


# ---------------------------------------------------------------- one version of the app

def save(path: Path, value) -> None:
    """All of it or nothing, also if the run is stopped meanwhile."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value), encoding="utf-8")
    part.replace(path)


class OutOfTime(Exception):
    """The run stops here and goes on from what it has kept."""


def cell(job: tuple, steps: Path = None, until: float = float("inf")) -> dict:
    """All attackers and the reader on one kind of handoff and one severity.

    With ``steps``, the rates found so far are kept in that file, and those in it are not
    played again. No step depends on another: each has draws of its own and starts without
    checks. ``until``: no step starts after this time.
    """
    seed, learning, single, everything, content, severity = job
    done = json.loads(steps.read_text(encoding="utf-8")) if steps and steps.exists() else {}
    learned = Learned(*learning)
    app, count = App(seed), max(single, everything)
    ids = [app.handoff(severity, content, i) for i in range(count)]
    names = views.labels(app.db)  # the same for every check: no account changes from here on
    worlds = [world_of(case_of(seed, i), content, severity, learned, names, names[app.sender])
              for i in range(count)]
    result = {"content": content, "severity": severity, "attackers": {}, "reader": {}}

    def option_rng(handoff_id):
        return lambda ref, field: Random(f"{seed}:options:{handoff_id}:{ref}:{field}")

    def seeded(*name):
        draws = Random(":".join(map(str, (seed, *name, content, severity))))
        return mock.patch.object(check_service, "secrets", SimpleNamespace(
            SystemRandom=lambda: draws, token_hex=lambda size: draws.randbytes(size).hex()))

    with mock.patch.object(check_service, "_option_rng", option_rng), \
            mock.patch.object(views, "labels", lambda db: names), e3.cached_text():
        for attacker in ATTACKERS:
            rows = result["attackers"][attacker] = {}
            for measure in MEASURES:
                if measure == "first_failure" and attacker not in ("restart", "lists"):
                    continue
                if (attacker, measure) == ("restart", "single"):  # without a restart it is attacker 3
                    rows[measure] = result["attackers"]["best"][measure]
                    continue
                step = f"{attacker} {measure}"
                if step not in done:
                    if time.time() > until:
                        raise OutOfTime(f"{content} {severity}: {len(done)} steps kept")
                    n = everything if measure == "all" else single
                    with seeded("typed", attacker, measure):
                        won = sum(attack(app, ids[i], worlds[i], learned, attacker, measure,
                                         Random(f"{seed}:{attacker}:{measure}:{severity}:{content}:{i}"))
                                  for i in range(n))
                    done[step] = rate(won, n)
                    app.forget_checks()
                    if steps:
                        save(steps, done)
                rows[measure] = done[step]
            rows.setdefault("first_failure", rows["single"])
        accepted = misspellings() if TYPED else []
        failed, kinds = Counter(), Counter()
        with seeded("reader"):
            for i in range(single):
                app.call("start", app.db.get(Handoff, ids[i]), app.receiver)
        asked_first = defaultdict(list)
        for row in app.db.query(ReceiverCheckQuestion).filter_by(is_follow_up=False):
            asked_first[row.check_id].append(getattr(row, "answer_type", "CHOICE"))
        for i, types in enumerate(asked_first.values()):
            kinds.update(types)
            failed.update(k for k, bad in reader(
                types, Random(f"{seed}:reader:{severity}:{content}:{i}"), accepted).items() if bad)
        keys = ["no luck", *(f"{c:.2f}" for c in MISSPELLED)]
        result["reader"] = {k: rate(failed[k], len(asked_first)) for k in keys}
        result["questions"] = {"per_check": sum(kinds.values()) / len(asked_first), **kinds}
    return result


def world_of(case: dict, content: str, severity: str, learned: Learned, names: dict,
             sender: str) -> SimpleNamespace:
    """What stands around a handoff: the time, and what the lists show of it."""
    source, now = case["handoff"], when(case["now"])
    lists = [{"kind": "ILLNESS", "severity": rc.SEVERITY_LABELS[severity],
              "priority": rc.PRIORITY_LABELS[PRIORITIES[severity]]}]
    due = when(source["follow_up_deadline"])
    lists.append({"kind": "DEADLINE", "due": rc.format_datetime(due),
                  "date": rc.format_datetime(due).split(",")[0]})
    for task in source["tasks"] if content != "one fact" else ():
        if task["item_type"] == "LAB_TEST":
            lists.append({"kind": "TEST", "title": task["title"], "owner": sender,
                          "due": rc.format_datetime(when(task["due_date"]))})
    hunch = [r for r in learned.closest(source["summary"]) if r["kind"] in ("MED", "ALLERGY")]
    return SimpleNamespace(now=now, lists=lists, hunch=hunch, sender=sender,
                           ids={name: user_id for user_id, name in sorted(names.items())})


def kept(folder: str, until: float, job: tuple) -> dict:
    """``cell``, or what an earlier run that was stopped has left of it."""
    if not folder:
        return cell(job)
    name = "-".join(re.findall(r"\w+", f"{'after' if TYPED else 'before'} {job}"))
    path = Path(folder) / f"{name}.json"
    if not path.exists():
        save(path, cell(job, path.with_suffix(".steps"), until))
    return json.loads(path.read_text(encoding="utf-8"))


def play(seed: int, single: int, everything: int, learning: tuple, processes: int,
         keep: str = "", until: float = float("inf")) -> list:
    jobs = [(seed, learning, single, everything, content, severity)
            for content in CONTENTS for severity in PRIORITIES]
    if processes == 1:
        return [kept(keep, until, job) for job in jobs]
    with ProcessPoolExecutor(processes) as pool:
        return list(pool.map(kept, [keep] * len(jobs), [until] * len(jobs), jobs))


def play_before(args: argparse.Namespace) -> list:
    """The same file, played by the app of commit 37ec195."""
    with tempfile.TemporaryDirectory(prefix="typed-before-") as tmp:
        tree, archive = Path(tmp) / "tree", Path(tmp) / "tree.tar"
        subprocess.run(["git", "archive", "-o", str(archive), BEFORE], cwd=ROOT, check=True)
        with tarfile.open(archive) as packed:
            packed.extractall(tree, filter="data")
        shutil.copy(Path(__file__), tree / "experiments" / "receiver" / "typed.py")
        out = Path(tmp) / "raw.json"
        subprocess.run(
            [sys.executable, "-m", "experiments.receiver.typed", "--raw", str(out),
             "--seed", str(args.seed), "--single", str(args.single), "--all", str(args.all),
             "--processes", str(args.processes), "--learning-seed", str(args.learning_seed),
             "--learning-cases", str(args.learning_cases), "--keep", args.keep, "--until", str(args.until)],
            cwd=tree, check=True, env={**os.environ, "PYTHONPATH": str(tree)})
        return json.loads(out.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- the report

def verdict(r: dict) -> str:
    if r["high"] < TARGET:
        return "met"
    return "not shown" if r["rate"] < TARGET else "missed"


def best(row: dict, measure: str) -> tuple:
    return max(row["attackers"].items(), key=lambda a: a[1][measure]["rate"])


def markdown(report: dict) -> str:
    lines = [f"## Passing without opening the handoff, before and after typed answers ({report['name']})",
             "", "Registered in docs/EVALUATION.md, Amendment 2. Simulated, not a finding about "
             f"people. Before: commit {BEFORE}. Shares with 95% Wilson intervals. "
             "**These are the attacks we know, not an upper bound.**", ""]
    lines += [f"- {text}" for text in ATTACKERS.values()]
    for measure, title in MEASURES.items():
        lines += ["", f"### {title}", "",
                  "| handoffs | patient | version | " + " | ".join(ATTACKERS) + " | best | target |",
                  "|" + "---|" * (len(ATTACKERS) + 5)]
        for before, after in zip(report["before"], report["after"]):
            for version, row in (("before", before), ("after", after)):
                cells = " | ".join(show(row["attackers"][a][measure]) for a in ATTACKERS)
                name, top = best(row, measure)
                goal = verdict(top[measure]) if (measure, version) == ("single", "after") else "-"
                lines.append(f"| {row['content']} | {row['severity']} | {version} | {cells} | "
                             f"{name} {top[measure]['rate']:.1%} | {goal} |")
    lines += ["", "### The price: how often a careful reader fails the first check", "",
              f"Misses each asked fact with a chance of {MISS:.0%}. A missed choice is guessed. "
              "The last columns give the chance that a name which was not missed is misspelled; "
              f"{MAIN_MISSPELLED:.0%} is the main figure.", "",
              "| handoffs | patient | version | questions | typed | no lucky guess | "
              + " | ".join(f"misspelled {c:.0%}" for c in MISSPELLED) + " |",
              "|" + "---|" * (6 + len(MISSPELLED))]
    for before, after in zip(report["before"], report["after"]):
        for version, row in (("before", before), ("after", after)):
            q = row["questions"]
            total = sum(v for k, v in q.items() if k != "per_check")
            typed = 1 - q.get("CHOICE", 0) / total
            cells = " | ".join(show(row["reader"][k])
                               for k in ("no luck", *(f"{c:.2f}" for c in MISSPELLED)))
            lines.append(f"| {row['content']} | {row['severity']} | {version} | "
                         f"{q['per_check']:.2f} | {typed:.0%} | {cells} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--raw", type=Path, help="play this version only and write its cells here")
    parser.add_argument("--name", default="typed")
    parser.add_argument("--before", type=Path, help="take 'before' from an earlier report")
    parser.add_argument("--seed", type=int, default=MASTER_SEED)
    parser.add_argument("--single", type=int, default=SINGLE)
    parser.add_argument("--all", type=int, default=ALL)
    parser.add_argument("--learning-seed", type=int, default=LEARNING_SEED)
    parser.add_argument("--learning-cases", type=int, default=LEARNING_CASES)
    parser.add_argument("--processes", type=int, default=3)
    parser.add_argument("--keep", default="", help="a new folder for finished cells, so that a "
                        "run that was stopped can go on; never use one twice for changed code")
    parser.add_argument("--minutes", type=float, help="stop after about this long; the same "
                        "command goes on from what --keep holds")
    parser.add_argument("--until", type=float, default=float("inf"), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.minutes:
        args.until = time.time() + 60 * args.minutes
    try:
        run(args)
    except (OutOfTime, subprocess.CalledProcessError) as stopped:
        if time.time() < args.until:
            raise
        print(f"stopped: {stopped}", file=sys.stderr)
        sys.exit(3)


def run(args: argparse.Namespace) -> None:
    here = (args.seed, args.single, args.all, (args.learning_seed, args.learning_cases),
            args.processes, args.keep, args.until)
    if args.raw:
        args.raw.write_text(json.dumps(play(*here)), encoding="utf-8")
        return
    before = (json.loads(args.before.read_text(encoding="utf-8"))["before"] if args.before
              else play_before(args))
    report = {"meta": meta(args.seed), "name": args.name, "before_commit": BEFORE,
              "single": args.single, "all": args.all,
              "learning": {"seed": args.learning_seed, "cases": args.learning_cases},
              "before": before, "after": play(*here)}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.name}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (args.out / f"{args.name}.md").write_text(markdown(report), encoding="utf-8")
    print(f"{args.name}: {len(report['after'])} cells -> {args.out / args.name}.json")


if __name__ == "__main__":
    main()
