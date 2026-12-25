"""Receiver check: plan questions about a handoff, take answers, decide pass or fail.

Pure. The random generator is passed in (use ``random.SystemRandom()`` in the service).
No function needs the clock. All wrong options, every answer that counts, and the
follow-up of every question are fixed when the check is built, so answering needs neither
the view nor a generator.

A question is answered by choosing one of four options, or exactly: by typing a name or a
dose, entering a time, or choosing a person (Amendment 2 in docs/EVALUATION.md). Typed
answers are marked by ``app.domain.answers``.

A service stores the records of ``records(state)`` as rows and rebuilds the state with
``restore(rows)``.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from random import Random
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

from app.domain import answers
from app.domain import check_pools as pools
from app.domain.types import (
    ALLERGY, CONTINGENCY, HAS_ALLERGIES, MEDICATION, NONE_KNOWN, STABLE, UNKNOWN, UNSTABLE,
    WATCHER, FactView, HandoffView, TaskView,
)

PENDING_TEST = "PENDING_TEST"
ILLNESS_SEVERITY = "ILLNESS_SEVERITY"
ALLERGY_STATUS = "ALLERGY_STATUS"
DEADLINE = "DEADLINE"
HIGH_RISK_KINDS = (ALLERGY, MEDICATION, CONTINGENCY, PENDING_TEST)
ALWAYS_KINDS = (ILLNESS_SEVERITY, ALLERGY_STATUS, DEADLINE)

# what the receiver enters: ``Question.answer_type``
CHOICE, NAME, DOSE, TIME, PERSON = "CHOICE", "NAME", "DOSE", "TIME", "PERSON"
_FORMS = {CHOICE: {"option_id"}, NAME: {"text"}, DOSE: {"amount", "unit"},
          TIME: {"local_time"}, PERSON: {"user_id"}}
# the kinds that can be asked by name, as ``answers`` calls them
_NAMED = {MEDICATION: answers.MEDICATION, ALLERGY: answers.ALLERGY, PENDING_TEST: answers.TEST}
_LOCAL_TIME = "%Y-%m-%dT%H:%M"
# one more exact question on a handoff with fewer than two medicines or allergies. Set to 1
# after the registered run missed its target (Amendment 2, experiments/results/typed.md)
EXTRA_WHEN_SHORT = 1

NOT_SURE = "I am not sure"
NOT_RECORDED = "Not recorded"

ACTION_LABELS = {"START": "Start", "STOP": "Stop", "INCREASE": "Increase dose",
                 "DECREASE": "Decrease dose", "HOLD": "Hold"}
SEVERITY_LABELS = {STABLE: "Stable", WATCHER: "Watcher", UNSTABLE: "Unstable"}
ALLERGY_SEVERITY_LABELS = {"MILD": "Mild", "MODERATE": "Moderate", "SEVERE": "Severe"}
PRIORITY_LABELS = {"LOW": "Low", "MEDIUM": "Medium", "HIGH": "High", "CRITICAL": "Critical"}
ALLERGY_STATUS_LABELS = {NONE_KNOWN: "No known allergies", HAS_ALLERGIES: "Allergies recorded",
                         UNKNOWN: "Allergy status unknown"}
_ASSESSMENT_PENDING = "Allergy testing pending"
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class CheckError(Exception):
    """A rejected answer or an unusable set of records."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class AskableFact:
    ref: str  # "facts[<id>]", "items[<id>]" or a handoff field name
    kind: str


@dataclass(frozen=True)
class Option:
    id: str
    text: str


@dataclass(frozen=True)
class Accepted:
    """One fact that makes a typed answer true."""
    ref: str
    text: str
    source_line: str


@dataclass(frozen=True)
class Entry:
    """What the receiver entered: the fields of one form, or ``not_sure``."""
    option_id: Optional[str] = None
    text: Optional[str] = None
    amount: Optional[str] = None
    unit: Optional[str] = None
    local_time: object = None  # a naive datetime, or text such as "2026-12-25T10:41"
    user_id: Optional[str] = None
    not_sure: bool = False


@dataclass(frozen=True)
class Question:
    id: str
    fact_ref: str
    kind: str
    field: str
    prompt: str
    options: Tuple[Option, ...]  # empty unless CHOICE
    correct_option_id: Optional[str]
    source_line: str  # after a miss, the line that was shown
    is_follow_up: bool = False
    answer_type: str = CHOICE
    accepted: Tuple[Accepted, ...] = ()  # typed questions: the own fact first
    due: Optional[datetime] = None  # TIME: naive UTC
    person_id: Optional[str] = None  # PERSON
    entry: Optional[Entry] = None
    is_correct: Optional[bool] = None
    follow_up: Optional["Question"] = None

    @property
    def answered(self) -> bool:
        return self.entry is not None

    @property
    def correct_text(self) -> str:
        if self.answer_type != CHOICE:
            return self.accepted[0].text
        return next(o.text for o in self.options if o.id == self.correct_option_id)


@dataclass(frozen=True)
class CheckState:
    questions: Tuple[Question, ...]  # the planned (first) questions, in asking order


@dataclass(frozen=True)
class AnswerOutcome:
    correct: bool
    source_line: Optional[str]  # only after a wrong answer


@dataclass(frozen=True)
class Result:
    passed: bool
    asked: int
    first_correct: int


# ---------------------------------------------------------------- text

def _clean(value) -> str:
    """One line of text; empty if there is nothing comparable in it."""
    if value is None:
        return ""
    text = " ".join(str(value).split())
    return text if normalise(text) else ""


