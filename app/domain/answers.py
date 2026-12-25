"""Marking of typed answers: names, doses and times (Amendment 2 in docs/EVALUATION.md).

Pure: no database and no clock. ``receiver_check`` uses this module, so its helpers
are imported inside the functions that need them, to keep the import one-way.
"""

import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from itertools import permutations
from typing import List, Optional, Tuple

from app.domain import check_pools as pools
from app.domain import known_names as names

MEDICATION, ALLERGY, TEST = "MEDICATION", "ALLERGY", "TEST"
_FIELDS = (MEDICATION, ALLERGY, TEST)
UNITS = ("mg", "mcg", "g", "units", "ml", "mmol", "puffs", "tablets")  # what the page offers

_MAX_LENGTH = 200  # no name is this long, and nothing longer is worked on
_MAX_WORDS = 3
_TYPO_LETTERS = 6
_TYPO_WORD = 4  # in "Hepatitis B" or "CT head" a letter of the short word is the meaning
_TOLERANCE = timedelta(minutes=30)

# a number with a unit, a percentage or a ratio; "B12" has no unit after it, so it stays
_UNIT = r"(?:micrograms?|mcg|µg|μg|mg|kg|g|ml|l|mmol|mol|units?|iu|%)"
_PER = r"(?:hours?|hrs?|h|minutes?|mins?|days?|doses?|puffs?|sprays?|actuations?)"
_RATIO = re.compile(r"([0-9]+)\s*(?::|\bin\b)\s*([0-9][0-9,]*)")  # "1:1000", "1 in 1000"
_STRENGTH = re.compile(
    rf"(?:[0-9][0-9.,]*\s*{_UNIT}(?![a-z])"
    rf"(?:\s*(?:/|in\b|per\b)\s*[0-9.]*\s*(?:{_UNIT}|{_PER})(?![a-z]))?|{_RATIO.pattern})")
# strengths written without a unit: "625", "30/500". "B 12" is part of a name
_BARE = re.compile(r"(?<![a-z0-9])(?<!\b[a-z] )(?<!\b[a-z]-)"
                   r"(?:[0-9]+(?:[./][0-9]+)+|[0-9]{2,})(?![a-z0-9])")
# what a strength is per: "10 mg/5 ml" is "per 5 ml", and "/ml" is "per 1 ml"
_AMOUNT_PER = re.compile(rf"([0-9.,]+)\s*({_UNIT})(?:\s*(?:/|in\b|per\b)\s*([0-9.]*)\s*([^\W\d_%]+))?")
# "Paracetamol (with codeine)": the bracket names the other half
_WITH = re.compile(r"[(\[](\s*(?:(?:with|and|plus)\b|[+&])([^()\[\]]+))[)\]]")
_NORMAL_SALINE = re.compile(r"\bnormal[\s-]+saline\b")
_SALT = re.compile(r"\b(?:saline|sodium[\s-]+chloride|nacl)\b")
# the letters after a name that needs one: "hepatitis b and a", "hepatitis (a)"
_LETTERS = re.compile(rf"\b(?:{'|'.join(names.NAMED_BY_LETTER)})[\s(\[/-]+[a-z]\b"
                      r"(?:(?:[\s,/&+()\[\]-]|\band\b)+[a-z]\b)*")
# times of day, durations and "12-lead"; other numbers can name a test, as in "CA 125"
_TEST_TIMES = re.compile(r"(?<![a-z0-9])(?:[0-9]{1,2}[:.][0-9]{2}(?:\s*[ap]m)?"
                         r"|[0-9]+\s*-?\s*(?:lead|hours|hour|hrs|hr|h|am|pm))(?![a-z0-9])")
_MICROGRAMS = ("microgram", "micrograms", "mcg", "µg", "μg")
_NUMERAL = re.compile("[ivx]+")  # "Factor VII" is not a slip of "Factor VIII"
_BRACKET = re.compile(r"[(\[]([^()\[\]]*)[)\]]")
# what a certain name is made of: see _certain
_NUMBER_RUN = re.compile(r"[0-9](?:[0-9.,]*[0-9])?")
_PLAIN_NUMBER = re.compile(r"(?:[1-9][0-9]{0,2}(?:,[0-9]{2,3})*,[0-9]{3}|0|[1-9][0-9]*)(?:\.[0-9]+)?")
_MAX_DIGITS = 7
_JOINS = re.compile(r"\b(?:with|and|plus)\b|[+&]")


