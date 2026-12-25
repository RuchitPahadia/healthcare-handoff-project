"""The analysis that docs/STUDY_MODE.md fixed before any data existed.

It reads the folder of an export after two people have filled in their sheets, and writes
analysis.md and analysis.json. Everybody who gave consent is listed, counted or not.
"""

import csv
import io
import json
import re
from collections import Counter
from pathlib import Path
from random import Random
from statistics import fmean, median
from typing import Callable, Dict, List, Optional, Tuple

from app.study.assign import CONDITIONS, C, N, R
from app.study.place import OWN, StudyRefused
from app.study.records import (
    ANSWERS, COLUMNS, PARTICIPANTS, RATINGS, RECORD, SHEET_COLUMNS, SHEETS, STEPS, digest)

SEED = 20261228
RESAMPLES = 10_000
ENOUGH_PEOPLE = 24
KEY_FACTS = 8  # of every case, and as many questions on every recall page
CONDITION_NAMES = {N: "read and accept", C: "receiver check", R: "say it back"}
FACTS = {
    "all": ("All facts", lambda a: True),
    "asked": ("Asked facts", lambda a: a["asked"]),
    "unasked": ("Unasked facts", lambda a: not a["asked"]),
    "never_met": ("Unasked, and no question was about them", lambda a: not a["came_up"]),
}
BASES = {"record": "the patient record", "sent": "what was sent"}
NUMBERS = {PARTICIPANTS: ("conditions",), RATINGS: ("demanding", "annoying", "would_use"),
           STEPS: ("seconds", "checks_answered", "first_missed", "checks_failed", "restarts",
                   "override")}  # what is added up; empty where nothing happened
RULES = {"both": "both scorers say so", "either": "either scorer says so"}
STOP_REASONS = {"": "", "NOT_GIVEN": "no reason given", "PARTICIPANT": "the participant's wish",
                "TIME": "no time left", "TECHNICAL": "technical problem"}


# ---------------------------------------------------------------- reading

def _read(path: Path) -> List[dict]:
    if not path.is_file():
        raise StudyRefused(f"{path} is missing.")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise StudyRefused(f"{path.name} is not saved as UTF-8. Save it as \"CSV UTF-8\".")
    header = text.partition("\n")[0]
    # a spreadsheet may save with semicolons, depending on the country
    delimiter = ";" if header.count(";") > header.count(",") else ","
    # not splitlines(): a line separator pasted into an answer would tear its line apart
    table = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    for column in COLUMNS.get(path.name, SHEET_COLUMNS):
        if column not in (table.fieldnames or ()):
            raise StudyRefused(f"{path.name} has no column {column}.")
    rows = list(table)
    for number, row in enumerate(rows, 2):
        if None in row or None in row.values():
            raise StudyRefused(f"{path.name}: row {number} has too many or too few cells.")
        for column in NUMBERS.get(path.name, ()):
            if not re.fullmatch(r"\s*(-?[0-9]+(\.[0-9]+)?)?\s*", row[column]):
                raise StudyRefused(f'{path.name}: row {number} has "{row[column]}" as {column}, '
                                   "which is not a number.")
    return rows


def _once(name: str, what: str, keys: list) -> None:
    twice = [key for key, n in Counter(keys).items() if n > 1]
    if twice:
        raise StudyRefused(f"{name} holds {what} {twice[0]} more than once.")


def _mark(value: Optional[str]) -> Optional[bool]:
    return {"1": True, "0": False}.get((value or "").strip())


def _letters(text: str) -> str:
    """Without spaces and quotation marks, which the export and a spreadsheet may change."""
    return "".join(c for c in text if c.isprintable() and not c.isspace() and c not in "\u201c\u201d'")


