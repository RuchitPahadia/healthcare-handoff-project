"""The fixed word rules: what a medicine change, a kind of task and a due time look like.

Written on the development half. After they are committed they do not change.
"""

import re
from datetime import datetime, timedelta

NOW = datetime(2026, 7, 1, 7, 0)  # the start of the shift, a Wednesday

# ------------------------------------------------------------- medicines

# past forms only: "to start" or "please stop" has not happened yet
CHANGES = {"started": "START", "restarted": "START", "commenced": "START",
           "stopped": "STOP", "ceased": "STOP", "discontinued": "STOP",
           "held": "HOLD", "withheld": "HOLD", "hold": "HOLD",  # "hold" only as "on hold"
           "increased": "INCREASE", "decreased": "DECREASE", "reduced": "DECREASE"}
NEGATIONS = {"not", "n't", "never", "no", "be"}  # "be": "to be started"
# the only words that may stand between a change word and the medicine it speaks of
AFTER = {"on", "the", "a", "an", "him", "her", "his", "them", "with", "dose", "of", "some",
         "regular", "to"}  # "started him on X"
BEFORE = {"was", "were", "is", "are", "has", "have", "had", "been", "now", "also", "then"}
RELATIVE = {",", "which"}  # "X, which was stopped", when the status is a piece of its own
NOT_AFTER_A_DOSE_CHANGE = {"with"}  # "pain reduced with X" is not a smaller dose of X
LIST_JOINS = {",", "and"}

DOSE = re.compile(r"\d\s*(mg|mcg|g|ml|mls|l|units?|tabs?|puffs?)\b", re.I)
FREQUENCY = re.compile(r"\b(prn|bd|tds|qid|daily|nocte|mane|stat|regular|sliding scale|"
                       r"variable|before meals|hourly)\b", re.I)


def change_words(words: list):
    """(position, action) of every change word that is not negated."""
    lower = [w.lower() for w in words]
    for i, word in enumerate(lower):
        if word not in CHANGES or (word == "hold" and lower[i - 1:i] != ["on"]):
            continue
        if not NEGATIONS & set(lower[max(i - 2, 0):i]):
            yield i, CHANGES[word]


def gap(position: int, piece) -> int:
    """Words between a word and a piece; 0 when next to it or inside it."""
    return max(piece.start - position - 1, position - piece.end, 0)


def nearest(position: int, candidates: list):
    """The closest of some pieces to a word, the earlier one on a tie."""
    return min(candidates, key=lambda p: (gap(position, p), p.start), default=None)


def changed(words: list, position: int, medicines: list, statuses: list) -> list:
    """The medicines of a sentence that one change word speaks of.

    Inside a medicine piece it is that piece. Otherwise the first medicine after it, else
    the last one before it, and only when nothing but linking words stands between them.
    Those listed with that one by "and" or a comma go with it.
    """
    for medicine in medicines:
        if medicine.start <= position < medicine.end:
            return [medicine]
    in_status = any(s.start <= position < s.end for s in statuses)
    forward = AFTER
    if CHANGES[words[position].lower()] in ("INCREASE", "DECREASE"):
        forward = AFTER - NOT_AFTER_A_DOSE_CHANGE
    # "was held then increased" speaks twice of one medicine
    backward = BEFORE | set(CHANGES) | (RELATIVE if in_status else set())
    end = position - 1 if words[position].lower() == "hold" else position  # "on hold"

    def only(low, high, allowed):
        return {w.lower() for w in words[low:high]} <= allowed

    def listed(first, second):
        between = [w.lower() for w in words[first.end:second.start]]
        return bool(between) and set(between) <= LIST_JOINS

    after = [i for i, m in enumerate(medicines)
             if m.start > position and only(position + 1, m.start, forward)]
    before = [i for i, m in enumerate(medicines)
              if m.end <= position and only(m.end, end, backward)]
    if in_status:  # a status is about what was named before it
        after = []
    if not after and not before:
        return []
    step = 1 if after else -1
    index = after[0] if after else before[-1]
    found = [medicines[index]]
    while 0 <= index + step < len(medicines):
        pair = sorted((medicines[index], medicines[index + step]), key=lambda m: m.start)
        if not listed(*pair):
            break
        index += step
        found.append(medicines[index])
    return found