# ---------------------------------------------------------------- words

def _plain(text: str) -> str:
    """Lower case, no accents, no apostrophes, and "sulph" spelt "sulf"."""
    text = unicodedata.normalize("NFKD", text).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.replace("'", "").replace("’", "").replace("sulph", "sulf")


def _plain_dose(text: str) -> str:
    """The same without the comma of "5,000": in a certain name no other stands in a number."""
    return re.sub(r"(?<=[0-9]),(?=[0-9])", "", _plain(text))


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _keep_a(text: str) -> str:
    """The A of "Vitamin A" as a capital, which no plain text has: "a" is dropped as an article."""
    return _LETTERS.sub(lambda name: re.sub(r"\ba\b", "A", name.group()), text)


def _words(field: str, part: str) -> Tuple[str, ...]:
    """The words of one plain part of a name that matter for this kind of name."""
    if field == TEST:
        part = _keep_a(_TEST_TIMES.sub(" ", part))
    else:
        part = _BARE.sub(" ", _STRENGTH.sub(" ", part))
    # letters and digits stay together, so "HbA1c" and "B12" are one word
    words = [w for w in re.findall(r"[^\W_]+", part) if w not in ("and", "with")]
    if field == TEST:
        words = [_singular(w) for w in words]
        return tuple(w.lower() for w in words if w not in names.TEST_FILLER_WORDS)
    if field == ALLERGY:
        words = [_singular(w) for w in words if w not in names.ALLERGY_FILLER_WORDS]
    return tuple(w for w in words if w not in names.FORMS and w not in names.ROUTE_WORDS)


def _number(text: str, scale: float = 1):
    try:
        return round(float(text.replace(",", "").rstrip(".")) * scale, 6)
    except ValueError:
        return text


def _per(number: Optional[str], unit: Optional[str]):
    """What an amount is given per, or None: ("ml", 5.0), ("hour", 1.0)."""
    if not unit:
        return None
    kind, size = next((found for start, *found in names.PER_UNITS if unit.startswith(start)),
                      (unit, 1))
    return kind, _number(number or "1", size)


def _strengths(text: str) -> Tuple[list, set, list]:
    """The numbers that are left out of a name: those with a unit as (amount, kind of unit,
    per what), grams and micrograms read as mg; the same numbers as they are written; and
    those without a unit, each whole and in parts ("30/500")."""
    text = _plain_dose(text)
    amounts, as_written, bare = [], set(), []
    for match in _STRENGTH.finditer(text):
        ratio = _RATIO.fullmatch(match.group())
        if ratio:
            # as text: "1 in 1000" is not the number 1000
            amounts.append((f"1 in {_number(ratio[2]) / (_number(ratio[1]) or 1)}", "ratio", None))
            continue
        number, unit, per_number, per_unit = _AMOUNT_PER.match(match.group()).groups()
        scale = 1000 if unit == "g" else 0.001 if unit in _MICROGRAMS else 1
        kind = "mg" if unit == "g" or unit in _MICROGRAMS else names.UNIT_NAMES.get(unit, unit)
        amounts.append((_number(number, scale), kind, _per(per_number, per_unit)))
        as_written.add(_number(number))
    for match in _BARE.finditer(_STRENGTH.sub(" ", text)):
        bare.append((_number(match.group()), tuple(_number(n) for n in match.group().split("/"))))
    return amounts, as_written, bare


def _only_normal(text: str) -> bool:
    """Whether every number of a plain text is 0.9% or a volume."""
    return all(re.match(r"\s*(?:ml|l|lit(?:re|er)s?)(?![a-z])", text[number.end():])
               or number.group() == "0.9" and re.match(r"\s*%", text[number.end():])
               for number in _NUMBER_RUN.finditer(text))


def _other_saline(written: str, entered: str) -> bool:
    """"Normal saline" is 0.9%, so it is not a sodium chloride of another strength."""
    texts = _plain(written), _plain(entered)
    normal = [bool(_NORMAL_SALINE.search(text)) for text in texts]
    return any(normal) and not all(_only_normal(text) for text in texts)


@lru_cache(maxsize=8192)
def _routes(text: str) -> frozenset:
    """The ways to give it that are named, also with one slip: "intravenus"."""
    found = set()
    for word in re.findall(r"[^\W_]+", _plain(text)):
        if word not in names.ROUTE_WORDS:
            word = next((r for r in sorted(names.ROUTE_WORDS) if len(r) >= _TYPO_WORD
                         and _one_edit(r, word) and word not in _known()), None)
        if word:
            found.add(names.SAME_ROUTE.get(word, word))
    return frozenset(found)