def _sheet(path: Path, answers: List[dict]) -> Dict[str, Dict[str, bool]]:
    """{answer id: {"record": right, "sent": right}} of one scorer; an empty answer is wrong."""
    lines = _read(path)
    _once(path.name, "answer", [row["id"] for row in lines])
    rows = {row["id"]: row for row in lines}
    wanted = {a["id"]: a for a in answers if a["answer"]}
    if set(rows) != set(wanted):
        raise StudyRefused(f"{path.name} does not hold the same answers as {ANSWERS}. Score the "
                           "sheet that was exported with it, and keep every line.")
    for key, answer in wanted.items():
        if any(_letters(rows[key][name]) != _letters(answer[name]) for name in ("question", "answer")):
            raise StudyRefused(f"{path.name}: the question or the answer of {key} is not the one in "
                               f"{ANSWERS}. Sort whole rows only, and change nothing but the marks.")
    scores, unclear = {a["id"]: {"record": False, "sent": False} for a in answers}, []
    for key, answer in wanted.items():
        record, sent = (_mark(rows[key][f"right_by_{basis}"]) for basis in BASES)
        if not answer["slip"] and sent is None and not rows[key]["right_by_sent"].strip():
            sent = record  # the two right answers are the same, so one mark is enough
        if record is None or sent is None or (not answer["slip"] and sent != record):
            unclear.append(key)
        scores[key] = {"record": record, "sent": sent}
    if unclear:
        raise StudyRefused(
            f"{path.name}: {len(unclear)} lines are not scored with 0 or 1, or have two different "
            f"marks although the two right answers are the same: {', '.join(unclear[:10])}")
    return scores


def _load(folder: Path) -> dict:
    answers = _read(folder / ANSWERS)
    for a in answers:
        if any(a[name] not in ("0", "1") for name in ("asked", "came_up", "slip")):
            raise StudyRefused(f"{ANSWERS}: answer {a['id']} has something else than 0 or 1 in "
                               "asked, came_up or slip.")
        a.update({name: a[name] == "1" for name in ("asked", "came_up", "slip")})
    data = {"participants": _read(folder / PARTICIPANTS), "steps": _read(folder / STEPS),
            "ratings": _read(folder / RATINGS), "answers": answers}
    _fit_together(data)
    return {**data, "sheets": [_sheet(folder / name, answers) for name in SHEETS],
            "not_study_data": _not_study_data(folder)}


def _fit_together(data: dict) -> None:
    """Refuse files that contradict each other. A lost or doubled line would change a mean, and
    nothing in the report would show it."""
    people = [p["participant"] for p in data["participants"]]
    _once(PARTICIPANTS, "participant", people)
    _once(ANSWERS, "answer", [a["id"] for a in data["answers"]])
    _once(RATINGS, "participant", [r["participant"] for r in data["ratings"]])
    page = lambda row: (row["participant"], row["case"], row["condition"])
    _once(STEPS, "step", [(s["kind"], s["participant"], s["case"]) for s in data["steps"]])
    for name, rows in ((STEPS, data["steps"]), (ANSWERS, data["answers"]), (RATINGS, data["ratings"])):
        strangers = {row["participant"] for row in rows} - set(people)
        if strangers:
            raise StudyRefused(f"{name} has participant {min(strangers)}, {PARTICIPANTS} has not.")
    questions = {}
    for a in data["answers"]:
        questions.setdefault(page(a), []).append(a["question_number"])
    asked = {page(s): s["finished_s"] for s in data["steps"] if s["kind"] == "RECALL"}
    for key in {*questions, *(k for k, finished in asked.items() if finished)}:
        if key not in asked or sorted(questions.get(key, ())) != [str(n + 1) for n in range(KEY_FACTS)]:
            raise StudyRefused(f"{ANSWERS} and {STEPS} do not fit together for participant {key[0]}, "
                               f"{key[1]}, condition {key[2]}: each recall page has {KEY_FACTS} answers.")
    rated = {r["participant"] for r in data["ratings"]}
    for person in data["participants"]:
        _whole(person, [s for s in data["steps"] if s["participant"] == person["participant"]],
               person["participant"] in rated)


