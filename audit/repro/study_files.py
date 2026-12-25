"""The study analysis on files that are damaged, contradict each other or come from few people.

FAKE data of tests/study throughout. Every damaged folder should be refused.
"""

import random
import shutil
import tempfile
from pathlib import Path

from app.study import analysis
from app.study.place import StudyRefused
from app.study.records import ANSWERS, PARTICIPANTS, RATINGS, SHEETS, STEPS
from audit.repro.common import verdict
from tests.study.FAKE_export import Fake

folder, faults = Path(tempfile.mkdtemp()), 0


def run(name: str, change) -> None:
    """The mean for all facts after this change, or how it ended."""
    global faults
    fake = Fake()
    change(fake)
    try:
        result = analysis.compute(fake.write(folder / name))
        row = next(r for r in result["recall"] if r["facts"] == "all")
        end = f"mean {row['mean']:+.2f} points, {row['people']} people"
        faults += name != "intact" and " in an answer" not in name  # those are to be analysed
    except StudyRefused as refused:
        end = f"refused: {str(refused)[:90]}"
    except Exception as error:
        end = f"CRASH {type(error).__name__}: {error}"
        faults += 1
    print(f"{name:28} {end}")


def pasted(mark):
    def change(fake):
        fake.rows[ANSWERS][0]["answer"] = f"aspirin{mark}75"
    return change


def lines_lost(fake):
    fake.drop(ANSWERS, lost := fake.of(ANSWERS, condition="N", question_number=1))
    for sheet in SHEETS:
        fake.drop(sheet, [r for r in fake.rows[sheet] if r["id"] in {a["id"] for a in lost}])


def twice(fake):
    for sheet in SHEETS:
        fake.rows[sheet] += [{**r, "right_by_record": 0, "right_by_sent": 0} for r in fake.rows[sheet]]


def swapped(fake):
    for row in fake.rows[ANSWERS]:
        row["condition"] = {"N": "C", "C": "N"}[row["condition"]]


def words(fake):
    for row in fake.rows[ANSWERS]:
        row["asked"] = "TRUE" if row["asked"] else "FALSE"


run("intact", lambda fake: None)
run("U+2028 in an answer", pasted("\u2028"))
run("vertical tab in an answer", pasted("\v"))
run("recall lines lost", lines_lost)
run("answers twice", lambda fake: fake.rows[ANSWERS].extend(fake.of(ANSWERS, condition="C")))
run("every sheet line twice", twice)
run("conditions swapped", swapped)
run("person not in the list", lambda fake: fake.drop(PARTICIPANTS, fake.of(PARTICIPANTS, participant=1)))
run("asked written TRUE, FALSE", words)
run("a line of a handoff lost", lambda fake: fake.drop(STEPS, fake.of(STEPS, kind="CASE")[:1]))
run("a line of ratings lost", lambda fake: fake.rows[RATINGS].pop())
run("a person's steps lost", lambda fake: fake.drop(STEPS, fake.of(STEPS, participant=2)))

print("\nno true difference, 200 draws: how often does the interval leave out 0, and how often "
      "does the report say so?")
analysis.RESAMPLES = 2_000
rng = random.Random(1)
for people in (2, 3, 5, 12, 24):
    left_out = said = 0
    for _ in range(200):
        values = [rng.gauss(0, 25) for _ in range(people)]
        low, high = analysis.interval(values)
        left_out += low > 0 or high < 0
        said += "The whole interval" in analysis._reading("All facts", {
            "people": people, "mean": sum(values) / people, "interval": (low, high)}, "points")
    print(f"{people:3} people: {left_out / 2:.1f}% leave it out, said in {said / 2:.1f}%")
    faults += said / 2 > 8
shutil.rmtree(folder, ignore_errors=True)
verdict(bool(faults))