def _contradicts(field: str, written: str, entered: str) -> bool:
    """A left-out word may be missing, but not wrong: "NovoMix 50" is not "NovoMix 30"."""
    if field != TEST:
        routes = _routes(written)
        if routes and not _routes(entered) <= routes:
            return True
        if _other_saline(written, entered):
            return True
        amounts, as_written, bare = _strengths(written)
        with_unit, _, without = _strengths(entered)
        # "30/500" is one strength: whoever types a number of it types both
        said = Counter(n for n, _, _ in with_unit) + Counter(
            per[1] for _, _, per in with_unit if per) + Counter(n for _, parts in without for n in parts)
        if said and any(len(parts) > 1 and Counter(parts) - said for _, parts in bare):
            return True
        # a number the sender wrote without a unit can be read with any
        unitless = set().union(*({whole, *parts} for whole, parts in bare))
        have = unitless | {number for number, _, _ in amounts}

        def is_there(number, kind, per) -> bool:
            # "30 mg/500 mg" for "30/500", but not "75 mg/kg" for "75" or for "75 mg"
            return number in unitless and (per is None or per[1] in unitless) or any(
                (number, kind) == (n, k) and per in (None, p) for n, k, p in amounts)

        # "Levothyroxine 100" is what "Levothyroxine 100 micrograms" says, but not "100 mg"
        copied = have | as_written
        return bool(have) and not (all(is_there(*amount) for amount in with_unit) and all(
            whole in copied or set(parts) <= copied for whole, parts in without))
    have, typed = (set(re.findall(r"[^\W_]+", _plain(t))) for t in (written, entered))
    return any(a in have and b in typed and not {a, b} <= have
               for pair in names.OPPOSITES for a, b in (pair, pair[::-1]))


@lru_cache(maxsize=8192)
def _parts(field: str, text: str) -> Tuple[Tuple[str, ...], ...]:
    """The words outside brackets and of each bracket; parts with no words are dropped."""
    text = _keep_a(_plain(text)) if field == TEST else _plain_dose(text)
    inside = _BRACKET.findall(text)
    found = [_words(field, p) for p in [_BRACKET.sub(" ", text)] + inside]
    return tuple(p for p in found if p)


def _orders(words: Tuple[str, ...]) -> set:
    """The words joined without spaces, in every order (as written if there are many)."""
    if len(words) > 4:
        return {"".join(words)}
    return {"".join(p) for p in permutations(words)}


# ---------------------------------------------------------------- the lists

def _groups(field: str) -> tuple:
    if field == TEST:
        return names.TEST_OTHER_NAMES
    if field == ALLERGY:
        return names.OTHER_NAMES + names.ALLERGEN_OTHER_NAMES
    return names.OTHER_NAMES


@lru_cache(maxsize=None)
def _table(field: str) -> dict:
    """Joined name -> the word tuples of every name in its group."""
    table = {}
    for group in _groups(field):
        members = tuple(w for w in (_words(field, _plain(n)) for n in group) if w)
        for words in members:
            for key in _orders(words):
                table[key] = tuple(dict.fromkeys(table.get(key, ()) + members))
    return table


def _any_field(every) -> frozenset:
    return frozenset("".join(_words(f, _plain(n))) for f in _FIELDS for n in every) - {""}


@lru_cache(maxsize=None)
def _listed() -> frozenset:
    """Every name in any list, joined."""
    every = list(names.KNOWN_MEDICINES) + list(names.DRUG_CLASSES) + list(names.BRANDS_ONLY)
    every += pools.ALLERGENS + pools.TESTS
    for group in names.OTHER_NAMES + names.ALLERGEN_OTHER_NAMES + names.TEST_OTHER_NAMES:
        every += group
    return _any_field(every)


@lru_cache(maxsize=None)
def _known() -> frozenset:
    """Typing one of these is never read as a typo."""
    return _listed() | _any_field(names.LOOK_ALIKES)


@lru_cache(maxsize=None)
def _medicines() -> frozenset:
    """The names of medicines among them."""
    every = [*names.KNOWN_MEDICINES, *(name for group in names.OTHER_NAMES for name in group)]
    return frozenset("".join(_words(MEDICATION, _plain(n))) for n in every) - {""}