def _whole(person: dict, steps: List[dict], rated: bool) -> None:
    """Every line of one person is there. All steps are written when a session starts, also the
    ones that somebody who stops never reaches."""
    who = f"participant {person['participant']}"
    if person["status"] == "deleted":
        if steps or rated:
            raise StudyRefused(f"{who} was deleted, but {STEPS} or {RATINGS} still has lines.")
        return
    cases, pages = (sorted((s["case"], s["condition"]) for s in steps if s["kind"] == kind)
                    for kind in ("CASE", "RECALL"))
    used = Counter(condition for _, condition in cases)
    if cases != pages or used != {
            c: 2 for c in CONDITIONS.get(_number(person["conditions"]), ())}:
        raise StudyRefused(f"{STEPS}: the lines of {who} are not the whole plan, two handoffs and "
                           "their two recall pages for each condition.")
    if any(s["kind"] == "CASE" and s["finished_s"] and not s["seconds"].strip() for s in steps):
        raise StudyRefused(f"{STEPS}: a finished handoff of {who} has no time in seconds.")
    done = all(s["finished_s"] for s in steps if s["kind"] in ("CASE", "RECALL"))
    if person["status"] == "finished" and not (done and rated):
        raise StudyRefused(f"{who} finished, but a step in {STEPS} is open or {RATINGS} has no line.")


def _not_study_data(folder: Path) -> str:
    """Why these numbers are not from the study's own database, or "" if they are."""
    if not (folder / RECORD).is_file():
        return f"There is no {RECORD}, so no export wrote these files."
    try:
        record = json.loads((folder / RECORD).read_text(encoding="utf-8-sig"))
        files, database = record["files"], record["database"]
        if not (isinstance(files, dict) and isinstance(database, str)):
            raise TypeError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise StudyRefused(f"{RECORD} is damaged. Export again and copy the scored sheets there.")
    changed = [name for name in COLUMNS if files.get(name) != digest(folder / name)]
    if changed:
        return f"Changed since the export: {', '.join(changed)}."
    if database != OWN:
        return f"The data comes from {database or 'another database'}, not {OWN}."
    return ""


# ---------------------------------------------------------------- numbers

def interval(values: List[float]) -> Optional[Tuple[float, float]]:
    """95% bootstrap interval of the mean over people (percentiles). None for fewer than two."""
    if len(values) < 2:
        return None
    rng = Random(SEED)  # afresh for each measure: none depends on which came before
    means = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(RESAMPLES))
    cut = RESAMPLES // 40
    return means[cut - 1], means[-cut]


def agreement(pairs: List[Tuple[bool, bool]]) -> dict:
    """Of two scorers: the share they agree on, and Cohen's kappa. Kappa is None where both
    gave every answer the same mark, because chance alone would then agree as well."""
    if not pairs:
        return {"answers": 0, "agree": None, "kappa": None}
    n = len(pairs)
    agree = sum(a == b for a, b in pairs) / n
    first, second = (sum(pair[i] for pair in pairs) / n for i in (0, 1))
    chance = first * second + (1 - first) * (1 - second)
    return {"answers": n, "agree": agree,
            "kappa": None if chance == 1 else (agree - chance) / (1 - chance)}


def _summary(by_person: Dict[str, Optional[float]]) -> dict:
    """Mean and interval of the differences, and everybody's own."""
    values = [v for v in by_person.values() if v is not None]
    return {"people": len(values), "mean": fmean(values) if values else None,
            "interval": interval(values), "by_person": by_person}


# ---------------------------------------------------------------- the analysis

def _people(data: dict) -> List[dict]:
    """Everybody, with what they finished. Recall counts for who saved every recall page, and
    time for who accepted every handoff: half a session would compare different cases."""
    found = []
    for row in data["participants"]:
        number = row["participant"]
        steps = [s for s in data["steps"] if s["participant"] == number]
        done = {kind: (sum(bool(s["finished_s"]) for s in steps if s["kind"] == kind),
                       sum(s["kind"] == kind for s in steps)) for kind in ("CASE", "RECALL")}
        found.append({
            "participant": number, "conditions": row["conditions"], "status": row["status"],
            "reason": STOP_REASONS.get(row["stop_reason"], row["stop_reason"]),
            "handoffs": done["CASE"], "recall_pages": done["RECALL"],
            **{name: total > 0 and count == total for name, (count, total) in
               (("time_counts", done["CASE"]), ("recall_counts", done["RECALL"]))}})
    return found