@lru_cache(maxsize=8192)  # the pools are compared against every handoff
def normalise(text: str) -> str:
    """Lower-case words and numbers only, so "500mg" equals "500 MG."."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    tokens = re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+|[%<>+&]", text)
    return " ".join(
        (t.rstrip("0").rstrip(".") if "." in t else t) for t in tokens)


def contains(haystack: str, needle: str) -> bool:
    """Whole-token containment: "5 mg" is not in "25 mg"."""
    needle = normalise(needle)
    return bool(needle) and f" {needle} " in f" {normalise(haystack)} "


_DOSE = re.compile(r"^(\d+(?:\.\d+)?)(\s*)(mg|mcg|micrograms?|µg|μg|g|units?|ml|mmol|puffs?|tablets?)$",
                   re.IGNORECASE)
_UNITS = {"microgram": "mcg", "micrograms": "mcg", "µg": "mcg", "μg": "mcg", "unit": "units",
          "puff": "puffs", "tablet": "tablets"}
_MASS = {"g": 1000.0, "mg": 1.0, "mcg": 0.001}


def parse_dose(text: str):
    """(amount, spacing, unit as written, unit) or None."""
    match = _DOSE.match(re.sub(r"(?<=\d),(?=\d{3})", "", text.strip()))
    if not match:
        return None
    unit = match.group(3).lower()
    return float(match.group(1)), match.group(2), match.group(3), _UNITS.get(unit, unit)


def _dose_key(amount: float, unit: str):
    if unit in _MASS:
        return "mass", round(amount * _MASS[unit], 6)
    return unit, round(amount, 6)


def _alias_table(groups, spellings) -> dict:
    table = {normalise(word): index for index, group in enumerate(groups) for word in group}
    for spelling, shorthand in spellings.items():
        table[normalise(spelling)] = table[normalise(shorthand)]
    return table


_ROUTE_INDEX = _alias_table(pools.ROUTES, pools.ROUTE_SPELLINGS)
_FREQUENCY_INDEX = _alias_table(pools.FREQUENCIES, pools.FREQUENCY_SPELLINGS)


_CONCEPT_WORDS = tuple(tuple(f" {normalise(w)} " for w in group) for group in pools.CONCEPT_GROUPS)


def _concepts(text: str) -> set:
    haystack = f" {normalise(text)} "
    return {index for index, group in enumerate(_CONCEPT_WORDS)
            if any(word in haystack for word in group)}


def _words(text: str) -> set:
    return {w for w in normalise(text).split()
            if len(w) > 2 and w.isalpha() and w not in pools.STOPWORDS}


def _local(value: datetime, zone: tzinfo) -> datetime:
    """A naive UTC time as an aware time in ``zone``; in UTC if the zone cannot hold it."""
    aware = value.replace(tzinfo=timezone.utc)
    try:
        return aware.astimezone(zone)
    except (OverflowError, ValueError):
        return aware


def format_datetime(value: datetime, zone: tzinfo = timezone.utc) -> str:
    """"25 Dec 2026, 10:41 UTC+05:30", or "... UTC" when the offset is zero.

    ``value`` is naive UTC. The web app writes times the same way.
    """
    local = _local(value, zone)
    minutes = int(local.utcoffset().total_seconds() / 60)
    offset = ""
    if minutes:
        hours, rest = divmod(abs(minutes), 60)
        offset = f"{'-' if minutes < 0 else '+'}{hours:02d}:{rest:02d}"
    return f"{_format_date(local)}, {local:%H:%M} UTC{offset}"


def _format_date(value: datetime) -> str:
    return f"{value.day} {_MONTHS[value.month - 1]} {value.year}"


# ---------------------------------------------------------------- the view

def _value(fact: FactView, key: str) -> str:
    return _clean(fact.payload.get(key))


def _action(fact: FactView) -> str:
    return ACTION_LABELS.get(_value(fact, "action"), "")


def _facts(view: HandoffView, kind: str) -> List[FactView]:
    required = {MEDICATION: ("drug",), ALLERGY: ("substance",),
                CONTINGENCY: ("condition", "action")}[kind]
    found = [f for f in view.facts if f.kind == kind and all(_value(f, k) for k in required)]
    if kind == MEDICATION:
        found = [f for f in found if _action(f)]
    return found


def _pending_tests(view: HandoffView) -> List[TaskView]:
    return [t for t in view.tasks
            if t.item_type == "LAB_TEST" and not t.done and _clean(t.title)]


def budget(view: HandoffView) -> int:
    if view.illness_severity == UNSTABLE or view.priority == "CRITICAL":
        return 4
    return 3 if view.illness_severity == WATCHER else 2


def askable_facts(view: HandoffView) -> List[AskableFact]:
    facts = [AskableFact(f"facts[{f.id}]", kind)
             for kind in (ALLERGY, MEDICATION, CONTINGENCY) for f in _facts(view, kind)]
    facts += [AskableFact(f"items[{t.id}]", PENDING_TEST) for t in _pending_tests(view)]
    facts += [AskableFact("illness_severity", ILLNESS_SEVERITY),
              AskableFact("allergy_status", ALLERGY_STATUS),
              AskableFact("follow_up_deadline", DEADLINE)]
    return list({f.ref: f for f in facts}.values())


def _find(view: HandoffView, ref: str):
    if ref.startswith("facts["):
        return next(f for f in view.facts if f"facts[{f.id}]" == ref)
    if ref.startswith("items["):
        return next(t for t in view.tasks if f"items[{t.id}]" == ref)
    return None


def source_line(view: HandoffView, fact_ref: str, field: str = "",
                zone: tzinfo = timezone.utc) -> str:
    """The one rendering of a fact. The web app's wording must match it.

    ``field`` only matters for ``illness_severity``, where "priority" has its own line.
    """
    if fact_ref == "illness_severity":
        if field == "priority":
            return f"Priority: {PRIORITY_LABELS.get(view.priority, view.priority)}"
        return f"Illness severity: {SEVERITY_LABELS.get(view.illness_severity, NOT_RECORDED)}"
    if fact_ref == "allergy_status":
        status = ALLERGY_STATUS_LABELS.get(view.allergy_status, ALLERGY_STATUS_LABELS[UNKNOWN])
        return f"Allergy status: {status}; allergies listed: {_allergy_count(view)}"
    if fact_ref == "follow_up_deadline":
        due = view.follow_up_deadline
        return f"Follow-up deadline: {format_datetime(due, zone) if due else NOT_RECORDED}"
    record = _find(view, fact_ref)
    if isinstance(record, TaskView):
        due = format_datetime(record.due_date, zone) if record.due_date else NOT_RECORDED
        owner = _clean(record.owner_label) or NOT_RECORDED
        return f"Pending test: {_clean(record.title)}; due: {due}; owner: {owner}"
    if record.kind == MEDICATION:
        parts = [f"Medication: {_action(record)} {_value(record, 'drug')}"]
        parts += [_value(record, k) for k in ("dose", "route", "frequency") if _value(record, k)]
        line = ", ".join(parts)
        reason = _value(record, "reason")
        return f"{line}; reason: {reason}" if reason else line
    if record.kind == ALLERGY:
        line = f"Allergy: {_value(record, 'substance')}"
        if _value(record, "reaction"):
            line += f"; reaction: {_value(record, 'reaction')}"
        severity = ALLERGY_SEVERITY_LABELS.get(_value(record, "severity"))
        return f"{line}; severity: {severity}" if severity else line
    return f"Contingency: if {_value(record, 'condition')}, then {_value(record, 'action')}"


def _allergy_count(view: HandoffView) -> str:
    count = len(_facts(view, ALLERGY))
    return "None" if count == 0 else (str(count) if count < 3 else "3 or more")


def _blob(view: HandoffView) -> str:
    """Every piece of free text the receiver can read in this handoff."""
    parts = [view.summary, view.medication_notes, view.pending_test_notes, view.additional_notes]
    for fact in view.facts:
        parts += [str(v) for v in fact.payload.values() if v is not None]
    for task in view.tasks:
        parts += [task.title, task.description]
    return " | ".join(p for p in parts if p)


# ---------------------------------------------------------------- wrong options

def _match_case(candidate: str, correct: str) -> str:
    if correct[:1].islower():
        return " ".join(w if sum(c.isupper() for c in w) > 1 or w == "C" else w.lower()
                        for w in candidate.split())
    if correct[:1].isupper():
        return candidate[:1].upper() + candidate[1:]
    return candidate


def _style(text: str) -> tuple:
    return (bool(re.search(r"[<>=/+,;()&?]", text)),
            bool(re.search(r"\b[A-Z]{2,4}s?\b", text)),
            min(len(text.split()), 7) // 2)


def _pick(rng: Random, candidates: Sequence[str], correct: str,
          nearest: int = 8) -> Optional[List[str]]:
    """Three candidates among those written most like the right answer."""
    if len(candidates) < 3:
        return None
    shape = _style(correct)

    def distance(candidate):
        other = _style(candidate)
        return (2 * (other[0] != shape[0]) + 2 * (other[1] != shape[1])
                + abs(other[2] - shape[2]), abs(len(candidate) - len(correct)))

    return rng.sample(sorted(candidates, key=distance)[:nearest], 3)


def _from_pool(rng: Random, pool: Sequence[str], correct: str, blob: str,
               related: Iterable[str] = (), nearest: int = 8) -> Optional[List[str]]:
    """Pool entries that nothing in the handoff could make true."""
    concepts = _concepts(blob) | _concepts(correct)
    words = _words(blob) | _words(correct)
    for text in related:
        words |= _words(text)
    usable = [c for c in pool
              if not contains(blob, c) and normalise(c) != normalise(correct)
              and not contains(correct, c) and not contains(c, correct)
              and not (_concepts(c) & concepts) and not (_words(c) & words)]
    chosen = _pick(rng, usable, correct, nearest)
    return None if chosen is None else [_match_case(c, correct) for c in chosen]


_THRESHOLD = re.compile(r"(?<![\w./:-])\d+(?:\.\d+)?(?![\w:-]|\.\d)")


def _wrong_numbers(rng: Random, correct: str, blob: str,
                   related: Sequence[str]) -> Optional[List[str]]:
    """The same sentence with another number, when it holds exactly one threshold or amount."""
    found = list(_THRESHOLD.finditer(correct))
    if len(found) != 1:
        return None
    start, end = found[0].span()
    text = found[0].group()
    value = float(text)
    rest = correct[end:]
    if not 0 < value <= 1e6 or (value == 1 and re.match(r"\s*[A-Za-z]", rest)):  # "1 unit"
        return None
    if value >= 1000 and not re.match(r"\s*(ml|mg|mcg|g|l|units?)\b", rest):  # a phone number
        return None
    over = re.match(r"/(\d+)", correct[end:])
    top = float(over.group(1)) if over else (
        100.0 if re.match(r"\s*(%|percent)", rest) else None)
    if re.search(r"\bgcs\b", correct, re.IGNORECASE):
        top = 15.0
    decimals = len(text.partition(".")[2])
    temperature = 34 <= value <= 43 and re.search(r"temp|fever|degree|\d\s*c\b", correct,
                                                  re.IGNORECASE)
    if decimals:
        steps = [0.5, 1.0]
    elif temperature:
        steps = [1]
    else:  # the roundest step the value sits on, so that no option looks rounder than it
        band = next(b for limit, b in ((12, (1,)), (30, (2, 5)), (60, (2, 5, 10)),
                                       (150, (2, 5, 10)), (400, (10, 25, 50)),
                                       (1e7, (50, 100, 500))) if value <= limit)
        steps = [max((s for s in band if value % s == 0), default=1)]
    ranks = rng.sample(range(4), 4)
    for rank in ranks:
        for step in rng.sample(steps, len(steps)):
            values = [value + step * (i - rank) for i in range(4) if i != rank]
            if any(v <= 0 or (top is not None and v > top) for v in values):
                continue
            texts = [f"{correct[:start]}{v:.{decimals}f}{correct[end:]}" for v in values]
            if not any(contains(blob, t) or any(contains(r, t) for r in related)
                       for t in texts):
                return texts
    return None


def _wrong_coded(rng: Random, table: dict, groups, correct: str,
                 true_values: Sequence[str], blob: str) -> Optional[List[str]]:
    """Route and frequency: only asked for recognised values, answered in the same style."""
    index = table.get(normalise(correct))
    if index is None:
        return None
    style = 0 if len(correct) <= 4 else 1
    taken = {table.get(normalise(v)) for v in true_values} | {index}
    if table is _FREQUENCY_INDEX:  # q8h is three times daily; at night is once daily
        for pair in (("TDS", "q8h"), ("QDS", "q6h"), ("OD", "ON")):
            both = {table[normalise(v)] for v in pair}
            if both & taken:
                taken |= both
    usable = [group[style] for i, group in enumerate(groups)
              if i not in taken and not any(contains(blob, word) for word in group)]
    chosen = _pick(rng, usable, correct)
    return None if chosen is None else [_match_case(c, correct) for c in chosen]


def _minute(value: datetime) -> datetime:
    return value.replace(second=0, microsecond=0)


def _shift(base: datetime, delta: timedelta) -> Optional[datetime]:
    try:
        return base + delta
    except OverflowError:
        return None


# ---------------------------------------------------------------- questions

def _fields(view: HandoffView, fact: AskableFact) -> List[str]:
    if fact.kind == ILLNESS_SEVERITY:
        return ["severity", "priority"]
    if fact.kind == ALLERGY_STATUS:
        return ["status", "count"]
    if fact.kind == DEADLINE:
        return ["due"]
    if fact.kind == MEDICATION:
        return ["drug", "action", "dose", "route", "frequency", "reason"]
    if fact.kind == ALLERGY:
        return ["substance", "reaction", "severity"]
    if fact.kind == CONTINGENCY:
        return ["condition", "action"]
    return ["title", "due_date", "owner"]


@dataclass(frozen=True)
class _Typed:
    """A question answered exactly, before it has an id."""
    answer_type: str
    prompt: str
    accepted: Tuple[Accepted, ...]
    due: Optional[datetime] = None
    person_id: Optional[str] = None


def _askable(field: str, written: str) -> bool:
    """Can be asked by name, and what is written passes as its own answer."""
    return answers.askable_name(field, written) and answers.same_name(field, written, written)


def _named(view: HandoffView, ref: str, field: str, records: Sequence, name_field: str,
           value, zone: tzinfo) -> Optional[Tuple[Accepted, ...]]:
    """Every record whose name answers the question, the one ``ref`` points at first. None if
    one of them cannot be typed: whoever entered that one would be told it is wrong."""
    if not all(_askable(name_field, value(r)) for r in records):
        return None
    prefix = "items" if ref.startswith("items[") else "facts"
    found = []
    for record in sorted(records, key=lambda r: f"{prefix}[{r.id}]" != ref):
        other = f"{prefix}[{record.id}]"
        found.append(Accepted(other, value(record), source_line(view, other, field, zone)))
    return tuple(found)


def _exact(view: HandoffView, ref: str, field: str, answer_type: str, prompt: str, text: str,
           zone: tzinfo, due: Optional[datetime] = None,
           person_id: Optional[str] = None) -> _Typed:
    """A typed question with one fact behind it."""
    fact = Accepted(ref, text, source_line(view, ref, field, zone))
    return _Typed(answer_type, prompt, (fact,), due, person_id)


def _time(view: HandoffView, ref: str, field: str, prompt: str, due: datetime,
          zone: tzinfo) -> Optional[_Typed]:
    """None for a time at the edge of the calendar, which could not be entered."""
    entered = _local(due, zone).replace(tzinfo=None, second=0, microsecond=0)
    if not answers.same_time(due, entered, zone):
        return None
    return _exact(view, ref, field, TIME, prompt, format_datetime(due, zone), zone, due=due)


_CHANGES = {"Start": "to be started", "Stop": "to be stopped",
            "Increase dose": "to have its dose increased",
            "Decrease dose": "to have its dose decreased", "Hold": "to be held"}


def _by_reason(view: HandoffView, record: FactView, zone: tzinfo) -> Optional[_Typed]:
    """"Which medication is to be started because of ...?", unless the reason names one."""
    reason = _value(record, "reason").rstrip(". ")
    peers = _facts(view, MEDICATION)
    if not reason or not _askable(answers.MEDICATION, _value(record, "drug")) or any(
            contains(reason, _value(f, "drug"))
            or _names(reason, answers.MEDICATION, _value(f, "drug")) for f in peers):
        return None
    same = [f for f in peers if _action(f) == _action(record)
            and normalise(_value(f, "reason").rstrip(". ")) == normalise(reason)]
    accepted = _named(view, f"facts[{record.id}]", "reason", same, answers.MEDICATION,
                      lambda f: _value(f, "drug"), zone)
    prompt = f"Which medication is {_CHANGES[_action(record)]} because of \"{reason}\"?"
    return accepted and _Typed(NAME, prompt, accepted)


def _draft(view: HandoffView, fact: AskableFact, field: str, rng: Random, blob: str,
           zone: tzinfo):
    """(prompt, correct text, three wrong texts), a ``_Typed``, or None if this cannot
    be asked."""
    if fact.kind == ILLNESS_SEVERITY:
        if field == "priority":
            correct = PRIORITY_LABELS.get(view.priority)
            if not correct:
                return None
            return ("Which priority is this handoff marked with?", correct,
                    [v for v in PRIORITY_LABELS.values() if v != correct])
        correct = SEVERITY_LABELS.get(view.illness_severity, NOT_RECORDED)
        options = list(SEVERITY_LABELS.values())
        if correct == NOT_RECORDED:
            wrong = options
        else:
            extra = [e for e in pools.EXTRA_SEVERITIES
                     if e != PRIORITY_LABELS.get(view.priority)]
            wrong = [v for v in options if v != correct] + [rng.choice(extra)]
        return "How ill is this patient marked as being?", correct, wrong

    if fact.kind == ALLERGY_STATUS:
        if field == "count":
            correct = _allergy_count(view)
            return ("How many allergies are listed for this patient?", correct,
                    [v for v in ("None", "1", "2", "3 or more") if v != correct])
        correct = ALLERGY_STATUS_LABELS.get(view.allergy_status, ALLERGY_STATUS_LABELS[UNKNOWN])
        return ("What is this patient's allergy status?", correct,
                [v for v in (*ALLERGY_STATUS_LABELS.values(), _ASSESSMENT_PENDING)
                 if v != correct])

    if fact.kind == DEADLINE:
        due = view.follow_up_deadline
        prompt = "When is the follow-up deadline?"
        if due is None:
            return prompt, NOT_RECORDED, ["Within 6 hours", "Within 12 hours",
                                          "Within 24 hours"]
        return _time(view, fact.ref, field, prompt, due, zone)

    record = _find(view, fact.ref)
    if fact.kind == PENDING_TEST:
        title = _clean(record.title)
        same = [t for t in view.tasks if normalise(t.title or "") == normalise(title)]
        if field == "title":
            accepted = _named(view, fact.ref, field, _pending_tests(view), answers.TEST,
                              lambda t: _clean(t.title), zone)
            return accepted and _Typed(NAME, "Which test is still pending?", accepted)
        # one answer only: two tests of this name that differ cannot be told apart
        if field == "due_date":
            if record.due_date is None or len(
                    {_minute(t.due_date) for t in same if t.due_date}) > 1:
                return None
            return _time(view, fact.ref, field, f"When is the pending test \"{title}\" due?",
                         record.due_date, zone)
        owner = _clean(record.owner_label)
        if (not owner or not record.owner_id or not record.owner_active
                or record.owner_id == view.receiver_id  # they took it after an earlier accept
                or any(t.owner_id not in (None, record.owner_id) for t in same)):
            return None
        return _exact(view, fact.ref, field, PERSON, f"Who owns the pending test \"{title}\"?",
                      owner, zone, person_id=record.owner_id)

    peers = _facts(view, fact.kind)
    if fact.kind == MEDICATION:
        if field == "reason":
            return _by_reason(view, record, zone)
        drug = _value(record, "drug")
        same = [f for f in peers if normalise(_value(f, "drug")) == normalise(drug)]
        if field != "drug" and len({normalise(_action(f) if field == "action"
                                              else _value(f, field)) for f in same}) > 1:
            return None
        correct = _action(record) if field == "action" else _value(record, field)
        stopped = _action(record) in ("Stop", "Hold")
        if field == "drug":
            prompt = f"Which medication is {_CHANGES[_action(record)]}?"
            if _askable(answers.MEDICATION, drug):
                accepted = _named(view, fact.ref, field,
                                  [f for f in peers if _action(f) == _action(record)],
                                  answers.MEDICATION, lambda f: _value(f, "drug"), zone)
                return accepted and _Typed(NAME, prompt, accepted)
            wrong = _from_pool(rng, pools.DRUGS, correct, blob)
        elif field == "action":
            true = {_action(f) for f in same}
            wrong = rng.sample([v for v in ACTION_LABELS.values() if v not in true], 3) \
                if len(ACTION_LABELS) - len(true) >= 3 else None
            prompt = f"What is the planned change for {drug}?"
        elif not correct:
            return None
        elif field == "dose":
            if not answers.askable_dose(correct):
                return None
            return _exact(view, fact.ref, field, DOSE, f"What dose of {drug} is written?",
                          correct, zone)
        else:
            table, groups = ((_ROUTE_INDEX, pools.ROUTES) if field == "route"
                             else (_FREQUENCY_INDEX, pools.FREQUENCIES))
            wrong = _wrong_coded(rng, table, groups, correct,
                                 [_value(f, field) for f in same], blob)
            if stopped:  # nothing is to be given: ask what is written
                prompt = (f"Which route is written for {drug}?" if field == "route"
                          else f"What frequency is written for {drug}?")
            else:
                prompt = (f"By which route is {drug} to be given?" if field == "route"
                          else f"How often is {drug} to be given?")
    elif fact.kind == ALLERGY:
        substance = _value(record, "substance")
        correct = _value(record, field)
        if field == "substance":
            prompt = "What is this patient recorded as allergic to?"
            if _askable(answers.ALLERGY, substance):
                accepted = _named(view, fact.ref, field, peers, answers.ALLERGY,
                                  lambda f: _value(f, "substance"), zone)
                return accepted and _Typed(NAME, prompt, accepted)
            # wide, so that a short word is not always among short foods
            wrong = _from_pool(rng, pools.ALLERGENS, correct, blob, nearest=24)
            prompt = "Which of these is recorded as an allergy for this patient?"
        elif field == "reaction":
            if not correct:
                return None
            wrong = _from_pool(rng, pools.REACTIONS, correct, blob)
            prompt = f"What reaction is recorded for the {substance} allergy?"
        else:
            correct = ALLERGY_SEVERITY_LABELS.get(correct, NOT_RECORDED)
            same = {ALLERGY_SEVERITY_LABELS.get(_value(f, "severity"), NOT_RECORDED)
                    for f in peers
                    if normalise(_value(f, "substance")) == normalise(substance)}
            options = (*ALLERGY_SEVERITY_LABELS.values(), NOT_RECORDED)
            wrong = [v for v in options if v != correct] if len(same) == 1 else None
            prompt = f"What severity is recorded for the {substance} allergy?"
    else:
        correct = _value(record, field)
        related = [_value(f, field) for f in peers]
        if field == "condition":
            wrong = (_wrong_numbers(rng, correct, blob, related)
                     or _from_pool(rng, pools.CONDITIONS, correct, blob, related))
            prompt = (f"In the contingency plan, which situation is written for this step: "
                      f"\"{_value(record, 'action')}\"?")
        else:
            wrong = (_wrong_numbers(rng, correct, blob, related)
                     or _from_pool(rng, pools.ACTIONS, correct, blob, related))
            prompt = (f"In the contingency plan, what should be done if "
                      f"\"{_value(record, 'condition')}\"?")
    return None if wrong is None else (prompt, correct, wrong)


def _new_id(rng: Random) -> str:
    return f"{rng.getrandbits(64):016x}"


# the generator that chooses the wrong options of one (fact_ref, field)
OptionRng = Callable[[str, str], Random]


def _build(view, fact, field, rng, blob, option_rng: Optional[OptionRng] = None,
           is_follow_up=False, zone: tzinfo = timezone.utc) -> Optional[Question]:
    draft = _draft(view, fact, field, option_rng(fact.ref, field) if option_rng else rng, blob,
                   zone)
    if draft is None:
        return None
    if isinstance(draft, _Typed):
        return Question(
            id=_new_id(rng), fact_ref=fact.ref, kind=fact.kind, field=field,
            prompt=draft.prompt, options=(), correct_option_id=None,
            source_line=draft.accepted[0].source_line, is_follow_up=is_follow_up,
            answer_type=draft.answer_type, accepted=draft.accepted, due=draft.due,
            person_id=draft.person_id)
    prompt, correct, wrong = draft
    correct, *wrong = [t.rstrip(". ") or t for t in (correct, *wrong)]  # a full stop stands out
    if len({normalise(t) for t in (correct, *wrong, NOT_SURE)}) != 5:
        return None
    options = [Option(_new_id(rng), text) for text in (correct, *wrong)]
    correct_id = options[0].id
    rng.shuffle(options)
    options.append(Option(_new_id(rng), NOT_SURE))
    return Question(
        id=_new_id(rng), fact_ref=fact.ref, kind=fact.kind, field=field, prompt=prompt,
        options=tuple(options), correct_option_id=correct_id,
        source_line=source_line(view, fact.ref, field, zone), is_follow_up=is_follow_up)


# the fields whose wrong options may come from a pool, while the true one is free wording
_POOLED = {
    (MEDICATION, "drug"): pools.DRUGS,
    (ALLERGY, "substance"): pools.ALLERGENS,
    (ALLERGY, "reaction"): pools.REACTIONS,
    (CONTINGENCY, "condition"): pools.CONDITIONS,
    (CONTINGENCY, "action"): pools.ACTIONS,
}


@lru_cache(maxsize=None)
def _pool_texts(kind: str, field: str) -> frozenset:
    return frozenset(map(normalise, _POOLED.get((kind, field), ())))


def _stands_out(question: Question) -> bool:
    """The right answer is the only option that is not in the pool, so whoever knows the
    pools can pick it without having read the handoff."""
    if question.answer_type != CHOICE:
        return False
    pool = _pool_texts(question.kind, question.field)
    return (normalise(question.correct_text) not in pool
            and all(normalise(o.text) in pool for o in question.options
                    if o.id != question.correct_option_id and o.text != NOT_SURE))


# ---------------------------------------------------------------- what a text gives away

_ACTION_WORDS = {"started": "Start", "stopped": "Stop", "increased": "Increase dose",
                 "decreased": "Decrease dose", "held": "Hold"}
_DOSES_IN = re.compile(r"([0-9][0-9.,]*)\s*(micrograms?|mcg|µg|μg|mg|g|units?|ml|mmol|puffs?|"
                       r"tablets?)(?![a-z])", re.IGNORECASE)
_ANOTHER = "Name another "


@lru_cache(maxsize=8192)
def _name_words(field: str, text: str) -> str:
    return f" {' '.join(answers._words(field, answers._plain(text)))} "


def _names(text: str, field: str, written: str) -> bool:
    """Whether the text holds this name as a receiver would type it, under any listed name."""
    words = _name_words(field, text)
    return any(f" {' '.join(name)} " in words
               for part in answers._written_parts(field, written)
               for name in (part, *answers._table(field).get("".join(part), ())))


@lru_cache(maxsize=1024)
def _times_near(due: datetime, zone: tzinfo) -> Tuple[str, ...]:
    """Every written time that would pass as ``due``."""
    near = (_shift(_minute(due), timedelta(minutes=m)) for m in range(-30, 31))
    return tuple(format_datetime(t, zone) for t in near if t is not None)


def _says(text: str, question: Question, zone: tzinfo) -> bool:
    """Whether somebody who has read ``text`` can answer the question."""
    if question.answer_type == NAME:
        return any(contains(text, a.text) or _names(text, _NAMED[question.kind], a.text)
                   for a in question.accepted)
    if contains(text, question.correct_text):
        return True
    if question.answer_type == DOSE:  # "0.5 g" gives "500 mg" away
        return any(answers.same_dose(question.correct_text, amount.rstrip(".,"), unit)
                   for amount, unit in _DOSES_IN.findall(text))
    if question.answer_type == TIME:
        return any(contains(text, t) for t in _times_near(question.due, zone))
    return False


def _shown_by_prompt(question: Question) -> str:
    """The prompt, plus what its wording implies."""
    if question.kind == MEDICATION and question.field in ("drug", "reason"):
        found = re.search(r"is to (?:be|have its dose) (started|stopped|increased|decreased|held)",
                          question.prompt)
        if found:
            return f"{question.prompt} | {_ACTION_WORDS[found[1]]}"
    return question.prompt


def shown_text(questions: Iterable, view: Optional[HandoffView] = None,
               zone: tzinfo = timezone.utc) -> str:
    """What a receiver has read by being asked these: each prompt, and the source line of
    each one answered wrongly. Takes anything with the fields of a stored question.

    With ``view`` those lines are also written in ``zone``, so that a time read in an
    earlier check's zone is still known as read.
    """
    parts = []
    for question in questions:
        parts.append(_shown_by_prompt(question))
        if question.is_correct is False:
            parts.append(question.source_line)
            if view is not None:  # the line shown may be that of another accepted fact
                ref = next((a.ref for a in getattr(question, "accepted", None) or ()
                            if a.source_line == question.source_line), question.fact_ref)
                parts.append(source_line(view, ref, question.field, zone))
    return " | ".join(parts)


# ---------------------------------------------------------------- planning

def _another(question: Question) -> str:
    """The prompt for a second name of the kind ``question`` asks for."""
    if question.kind == ALLERGY:
        return f"{_ANOTHER}allergy recorded for this patient."
    if question.kind == PENDING_TEST:
        return f"{_ANOTHER}test that is still pending."
    return f"{_ANOTHER}medication that is {question.prompt[len('Which medication is '):-1]}."


def _partner(old: Question, new: Question) -> bool:
    """``new`` asks for another name than ``old`` did, so what ``old`` showed no longer counts."""
    return (new.prompt.startswith(_ANOTHER) and old.answer_type == NAME
            and old.field != "reason" and new.prompt == _another(old))


def _gives_away(question: Question, other: Question, zone: tzinfo) -> bool:
    return _says(_shown_by_prompt(question), other, zone)


def _lines(question: Question) -> Sequence[str]:
    """The lines a miss on this question can show."""
    if question.prompt.startswith(_ANOTHER):
        return [a.source_line for a in question.accepted]
    return [question.source_line]


def _options_say(old: Question, new: Question, zone: tzinfo) -> bool:
    """Whether an option on screen names what is to be typed later, as "Give furosemide" does."""
    return new.answer_type != CHOICE and _says(" | ".join(o.text for o in old.options), new, zone)


def _compatible(new: Question, chosen: Sequence[Question], zone: tzinfo) -> bool:
    """Whether ``new`` can be asked after ``chosen``, going by the prompts and options."""
    if _gives_away(new, new, zone):
        return False
    for old in chosen:
        # an allergy question says that there are allergies
        if {new.kind, old.kind} == {ALLERGY, ALLERGY_STATUS}:
            return False
        if new.prompt == old.prompt or _gives_away(old, new, zone) or _options_say(old, new, zone):
            return False
        # a later prompt may name what was typed before, but not what was chosen from options
        if old.answer_type == CHOICE and _gives_away(new, old, zone):
            return False
    return True


def _source_lines_safe(new: Question, chosen: Sequence[Question], zone: tzinfo) -> bool:
    """A line shown after a miss should not answer a question still to come."""
    return not any(_says(line, new, zone)
                   for old in chosen if not _partner(old, new) for line in _lines(old))


def _as_another(new: Question, chosen: Sequence[Question]) -> Optional[Question]:
    """``new`` as it is asked after ``chosen``: "Name another ..." if its name question has
    been asked already, or None if there is no other name to ask for."""
    if new.answer_type != NAME or new.field == "reason":
        return new
    first = next((q for q in chosen if q.answer_type == NAME and q.prompt == new.prompt), None)
    if first is None:
        return new
    field, own = _NAMED[new.kind], new.accepted[0].text
    if (answers.same_name(field, first.accepted[0].text, own)
            # its own name may have been typed already, at a question by reason
            or any(_NAMED.get(q.kind) == field and q is not first and q.answer_type == NAME
                   and any(answers.same_name(field, a.text, own) for a in q.accepted)
                   for q in chosen)
            or all(_names(first.source_line, field, a.text) for a in new.accepted)):
        return None
    return replace(new, prompt=_another(new))


def _sequence(questions: Sequence[Question], zone: tzinfo,
              safe: bool) -> Optional[List[Question]]:
    """The questions as asked in this order, or None if the order does not work."""
    chosen: List[Question] = []
    for draft in questions:
        question = _as_another(draft, chosen)
        if (question is None or not _compatible(question, chosen, zone)
                or (safe and not _source_lines_safe(question, chosen, zone))):
            return None
        chosen.append(question)
    return chosen


def _leads(question) -> bool:
    """Lists show deadlines and tests before a check starts, so these come first."""
    return question.kind in (MEDICATION, ALLERGY)


def _is_exact(question: Question) -> bool:
    """Counts as one of the two exact questions. A person or a name by reason does not."""
    return question.answer_type in (NAME, DOSE, TIME) and question.field != "reason"


def _two_exact(pool: Sequence[Question], zone: tzinfo, safe: bool) -> Optional[List[Question]]:
    """The first two of ``pool``, in order of preference, about two facts, that can be asked."""
    for i, first in enumerate(pool):
        for second in pool[i + 1:]:
            if second.fact_ref == first.fact_ref:
                continue
            orders = [(first, second)]
            if _leads(second) or not _leads(first):
                orders.append((second, first))
            for order in orders:
                found = _sequence(order, zone, safe)
                if found:
                    return found
    return None


def _ordered(facts: Sequence[AskableFact], asked: dict, rng: Random,
             taken: Sequence[str] = (), plan_first: bool = False) -> List[AskableFact]:
    """High-risk first, one of each kind first, unasked before asked, otherwise random.

    ``taken``: the kinds chosen already. ``plan_first``: a contingency goes before all.
    """
    shuffled = list(facts)
    rng.shuffle(shuffled)
    kinds = list(HIGH_RISK_KINDS + ALWAYS_KINDS)
    rng.shuffle(kinds)
    # asked only when there is no allergy to ask about, so "none" is nearly always right
    kinds.sort(key=lambda k: k == ALLERGY_STATUS)
    shuffled.sort(key=lambda f: asked.get(f.ref, 0))
    seen = Counter(taken)
    keys = {}
    for fact in shuffled:
        turn = seen[fact.kind]
        seen[fact.kind] += 1
        high = fact.kind in HIGH_RISK_KINDS
        if plan_first and fact.kind == CONTINGENCY and turn == 0:
            turn = -1
        keys[fact.ref] = (0 if high else 1, turn if high else 0,
                          asked.get(fact.ref, 0), kinds.index(fact.kind))
    return sorted(shuffled, key=lambda f: keys[f.ref])


# fields a receiver can often answer unread: the budget shows the severity, the sender owns new
# tasks, and a drug's route is mostly ordinary clinical knowledge
_WEAK_FIELDS = {(ILLNESS_SEVERITY, "severity"), (PENDING_TEST, "owner"), (MEDICATION, "route")}


def _rank(question: Question) -> int:
    """Exact, then a name by reason (only where the plain form will not do), then a choice;
    weak fields last."""
    if (question.kind, question.field) in _WEAK_FIELDS:
        return 3
    if question.field == "reason":
        return 1
    return 0 if _is_exact(question) else 2


def _field_order(view, fact, asked_fields: dict, rng: Random) -> List[str]:
    fields = _fields(view, fact)
    rng.shuffle(fields)
    return sorted(fields, key=lambda f: asked_fields.get((fact.ref, f), 0))


def build_check(view: HandoffView, rng: Random,
                history: Iterable[Tuple[str, str]] = (),
                option_rng: Optional[OptionRng] = None,
                shown: str = "",
                zone: tzinfo = timezone.utc) -> Tuple[Question, ...]:
    """The planned questions, each carrying its follow-up (or None).

    First two exact questions about two facts, medicines and allergies before tests by name
    and times; the other places go by ``_ordered``.

    ``history``: (fact_ref, field) pairs already asked on this content.
    ``option_rng``: a fresh, repeatable generator per question, so that every check offers
    the same texts for it. Without it the right answer is the one that keeps coming back.
    ``shown``: what earlier checks on this content put on screen (``shown_text``). A
    question it already answers is asked only when the budget cannot be filled otherwise.
    """
    def burnt(question: Question) -> bool:
        return bool(shown) and _says(shown, question, zone)

    asked_fields = Counter(history)
    asked = Counter(ref for ref, _ in asked_fields.elements())
    blob = _blob(view)
    facts = _ordered(askable_facts(view), asked, rng)
    built = {}

    def drafts(fact: AskableFact) -> List[Question]:
        """Every question this fact allows, the preferred first."""
        if fact.ref not in built:
            found = [_build(view, fact, field, rng, blob, option_rng, zone=zone)
                     for field in _field_order(view, fact, asked_fields, rng)]
            built[fact.ref] = sorted(filter(None, found), key=lambda q: (
                asked_fields[(fact.ref, q.field)], _rank(q)))
        return built[fact.ref]

    exact = [q for fact in facts for q in drafts(fact) if _is_exact(q)]
    turn = {fact.ref: i for i, fact in enumerate(rng.sample(facts, len(facts)))}
    # medicines and allergies, then tests by name, then times; within each, unasked first
    exact.sort(key=lambda q: (0 if _leads(q) else 1 if q.answer_type == NAME else 2,
                              asked[q.fact_ref], turn[q.fact_ref],
                              asked_fields[(q.fact_ref, q.field)], q.answer_type == DOSE))

    limit = budget(view)
    chosen: List[Question] = []
    # a question already answered on screen is better than only one exact question
    for allowed, safe in ((False, True), (False, False), (True, True), (True, False)):
        chosen = _two_exact([q for q in exact if allowed or not burnt(q)], zone, safe) or []
        if chosen:
            break
    else:
        chosen = [q for q in exact if not burnt(q) and _compatible(q, (), zone)][:1]

    spent: List[Question] = []

    def pick(fact: AskableFact, before: Sequence[Question]) -> Optional[Question]:
        fallback = telling = None
        for draft in drafts(fact):
            question = _as_another(draft, before)
            if question is None or not _compatible(question, before, zone):
                continue
            if burnt(question):
                spent.append(draft)
                continue
            if _stands_out(question):  # only if the fact has no other question
                telling = telling or question
                continue
            if _source_lines_safe(question, before, zone):
                return question
            fallback = fallback or question
        # keep the fact in its place even if an earlier line repeats its answer
        return fallback or telling

    # the first question is about a medicine or an allergy, if a place is left for one
    if len(chosen) < limit and not any(map(_leads, chosen)):
        for fact in filter(_leads, facts):
            question = pick(fact, ())
            sequence = question and _sequence([question, *chosen], zone, safe=False)
            if sequence:
                chosen = sequence
                break

    refs = {q.fact_ref for q in chosen}
    kinds = [q.kind for q in chosen]
    rest = _ordered([f for f in facts if f.ref not in refs], asked, rng, kinds,
                    plan_first=limit >= 4 and CONTINGENCY not in kinds)
    held: List[Question] = []
    for fact in rest:
        if len(chosen) >= limit:
            break
        question = pick(fact, chosen)
        if question is None:
            continue
        # a time or a status that a line shows already gives its place to another fact
        if (question.kind in ALWAYS_KINDS
                and not _source_lines_safe(question, chosen, zone)):
            held.append(question)
        else:
            chosen.append(question)
    for question in held:  # unless there is no other
        if len(chosen) < limit and _compatible(question, chosen, zone):
            chosen.append(question)
    for draft in spent:  # better a question already answered on screen than too few
        question = _as_another(draft, chosen)
        if (len(chosen) < limit and question
                and question.fact_ref not in {q.fact_ref for q in chosen}
                and _compatible(question, chosen, zone)):
            chosen.append(question)

    if EXTRA_WHEN_SHORT and len(_facts(view, MEDICATION) + _facts(view, ALLERGY)) < 2:
        refs = {q.fact_ref for q in chosen}
        fields = {(q.fact_ref, q.field) for q in chosen}
        # a fact not asked yet before another field of one, such as the dose after the name
        for draft in sorted(exact, key=lambda q: (
                q.fact_ref in refs, burnt(q), not _source_lines_safe(q, chosen, zone))):
            question = _as_another(draft, chosen)
            if ((draft.fact_ref, draft.field) not in fields and question
                    and _compatible(question, chosen, zone)):
                chosen.append(question)
                break
    if len(chosen) < 2:  # the pass rule is not defined for fewer
        raise CheckError("NOT_ENOUGH_QUESTIONS")

    by_ref = {f.ref: f for f in facts}
    planned: List[Question] = []
    for i, question in enumerate(chosen):
        if question.fact_ref in {q.fact_ref for q in planned}:
            planned.append(question)  # the fact's one follow-up is with its first question
            continue
        used = {q.field for q in chosen if q.fact_ref == question.fact_ref}
        options = []
        for field in _field_order(view, by_ref[question.fact_ref], asked_fields, rng):
            if field in used:
                continue
            extra = _build(view, by_ref[question.fact_ref], field, rng, blob, option_rng,
                           is_follow_up=True, zone=zone)
            if extra and _fits_after(extra, question, chosen[:i], chosen[i + 1:], zone):
                options.append(extra)
        # best: the quicker kind, then one that does not repeat the answer just missed
        options.sort(key=lambda e: (burnt(e), e.answer_type != CHOICE,
                                    _gives_away(e, question, zone), _stands_out(e)))
        planned.append(replace(question, follow_up=options[0] if options else None))
    return tuple(planned)


def _fits_after(extra: Question, parent: Question, earlier: Sequence[Question],
                later: Sequence[Question], zone: tzinfo) -> bool:
    """Whether ``extra`` can follow a miss on ``parent`` without answering anything else."""
    if (_gives_away(extra, extra, zone)
            or extra.prompt in {q.prompt for q in (parent, *earlier, *later)}
            or any(q.answer_type == CHOICE and _gives_away(extra, q, zone) for q in earlier)):
        return False
    for other in later:
        if other.prompt.startswith(_ANOTHER):  # what the miss showed no longer counts
            left = tuple(a for a in other.accepted
                         if not _names(parent.source_line, _NAMED[other.kind], a.text))
            other = replace(other, accepted=left)
        if _gives_away(extra, other, zone):
            return False
    return True


# ---------------------------------------------------------------- answering

def start(view: HandoffView, rng: Random,
          history: Iterable[Tuple[str, str]] = (),
          option_rng: Optional[OptionRng] = None, shown: str = "",
          zone: tzinfo = timezone.utc) -> CheckState:
    return CheckState(build_check(view, rng, history, option_rng, shown, zone))


def records(state: CheckState) -> Tuple[Question, ...]:
    """Every question to store: the planned ones in order, then their follow-ups."""
    follow_ups = tuple(q.follow_up for q in state.questions if q.follow_up)
    return tuple(replace(q, follow_up=None) for q in state.questions) + follow_ups


def restore(stored: Iterable[Question]) -> CheckState:
    """Rebuild a state from stored records; planned ones must be in asking order."""
    stored = list(stored)
    follow_ups = {q.fact_ref: q for q in stored if q.is_follow_up}
    # popped: of two questions about one fact, the follow-up belongs to the first
    return CheckState(tuple(replace(q, follow_up=follow_ups.pop(q.fact_ref, None))
                            for q in stored if not q.is_follow_up))


def next_question(state: CheckState) -> Optional[Question]:
    for question in state.questions:
        if not question.answered:
            return question
        if not question.is_correct and question.follow_up and not question.follow_up.answered:
            return question.follow_up
    return None


def _not_used(state: CheckState, question: Question) -> Tuple[Accepted, ...]:
    """The accepted facts of a name question that were neither named rightly nor shown on a
    source line earlier in this check."""
    field = _NAMED[question.kind]
    done = [q for p in state.questions for q in (p, p.follow_up) if q and q.answered]
    named = [q.entry.text for q in done
             if q.answer_type == NAME and q.is_correct and _NAMED[q.kind] == field]
    shown = [q.source_line for q in done if not q.is_correct]
    return tuple(a for a in question.accepted
                 if not any(answers.same_name(field, a.text, text) for text in named)
                 and not any(_names(line, field, a.text) for line in shown))


def _read_time(value) -> Optional[datetime]:
    """A local time without an offset, or None."""
    if isinstance(value, datetime):
        return value if value.tzinfo is None else None
    try:
        return datetime.strptime(value, _LOCAL_TIME)
    except (TypeError, ValueError):
        return None


def _check_form(question: Question, entry: Entry) -> None:
    """Reject what cannot be marked, before and without looking at the right answer."""
    given = {name for name, value in vars(entry).items()
             if name != "not_sure" and value is not None}
    if entry.not_sure:
        given.add("not_sure")
    if given != _FORMS[question.answer_type] and not (
            question.answer_type != CHOICE and given == {"not_sure"}):
        raise CheckError("WRONG_ANSWER_FORM")
    if entry.not_sure:
        return
    if question.answer_type == CHOICE and entry.option_id not in {o.id for o in question.options}:
        raise CheckError("UNKNOWN_OPTION")
    if question.answer_type == DOSE:
        if answers.read_amount(entry.amount) is None:
            raise CheckError("UNREADABLE_AMOUNT")
        if entry.unit not in answers.UNITS:
            raise CheckError("UNKNOWN_OPTION")
    if question.answer_type == TIME and _read_time(entry.local_time) is None:
        raise CheckError("UNKNOWN_OPTION")


def _mark(state: CheckState, question: Question, entry: Entry,
          zone: tzinfo) -> Tuple[bool, str]:
    """(right, the source line to show if not)."""
    line, accepted = question.source_line, question.accepted
    if question.answer_type == NAME:
        left = _not_used(state, question)
        line = (left or accepted)[0].source_line
        if question.prompt.startswith(_ANOTHER):
            accepted = left or accepted
    if entry.not_sure:
        return False, line
    if question.answer_type == CHOICE:
        return entry.option_id == question.correct_option_id, line
    if question.answer_type == NAME:
        field = _NAMED[question.kind]
        return any(answers.same_name(field, a.text, entry.text) for a in accepted), line
    if question.answer_type == DOSE:
        return answers.same_dose(question.correct_text, entry.amount, entry.unit), line
    if question.answer_type == TIME:
        return answers.same_time(question.due, _read_time(entry.local_time), zone), line
    return entry.user_id == question.person_id, line


def answer(state: CheckState, question_id: str, entry: Entry,
           zone: tzinfo = timezone.utc) -> Tuple[CheckState, AnswerOutcome]:
    """Answer the current question; anything else is rejected.

    ``zone``: the zone of the check, in which an entered time is read.
    """
    current = next_question(state)
    if current is None or current.id != question_id:
        raise CheckError("NOT_CURRENT_QUESTION")
    _check_form(current, entry)
    correct, line = _mark(state, current, entry, zone)
    done = replace(current, entry=entry, is_correct=correct, source_line=line)
    questions = tuple(
        done if q.id == question_id
        else replace(q, follow_up=done) if q.follow_up and q.follow_up.id == question_id
        else q
        for q in state.questions)
    return CheckState(questions), AnswerOutcome(correct, None if correct else line)


def right_entry(question: Question, zone: tzinfo = timezone.utc) -> Entry:
    """An entry that is right, for tests and experiments: the question's own fact."""
    if question.answer_type == CHOICE:
        return Entry(option_id=question.correct_option_id)
    if question.answer_type == NAME:
        return Entry(text=question.correct_text)
    if question.answer_type == DOSE:  # the number as written, not as a float
        written = question.correct_text.strip()
        return Entry(amount=re.match(r"[0-9., ]*[0-9]", written).group(),
                     unit=answers._written_dose(written)[1])
    if question.answer_type == TIME:
        local = _local(question.due, zone).replace(tzinfo=None, second=0, microsecond=0)
        return Entry(local_time=local)
    return Entry(user_id=question.person_id)


def wrong_entry(question: Question) -> Entry:
    """An entry that is wrong: "not sure", in the form of the question."""
    if question.answer_type == CHOICE:
        return Entry(option_id=question.options[-1].id)
    return Entry(not_sure=True)


def passes(asked: int, wrong: int) -> bool:
    """No first answer may be wrong, however many are asked.

    Until 24 December 2026 one of four could be: docs/DECISIONS.md, 33.
    """
    return wrong == 0


def result(state: CheckState) -> Optional[Result]:
    """None while a question is waiting. Follow-ups never count."""
    if next_question(state) is not None:
        return None
    asked = len(state.questions)
    right = sum(1 for q in state.questions if q.is_correct)
    return Result(passes(asked, asked - right), asked, right)


def history_of(state: CheckState) -> Tuple[Tuple[str, str], ...]:
    """(fact_ref, field) pairs the receiver has seen, for the next check's history.

    Includes the question on screen: reopening to look it up must not bring it straight back.
    """
    current = next_question(state)
    return tuple((q.fact_ref, q.field) for q in records(state)
                 if q.answered or (current is not None and q.id == current.id))