@lru_cache(maxsize=None)
def _notes() -> frozenset:
    """Words in a bracket that name nothing."""
    return names.REMARK_WORDS | names.NOTE_WORDS | frozenset(
        word for reaction in pools.REACTIONS for word in reaction.lower().split())


@lru_cache(maxsize=None)
def _classes() -> frozenset:
    return frozenset(_words(ALLERGY, _plain(n)) for n in names.DRUG_CLASSES)


@lru_cache(maxsize=None)
def _brands() -> frozenset:
    return frozenset("".join(_words(MEDICATION, _plain(n))) for n in names.BRANDS_ONLY)


@lru_cache(maxsize=None)
def _phrases() -> tuple:
    """Test names that can stand inside a longer name, longest first."""
    found = {}
    for number, group in enumerate(names.TEST_OTHER_NAMES):
        for name in group:
            words = _words(TEST, _plain(name))
            if words:
                found[words] = f"#{number}"
    return tuple(sorted(found.items(), key=lambda item: -len(item[0])))


def _canonical(words: Tuple[str, ...]) -> Tuple[str, ...]:
    """Sorted words with each listed test name replaced, so "LFT, FBC" is "FBC and LFT"."""
    left, found = list(words), []
    for phrase, mark in _phrases():
        size, start = len(phrase), 0
        while start + size <= len(left):
            if tuple(left[start:start + size]) == phrase:
                found.append(mark)
                del left[start:start + size]
            else:
                start += 1
    return tuple(sorted(found + left))


# ---------------------------------------------------------------- names

def _all_medicines(words: Tuple[str, ...]) -> bool:
    """Whether these are names of medicines we know and nothing else."""
    return any("".join(words[:n]) in _medicines() and (n == len(words) or _all_medicines(words[n:]))
               for n in range(1, len(words) + 1))


def _inside(bracket: str) -> Tuple[str, ...]:
    """What a bracket names, without "with", "and" and "plus"."""
    return _words(MEDICATION, _JOINS.sub(" ", bracket))


def _joined(text: str) -> List[str]:
    """"Paracetamol (with codeine)" without its bracket, if the bracket holds medicines: the
    name before it is one half of a combination. "(with food)" is a remark and stays. "(plus
    codeine)" gives two forms, because "plus" can be a part of a name, as in "Calpol Plus"."""
    def without(group):
        return lambda bracket: (f" {bracket[group]} " if _all_medicines(_inside(bracket[2]))
                                else bracket[0])

    return list(dict.fromkeys(_WITH.sub(without(group), _plain(text)) for group in (1, 2)))


# ---------------------------------------------------------------- what is certain

def _plain_numbers(text: str) -> bool:
    """Whether every number can be read in one way only."""
    last = None  # where the number before ended, and its digits
    for run in _NUMBER_RUN.finditer(text):
        number, before, after = run.group(), text[:run.start()], text[run.end():]
        if before[-1:].isalpha():  # "B12", but not "inj10 mg" or "digoxin0.5"
            if not number.isdigit() or after[:1] in tuple(".,") or re.match(rf"\s*{_UNIT}(?![a-z])", after):
                return False
            last = None
            continue
        if (not _PLAIN_NUMBER.fullmatch(number) or not number.strip("0.,")
                or sum(c.isdigit() for c in number) > _MAX_DIGITS):
            return False
        # directly before it, or before the space: "inj. 5 mg" and "aspirin, 75 mg" are clear
        near = before.rstrip()
        if near == before:
            fine = not before or before[-1] in "([:=+-/"
        else:
            fine = near[-1:].isalnum() or near[-1:] in tuple("([)]:=+-/%&;") + ("",) or (
                near[-1] in ".," and near[-2:-1].isalpha())
        if not fine or not (after[:1].isalpha() or after[:1].isspace() or after[:1] in tuple(
                ")]:/%+-,;") + ("",)):
            return False
        if last:
            between = text[last[0]:run.start()].strip()
            if not (any(c.isalpha() or c in "%()[]" for c in between) or between in tuple("/:+")):
                return False  # nor a range, "2.5-5 mg"
            if between in (":", "in") and "." in last[1] + number:
                return False
            if between == "/" and (last[1] == "1" or len(last[1]) == len(number) == 1):
                return False  # "1/2", "1/150"
        last = run.end(), number
    return True