def _recall_differences(data, people, other: str) -> List[dict]:
    """C minus ``other`` in points, for each rule, basis and group of facts."""
    first, second = data["sheets"]
    counted = [p["participant"] for p in people if p["recall_counts"]]
    rows: Dict[Tuple[str, str], List[dict]] = {}
    for a in data["answers"]:
        rows.setdefault((a["participant"], a["condition"]), []).append(a)

    def share(person: str, condition: str, wanted: Callable, right: Callable) -> Optional[float]:
        marks = [right(a["id"]) for a in rows.get((person, condition), ()) if wanted(a)]
        return 100 * sum(marks) / len(marks) if marks else None

    results = []
    for rule in RULES:
        for basis in BASES:
            join = all if rule == "both" else any

            def right(key):
                return join((first[key][basis], second[key][basis]))

            for facts, (_, wanted) in FACTS.items():
                shares = {p: {c: share(p, c, wanted, right) for c in (C, other)} for p in counted}
                results.append({
                    "minus": other, "rule": rule, "basis": basis, "facts": facts,
                    "shares": shares,
                    **_summary({p: None if None in s.values() else s[C] - s[other]
                                for p, s in shares.items()})})
    return results


def _time_difference(data, people, other: str) -> dict:
    """Mean seconds from opening to accepting with C, minus the same with ``other``."""
    def seconds(person: str, condition: str) -> Optional[float]:
        found = [float(s["seconds"]) for s in data["steps"]
                 if (s["participant"], s["kind"], s["condition"]) == (person, "CASE", condition)]
        return fmean(found) if found else None

    shares = {p["participant"]: {c: seconds(p["participant"], c) for c in (C, other)}
              for p in people if p["time_counts"]}
    return {"minus": other, "shares": shares, **_summary(
        {p: None if None in s.values() else s[C] - s[other] for p, s in shares.items()})}


def _slips(data, people) -> List[dict]:
    """For the one wrong fact of each case: was it recalled as recorded or as sent?"""
    first, second = data["sheets"]
    counted = {p["participant"] for p in people if p["recall_counts"]}
    rows = []
    for condition in CONDITION_NAMES:
        slips = [a["id"] for a in data["answers"]
                 if a["slip"] and a["condition"] == condition and a["participant"] in counted]
        right = {basis: sum(first[k][basis] and second[k][basis] for k in slips) for basis in BASES}
        if slips:
            rows.append({"condition": condition, "answers": len(slips), **right})
    return rows


def _number(value: str) -> int:
    return int(float(value or 0))


def _checks(data) -> List[dict]:
    """What happened in the checks of the scored handoffs, by everybody who accepted them."""
    steps = [s for s in data["steps"]
             if s["kind"] == "CASE" and s["condition"] == C and s["finished_s"]]
    names = ("checks_answered", "first_missed", "checks_failed", "restarts", "override")
    return [{"handoffs": len(steps), **{n: sum(_number(s[n]) for s in steps) for n in names}}]


def _ratings(data) -> Dict[str, List[int]]:
    return {name: sorted(_number(r[name]) for r in data["ratings"] if r[name])
            for name in ("demanding", "annoying", "would_use")}


def compute(folder: Path) -> dict:
    data = _load(folder)
    people = _people(data)
    others = [N, R] if any(p["conditions"] == "3" for p in people) else [N]
    first, second = data["sheets"]
    written = [a for a in data["answers"] if a["answer"]]
    recall = [row for other in others for row in _recall_differences(data, people, other)]
    counted = next(r["people"] for r in recall if r["facts"] == "all" and r["minus"] == N)
    return {
        "not_study_data": data["not_study_data"],
        "people_counted": counted,
        "feasibility": counted < ENOUGH_PEOPLE,
        "settings": {"resamples": RESAMPLES, "seed": SEED},
        "agreement": {
            "record": agreement([(first[a["id"]]["record"], second[a["id"]]["record"])
                                 for a in written]),
            # elsewhere the two right answers are one and the same
            "sent": agreement([(first[a["id"]]["sent"], second[a["id"]]["sent"])
                               for a in written if a["slip"]])},
        "answers": {"all": len(data["answers"]), "empty": len(data["answers"]) - len(written)},
        "people": people,
        "recall": recall,
        "time": [_time_difference(data, people, other) for other in others],
        "slips": _slips(data, people),
        "checks": _checks(data),
        "ratings": _ratings(data),
    }


