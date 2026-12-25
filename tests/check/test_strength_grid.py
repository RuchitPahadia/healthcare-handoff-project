"""Every way we know to write a strength beside a name, against every other: the same amount is
right and any other is wrong. The amounts are known here, and not read by the app's own code.

Single examples missed wrong strengths three times (amendment 7 of docs/EVALUATION.md and its
additions). A number that can be read in two ways is not asked by typing, and is wrong when typed."""

from itertools import product
from random import Random

import pytest

from app.domain.answers import askable_name, same_name

AMOUNTS = (0.05, 0.125, 0.25, 0.5, 1, 1.25, 1.5, 2.5, 5, 10, 12.5, 15, 25, 50, 125, 250, 500,
           1000, 1250, 5000)
CLEAR = (" ", ": ", ":", " - ", "-", " -", "=", " = ", " (", ", ", " inj ", " inj. ", " tab. ",
         " IV ", "\t", "/")  # what may stand between a name and its strength
ODD = (",", " tab.", " @ ", ".", "...", " ~", " .", " x", "'", " '", " ,", " <", " \u2212", "\u00b7", "")
SALINE = {1: ("normal saline", "Normal-saline"),
          1 / 2: ("1/2 normal saline", "1/2-normal saline", "\u00bd normal saline", "\u00bd-normal saline",
                  "half normal saline", "Half-normal saline", "half-strength normal saline",
                  "(1/2) normal saline", "1:2 normal saline", "0.5 normal saline", "50% normal saline",
                  "normal saline 1/2", "normal saline (half strength)", "1 in 2 normal saline"),
          1 / 4: ("1/4 normal saline", "\u00bc normal saline", "quarter-normal saline"),
          1 / 3: ("1/3 normal saline", "1/3-normal saline", "one-third normal saline"),
          1 / 5: ("1/5 normal saline", "1/5-normal saline", "1 in 5 normal saline"),
          3 / 4: ("3/4 normal saline",)}


def ways(mg: float) -> list:
    """(number with unit, whether it is clear) for this many mg. "1,250" is left out for 1.25:
    it means 1250."""
    found = []
    for amount, unit in ((mg, "mg"), (mg * 1000, "mcg"), (mg / 1000, "g")):
        plain = f"{amount:.7f}".rstrip("0").rstrip(".")
        whole, _, rest = plain.partition(".")
        short = len(whole + rest) <= 7
        found += [(f"{plain} {unit}", short), (f"{plain}{unit}", short)]
        if rest:
            found += [(f"{plain}0 {unit}", len(whole + rest) <= 6)]
            if whole == "0" or len(rest) != 3:
                found += [(f"{whole},{rest} {unit}", False)]
            if whole == "0":
                found += [(f".{rest} {unit}", False)]
        elif len(whole) > 3:
            found += [(f"{int(whole):,} {unit}", short)]
    return found


def written(name: str, between: str, number: str) -> str:
    return f"{name}{between}{number}{')' if between == ' (' else ''}"


@pytest.mark.parametrize("name", ["Digoxin", "Warfarin"])
def test_only_the_same_strength_is_right(name):
    draws, faults, asked = Random(name), [], 0
    for mg, between in product(AMOUNTS, CLEAR + ODD):
        for number, clear in ways(mg):
            text = written(name, between, number)
            if askable_name("MEDICATION", text) != (clear and between in CLEAR):
                faults.append((text, "asked" if clear else "not asked"))
            asked += askable_name("MEDICATION", text)
            for other in draws.sample(AMOUNTS, 5) + [mg, mg * 10, mg / 10, mg * 1000, mg / 1000]:
                way = draws.choice(CLEAR if draws.random() < 0.7 else ODD)
                said, plain = draws.choice(ways(other))
                typed = written(name.lower(), way, said)
                right = (round(other, 7) == round(mg, 7) and clear and plain and between in CLEAR
                         and way in CLEAR)
                if same_name("MEDICATION", text, typed) != right:
                    faults.append((text, typed))
    assert asked > 1500
    assert faults == []


def test_a_part_of_normal_saline_is_another_strength():
    forms = ("{}", "{} 500 ml", "IV {}", "{} (IV)", "{} + dextrose", "{} (0.9%)")
    faults = []
    for (part, names), (other, others) in product(SALINE.items(), SALINE.items()):
        for name, form, typed in product(names, forms, others):
            text = form.format(name)
            if askable_name("MEDICATION", text) != (part == 1):
                faults.append((text, "asked"))
            if part * other != 1 and (same_name("MEDICATION", text, typed)
                                      or same_name("MEDICATION", typed, text)):
                faults.append((text, typed))
    for part, names in SALINE.items():
        percent = f"{0.9 * part:.4g}"
        for name, typed in product(names, sum(SALINE.values(), ())):
            text = f"Sodium chloride {percent}% ({name})"
            if part != 1 and (askable_name("MEDICATION", text) or same_name("MEDICATION", text, typed)):
                faults.append((text, typed))
            plain = f"Sodium chloride {percent}%"
            if same_name("MEDICATION", plain, typed) != (part == 1 and typed in SALINE[1]):
                faults.append((plain, typed))
    assert faults == []