def _plain_salt(text: str) -> bool:
    """No strength in words, and beside "normal saline" only 0.9% and volumes."""
    if not _SALT.search(text):
        return True
    beside = {w for part in _BRACKET.findall(text) for w in _words(MEDICATION, part)}
    return (not set(re.findall(r"[^\W\d_]+", text)) & names.PART_WORDS
            and all(w in names.REMARK_WORDS or w in ("normal", "saline", "sodium", "chloride", "nacl")
                    for w in beside)
            and (not _NORMAL_SALINE.search(text) or _only_normal(text)))


def _plain_brackets(text: str) -> bool:
    """No bracket in another, and each holds one of these: only a strength or words of a
    remark, "(500 mg)", "(with food)", "(rash)"; after "with", "and" or "plus" only medicines
    we know; another listed name of the same thing, "phytomenadione (vitamin K)"; or a class
    beside a listed name, "Insulin (Lantus)"."""
    outside = _BRACKET.sub(" ", text)
    if re.search(r"[()\[\]]", outside):
        return False
    named = [_words(field, outside) for field in (MEDICATION, ALLERGY)]
    for inside in _BRACKET.findall(text):
        words, joins = _inside(inside), _JOINS.match(inside.strip())
        if all(w in (names.REMARK_WORDS if joins else _notes()) for w in words):
            continue
        if joins:
            fine = _all_medicines(words)
        else:
            fine = (not any(named) or words in _classes() or (*named[0], *words) in names.BRAND_BESIDE
                    or "".join(words) in _listed() and any(n in _classes() for n in named)
                    or any("".join(words) == "".join(name) for field, n in zip((MEDICATION, ALLERGY), named)
                           for name in _table(field).get("".join(n), ())))
        if not fine:
            return False
    return True


def _plain_order(text: str) -> bool:
    """Whether it is clear what a strength belongs to: it does not stand between two names,
    "Aspirin 75 mg and clopidogrel 300 mg", and two medicines have none on both sides."""
    text = _BARE.sub(" 0 ", _STRENGTH.sub(" 0 ", _plain_dose(text)))
    runs, words = [], []
    for word in re.findall(r"[^\W_]+", text):
        if word in _notes() or _JOINS.fullmatch(word):
            continue
        if not word.isdigit():
            words.append(word)
        if runs[-1:] != [word.isdigit()]:
            runs.append(word.isdigit())
    two = "".join(words) not in _listed() and any(
        _all_medicines(tuple(words[:n])) and _all_medicines(tuple(words[n:])) for n in range(1, len(words)))
    return runs.count(False) <= 1 and not (two and runs.count(True) > 1)


@lru_cache(maxsize=8192)
def _certain(text: str) -> bool:
    """The gate for medicines and allergens (third addition to amendment 7): whether the
    rules below can read this text in one way only. What they cannot is not asked by typing,
    and is wrong when it is typed. If a text gets through and is marked wrongly, make this
    narrower: do not teach the rules another spelling."""
    if any(c.isnumeric() and c not in "0123456789" for c in text):  # "\u00bd"
        return False
    if re.search(r"['\u2019]\s*[0-9]|[0-9]\s*['\u2019]", text):  # "0'5": _plain drops the mark
        return False
    text = _plain(text)
    if re.search(r"\+\s*(?:[)\]+]|$)", text):  # "Panadol+"
        return False
    return (_plain_numbers(text) and _plain_salt(text) and _plain_brackets(text)
            and _plain_order(text))


def _written_parts(field: str, written: str) -> List[Tuple[str, ...]]:
    """The names a written value gives: each part, then all of them together."""
    if field not in _FIELDS or not isinstance(written, str) or len(written) > _MAX_LENGTH:
        return []
    return _names_in(field, written) if field == TEST else list(dict.fromkeys(
        name for form in _joined(written)
        for name in _names_in(field, form, form != _plain(written))))