# ---------------------------------------------------------------- the report

def _signed(value: Optional[float], digits: int = 1) -> str:
    return "-" if value is None else f"{value:+.{digits}f}"


def _share(value: Optional[float]) -> str:
    return "-" if value is None else f"{value:.1f}"


def _span(pair) -> str:
    return "-" if pair is None else f"{pair[0]:+.1f} to {pair[1]:+.1f}"


def _table(header: List[str], rows: List[list]) -> List[str]:
    return ["| " + " | ".join(map(str, row)) + " |"
            for row in (header, ["---"] * len(header), *rows)] + [""]


def _reading(name: str, row: dict, unit: str) -> str:
    """One sentence that says no more than the interval does."""
    if row["interval"] is None:
        return f"- {name}: too few people for an interval."
    low, high = row["interval"]
    if row["people"] < ENOUGH_PEOPLE:
        # with 5 people and no difference, 18% of such intervals exclude 0
        return (f"- {name}: {_signed(row['mean'])} {unit} ({_span(row['interval'])}). Too few "
                "people to say whether there is a difference.")
    where = ("The interval includes 0, so no difference was found." if low <= 0 <= high
             else f"The whole interval is {'above' if low > 0 else 'below'} 0.")
    return f"- {name}: {_signed(row['mean'])} {unit} ({_span(row['interval'])}). {where}"


def _plot(by_person: Dict[str, Optional[float]]) -> List[str]:
    """Everybody on a line from -100 to +100 points, five points to a character."""
    lines = ["```", "person  -100                 0                 +100"]
    for person, value in by_person.items():
        cells = list("." * 41)
        cells[20] = "|"
        if value is not None:
            cells[round(value / 5) + 20] = "o"
        lines.append(f"{person:>6}  {''.join(cells)}")
    return [*lines, "```", ""]


def _find(result: dict, **wanted) -> dict:
    return next(r for r in result["recall"] if all(r[k] == v for k, v in wanted.items()))


def _recall_section(result: dict, other: str) -> List[str]:
    rows = []
    for basis in BASES:
        for facts, (name, _) in FACTS.items():
            both, either = (_find(result, minus=other, rule=rule, basis=basis, facts=facts)
                            for rule in RULES)
            rows.append([name, BASES[basis], both["people"], _signed(both["mean"]),
                         _span(both["interval"]), _signed(either["mean"]),
                         _span(either["interval"])])
    main = {facts: _find(result, minus=other, rule="both", basis="record", facts=facts)
            for facts in FACTS}
    people = [[person, *(f"{_share(row['shares'][person][C])} - {_share(row['shares'][person][other])}"
                         f" = {_signed(row['by_person'][person])}"
                         for row in (main["all"], main["asked"], main["unasked"]))]
              for person in main["all"]["by_person"]]
    return [
        f"## Recall: {CONDITION_NAMES[C]} minus {CONDITION_NAMES[other]}", "",
        "Difference in the share of key facts recalled, in percentage points.", "",
        *_table(["Facts", "Right by", "People", "Both scorers", "95% interval", "Either scorer",
                 "95% interval"], rows),
        *(_reading(FACTS[facts][0], main[facts], "points")
          for facts in ("all", "asked", "unasked")),
        "", "Every person, right by the patient record, both scorers "
        f"({CONDITION_NAMES[C]} - {CONDITION_NAMES[other]} = difference):", "",
        *_table(["Person", "All facts", "Asked facts", "Unasked facts"], people),
        "All facts:", "", *_plot(main["all"]["by_person"])]