# ------------------------------------------------------------- tasks

# the first kind whose words are found, as whole words
TYPES = (
    ("LAB_TEST", r"bloods?(?! (?:pressure|bps?|sugars?)\b)|urine|urinalysis|mcs|biopsy|results?|cultures?|levels|ecg|echo|ct|"
                 r"mri|x-?ray|scans?|ultrasound|doppler|colonoscopy|endoscopy|tests?|study|"
                 r"studies|work up|(?-i:US)"),
    ("MEDICATION", r"medications?|medicines?|meds|doses?|warfarin|antibiotics|insulin"),
    ("CONSULTATION", r"review(ed)?|refer(red|ral)?|consult(ation)?|physio|dietician|team|"
                     r"appointment"),
    ("MONITORING", r"monitor(ed|ing)?|obs|bps?|weights?|bgls?|pulse|neuro"),
    ("FOLLOW_UP", r"follow[ -]?up|discharge"),
)

# an appointment that has already happened, unless something is still awaited
HAPPENED = re.compile(r"\b(done|taken|had|was seen|was reviewed|showed|last week|yesterday)\b",
                      re.I)
AWAITED = re.compile(r"\b(await\w*|waiting|pending|to be)\b", re.I)


def item_type(text: str) -> str:
    for kind, words in TYPES:
        if re.search(rf"\b({words})\b", text, re.I):
            return kind
    return "OTHER"


def already_happened(text: str) -> bool:
    return bool(HAPPENED.search(text)) and not AWAITED.search(text)


# ------------------------------------------------------------- due times

# an hour for words that name a part of a day, and for a day with no hour
PARTS = ((r"tonight", 23), (r"afternoon|pm", 17), (r"this (morning|am)", 12))
END_OF_DAY_SHIFT = 15
DAYS = {"today": 0, "tonight": 0, "this morning": 0, "this am": 0, "this afternoon": 0,
        "this pm": 0, "tomorrow": 1, "tom": 1}
WEEKDAYS = ("mon(day)?", "tue(s(day)?)?", "wed(nesday)?", "thu(rs?(day)?)?", "fri(day)?",
            "saturday", "sunday")  # not "sat" or "sun", which are other words too
NO_TIME = re.compile(r"\b(midnight|daily|weekly|qid|after discharge|yesterday|last)\b", re.I)


def days_named(text: str) -> set:
    found = {ahead for word, ahead in DAYS.items() if re.search(rf"\b{word}\b", text)}
    return found | {(number - NOW.weekday()) % 7 for number, word in enumerate(WEEKDAYS)
                    if re.search(rf"\b{word}\b", text)}


def clock_times(text: str, time_words: str) -> set:
    """(hour, minute) named with am, pm or a colon; a bare 830 only in a piece about time."""
    found = set()
    for hour, minute, half in re.findall(r"(?<![\d.:])(1[0-2]|0?[1-9])(?:[:.](\d\d))? ?(am|pm)\b", text):
        found.add((int(hour) % 12 + (12 if half == "pm" else 0), int(minute or 0)))
    for hour, minute in re.findall(r"(?<![\d.:])(\d{1,2}):(\d\d)\b(?! ?[ap]m)", text):
        found.add((int(hour), int(minute)))
    for hour, minute in re.findall(r"(?<![\d.:])(\d{1,2})(\d\d)\b(?! ?[ap]m)", time_words):
        found.add((int(hour), int(minute)))
    return found


def due_time(text: str, time_words: str = ""):
    """The time the words of a task name, counted from the start of the shift, or None.

    None too when they name two times or days, a repeat, or a moment that has passed.
    """
    text, time_words = text.lower(), time_words.lower()
    if NO_TIME.search(text):
        return None
    days, clocks = days_named(text), clock_times(text, time_words)
    if len(days) > 1 or len(clocks) > 1 or not (days or clocks):
        return None
    if clocks:
        hour, minute = clocks.pop()
    else:
        hour, minute = next((h for words, h in PARTS if re.search(rf"\b{words}\b", text)),
                            END_OF_DAY_SHIFT), 0
    if hour > 23 or minute > 59:
        return None
    due = datetime(NOW.year, NOW.month, NOW.day, hour, minute)
    due += timedelta(days=days.pop() if days else 0)
    return due if due > NOW else None