def _names_in(field: str, written: str, combined: bool = False) -> List[Tuple[str, ...]]:
    """The same, with every bracket as it stands. "Combined": a medicine from a bracket has
    joined the name before it, so that name is one we know."""
    parts = list(_parts(field, written))
    if field != TEST and len(parts) > 1:
        # A bracket counts on its own only if it is a listed name and not a class:
        # "(anaphylaxis)" or "(IV)" is no answer. Nor is another medicine, as in
        # "Apixaban (warfarin)", nor the class before a listed name, as in "Insulin (Lantus)".
        first, others = parts[0], [p for p in parts[1:] if p not in _classes()]
        named = combined or "".join(first) in _listed() and first not in _classes()
        listed = [p for p in others if "".join(p) in _listed() and (
            not named or "".join(p) in _brands() or p in _table(field).get("".join(first), ()))]
        alone = [] if first in _classes() and listed else [first]
        parts = alone + listed + [first + tuple(w for p in others for w in p)]
    elif len(parts) > 1:
        parts = [tuple(w for p in parts for w in p)]  # a test's bracket says more, not the same
    return parts


def askable_name(field: str, written: str) -> bool:
    """Whether this can be asked by typing its name: one to three words that matter, not
    counting the A of a test, nor what "(with codeine)" adds to a medicine."""
    if field not in _FIELDS or not isinstance(written, str) or len(written) > _MAX_LENGTH:
        return False
    if field != TEST and not _certain(written):
        return False
    return any(sum(field != TEST or w != "a" for w in p) <= _MAX_WORDS
               and any(c.isalpha() for w in p for c in w) for p in _names_in(field, written))


def _one_edit(a: str, b: str) -> bool:
    """One letter changed, missing or added, or two neighbours swapped. Digits are exact."""
    if a == b or abs(len(a) - len(b)) > 1 or re.findall("[0-9]", a) != re.findall("[0-9]", b):
        return False
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    if len(a) == len(b):
        swapped = a[start:start + 2] == b[start:start + 2][::-1] and a[start + 2:] == b[start + 2:]
        return swapped or a[start + 1:] == b[start + 1:]
    longer, shorter = (a, b) if len(a) > len(b) else (b, a)
    return longer[start + 1:] == shorter[start:]


def _letters(words) -> int:
    return sum(c.isalpha() for w in words for c in w)


def _one_slip(words: Tuple[str, ...], typed: Tuple[str, ...]) -> bool:
    """One slip in one of the longer words that does not make another name.

    With as many words as the name has, they are compared one by one: "CTA head" is no
    slip of "CT head". Otherwise a space was left out or added, and they are joined.
    """
    if set(words) <= set(typed):  # a further word is no slip: "Influenza B swab"
        return False
    entered = "".join(typed)
    # nor is the name without its letter: the b of "swab" is not the one of "Influenza B swab"
    if any(len(w) == 1 and w not in typed and any(
            entered == rest or _one_edit(rest, entered) for rest in _orders(words[:i] + words[i + 1:]))
            for i, w in enumerate(words)):
        return False
    slipped = False
    for order in permutations(words):
        for index, word in enumerate(order):
            before, after = "".join(order[:index]), "".join(order[index + 1:])
            if len(typed) == len(words):
                segment = typed[index] if order[:index] == typed[:index] \
                    and order[index + 1:] == typed[index + 1:] else ""
            elif (entered.startswith(before) and entered.endswith(after)
                    and len(entered) >= len(before) + len(after)):
                segment = entered[len(before):len(entered) - len(after)]
            else:
                segment = ""
            if (segment and _letters([word]) >= _TYPO_WORD and not _NUMERAL.fullmatch(word)
                    and _one_edit(word, segment)):
                if segment in _known():  # "TFT" for "LFT"
                    return False
                slipped = True
    return slipped


@lru_cache(maxsize=None)
def _left_out(field: str) -> tuple:
    """The longer words that do not matter, for a slip in one of them."""
    words = (names.TEST_FILLER_WORDS if field == TEST
             else names.FORMS | names.ROUTE_WORDS | names.ALLERGY_FILLER_WORDS)
    return tuple(w for w in words if len(w) >= _TYPO_WORD
                 and w not in {o for pair in names.OPPOSITES for o in pair})


def _is_exactly(field: str, parts: list, accepted: list, words: Tuple[str, ...]) -> bool:
    entered = "".join(words)
    return (any(entered in _orders(name) for name in accepted)
            or field == TEST and any(_canonical(words) == _canonical(part) for part in parts))