def _time_section(row: dict) -> List[str]:
    other = row["minus"]
    return [
        f"## Time from opening to accepting: {CONDITION_NAMES[C]} minus {CONDITION_NAMES[other]}",
        "", _reading("Seconds per handoff", row, "seconds"), "",
        *_table(["Person", CONDITION_NAMES[C], CONDITION_NAMES[other], "Difference"],
                [[p, _share(s[C]), _share(s[other]), _signed(row["by_person"][p])]
                 for p, s in row["shares"].items()])]


def _agreement_line(name: str, found: dict) -> str:
    if not found["answers"]:
        return f"- {name}: no answers."
    kappa = ("not defined, because both gave every answer the same mark"
             if found["kappa"] is None else f"{found['kappa']:.2f}")
    return (f"- {name}: {found['answers']} answers, the same mark on {100 * found['agree']:.1f}%, "
            f"Cohen's kappa {kappa}.")


def report(result: dict) -> str:
    kind = "Feasibility study" if result["feasibility"] else "Study"
    checks = result["checks"][0]
    why = result["not_study_data"]
    lines = [
        f"# {'NOT STUDY DATA. ' if why else ''}{kind}: recall of {result['people_counted']} people",
        "", *([f"**These numbers are no result of the study.** {why}", ""] if why else []),
        "Written by `python -m app.study analyse`. The rules were fixed in docs/STUDY_MODE.md "
        "before any data existed. "
        f"Intervals: bootstrap over people, {result['settings']['resamples']:,} resamples, seed "
        f"{result['settings']['seed']}. There is no significance test.", "",
        "## How far the two scorers agree", "",
        _agreement_line("Right by the patient record", result["agreement"]["record"]),
        _agreement_line("Right by what was sent (only the facts with a slip)",
                        result["agreement"]["sent"]),
        f"- {result['answers']['empty']} of {result['answers']['all']} answers were left empty. "
        "They count as wrong and were not scored.", "",
        "## Everybody who gave consent", "",
        *_table(["Person", "Session", "Why it stopped", "Handoffs accepted", "Recall pages saved",
                 "Counts for recall", "Counts for time"],
                [[p["participant"], p["status"], p["reason"] or "-",
                  "{} of {}".format(*p["handoffs"]), "{} of {}".format(*p["recall_pages"]),
                  "yes" if p["recall_counts"] else "no", "yes" if p["time_counts"] else "no"]
                 for p in result["people"]]),
    ]
    for time in result["time"]:
        lines += _recall_section(result, time["minus"]) + _time_section(time)
    lines += [
        "## The slips", "",
        "One key fact of each case was sent wrongly. Whoever gives it as it was sent learned what "
        "the handoff said, not what is true.", "",
        *_table(["Condition", "Answers", "As the record says", "As it was sent"],
                [[CONDITION_NAMES[s["condition"]], s["answers"], s["record"], s["sent"]]
                 for s in result["slips"]]),
        "## The check", "",
        *_table(["Handoffs with a check", "First answers", "Missed", "Checks failed", "Restarts",
                 "Overrides"],
                [[checks[k] for k in ("handoffs", "checks_answered", "first_missed",
                                      "checks_failed", "restarts", "override")]]),
        "Handoffs accepted with an override stay in every comparison above.", "",
        "## Ratings, 1 to 7", "",
        *_table(["Question", "Answers", "Median", "All"],
                [[name, len(v), median(v) if v else "-", " ".join(map(str, v)) or "-"]
                 for name, v in zip(("How demanding", "How annoying", "Would use it"),
                                    result["ratings"].values())]),
        "## What this cannot show", "",
        "- It is about recall by students with invented cases. It does not show that clinicians "
        "understand more or that patients are safer.",
        "- If only the asked facts gain, the check teaches to its own test.",
        "- An interval that includes 0 does not prove that there is no difference.",
    ]
    return "\n".join(lines) + "\n"


def analyse(folder: Path, out: Path) -> List[Path]:
    result = compute(folder)
    out.mkdir(parents=True, exist_ok=True)
    files = [out / "analysis.md", out / "analysis.json"]
    files[0].write_text(report(result), encoding="utf-8", newline="\n")
    files[1].write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    return files