def _matches(field: str, parts: list, words: Tuple[str, ...]) -> bool:
    """Whether one typed part is one of the written names."""
    entered = "".join(words)
    accepted = []  # the word tuples that count, as written or listed
    for part in parts:
        accepted.append(part)
        for key in _orders(part):
            accepted += _table(field).get(key, ())
    if _is_exactly(field, parts, accepted, words):
        return True
    # a name we know is what it says, however close it is to the written one
    if entered in _known() or all(_letters(p) < _TYPO_LETTERS for p in parts):
        return False
    if any(_letters(name) >= _TYPO_LETTERS and len(name) <= 4 and _one_slip(name, words)
           for name in accepted):
        return True
    # the one slip may be in a word that does not matter: "Troponin levle"
    for index, word in enumerate(words):
        rest = words[:index] + words[index + 1:]
        if rest and word not in _known() and _is_exactly(field, parts, accepted, rest) and any(
                _one_edit(plain, word) for plain in _left_out(field)):
            return True
    return False


def same_name(field: str, written: str, entered: str) -> bool:
    """Whether what was typed names the written medicine, allergen or test."""
    if not askable_name(field, written):
        return False
    if not isinstance(entered, str) or len(entered) > _MAX_LENGTH:
        return False
    if field != TEST and not _certain(entered):
        return False
    if _contradicts(field, written, entered):
        return False
    parts = _written_parts(field, written)
    for form in ([entered] if field == TEST else _joined(entered)):
        typed = _parts(field, form)
        # every typed part must be right, so a second name in brackets cannot be a second guess
        if typed and (field != TEST and all(_matches(field, parts, words) for words in typed)
                      or _matches(field, parts, tuple(w for words in typed for w in words))):
            return True
    return False


# ---------------------------------------------------------------- doses

# a comma or a space only between groups of three, so "0,125" is not read as 125
_AMOUNT = re.compile(r"(?:[1-9][0-9]{0,2}(?:(?:,[0-9]{3})+|(?: [0-9]{3})+)|[0-9]+)(?:\.[0-9]+)?"
                     r"|\.[0-9]+")


def read_amount(text: str) -> Optional[float]:
    """One plain positive number, or None."""
    if not isinstance(text, str):
        return None
    text = text.strip()
    if len(text) > 15 or not _AMOUNT.fullmatch(text):
        return None
    value = float(text.replace(",", "").replace(" ", ""))
    return value if value > 0 else None


_LONG_UNITS = {"milligram": "mg", "milligrams": "mg", "gram": "g", "grams": "g", "gm": "g",
               "iu": "units", "millilitre": "ml", "millilitres": "ml", "milliliter": "ml",
               "milliliters": "ml"}


def _written_dose(written: str):
    """(amount, unit) of a written dose, or None."""
    from app.domain.receiver_check import parse_dose

    if not isinstance(written, str) or len(written) > _MAX_LENGTH:
        return None
    number = re.match(r"[0-9., ]*[0-9]", written.strip())
    # parse_dose drops any comma before three digits, so the number is read here first
    if not number or read_amount(number.group()) is None:
        return None
    unit = written.strip()[number.end():].strip()
    parsed = parse_dose(number.group().replace(" ", "").replace(",", "")
                        + _LONG_UNITS.get(unit.lower(), unit))
    if not parsed or parsed[3] not in UNITS:
        return None
    return read_amount(number.group()), parsed[3]


def askable_dose(written: str) -> bool:
    """One number and one known unit."""
    return _written_dose(written) is not None


def same_dose(written: str, amount: str, unit: str) -> bool:
    """The same amount after conversion between g, mg and mcg; other units as written."""
    from app.domain.receiver_check import _UNITS, _dose_key

    expected, value = _written_dose(written), read_amount(amount)
    if expected is None or value is None or not isinstance(unit, str):
        return False
    unit = unit.strip().lower()
    unit = _UNITS.get(unit, unit)
    return unit in UNITS and _dose_key(value, unit) == _dose_key(*expected)


# ---------------------------------------------------------------- times

def same_time(expected: datetime, entered: datetime, zone: tzinfo) -> bool:
    """At most 30 minutes either side. ``expected`` is naive UTC, ``entered`` local."""
    try:
        if entered.tzinfo is not None:
            return False
        expected = expected.replace(second=0, microsecond=0)  # the page shows minutes
        for fold in (0, 1):  # a local time happens twice when the clock goes back
            local = entered.replace(tzinfo=zone, fold=fold)
            utc = local.astimezone(timezone.utc)
            # a time the clock skipped does not come back the same, and has one reading
            if fold and utc.astimezone(zone).replace(tzinfo=None) != local.replace(tzinfo=None):
                continue
            if abs(utc.replace(tzinfo=None) - expected) <= _TOLERANCE:
                return True
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False
    return False
