"""FAKE DATA. Nobody took part. Invented numbers with a KNOWN difference, to test the analysis.

`write` makes a folder that looks like an export that two people have scored. It is written to
the temporary folder of a test and nowhere else. Never report anything that comes from here.
"""

import csv
import random

from app.study.assign import C, N, R
from app.study.records import ANSWERS, COLUMNS, PARTICIPANTS, RATINGS, SHEET_COLUMNS, SHEETS, STEPS

# How many more facts each of 20 FAKE people recalls with the check.
# Of 6 asked facts: 18 more in all, and 18 / (20 x 6) is 15 points.
FAKE_ASKED = [2, 1, 1, 0, 1, 2, 1, -1, 1, 2, 0, 1, 1, 2, 0, 1, 1, 1, 0, 1]
# Of 10 unasked facts: none in all.
FAKE_UNASKED = [1, -1, 0, 2, -2, 0, 1, -1, 0, 0, 1, -1, 2, -2, 0, 0, 1, -1, 0, 0]
NOTHING = [1, -1, 0, 1, -1, 0, 0, 1, -1, 0, 1, -1, 0, 0, 1, -1, 0, 1, -1, 0]
# seconds longer with the check: 60 on average
FAKE_SECONDS = [40, 80, 60, 50, 70] * 4

CASES = [("case1", 2), ("case2", 4)], [("case3", 2), ("case4", 4)]  # (case, how many asked)
SLIP = 8  # the number of the question with the slip in every FAKE case


class Fake:
    """The rows of an export, to be changed by a test before they are written."""

    def __init__(self, asked=FAKE_ASKED, unasked=FAKE_UNASKED, conditions=(N, C)):
        self.rows = {name: [] for name in (*COLUMNS, *SHEETS)}
        self._ids = iter(sorted({"".join(random.Random(n).choices("bcdfghjkm", k=10))
                                 for n in range(20_000)}))
        for person, more in enumerate(zip(asked, unasked), 1):
            self._person(person, more, conditions)

    def _person(self, person, more, conditions):
        self.rows[PARTICIPANTS].append(dict(
            participant=person, conditions=len(conditions), year_of_study=3, status="finished",
            stop_reason="", seconds=2000))
        self.rows[RATINGS].append(dict(participant=person, demanding=5, annoying=3, would_use=6))
        halves = (CASES[0], CASES[1], [("case5", 2), ("case6", 4)])
        for condition, cases in zip(conditions, halves):
            gain = more if condition == C else (0, 0)
            # 3 of the 6 asked and 5 of the 10 unasked are right without the check
            right = {True: 3 + gain[0], False: 5 + gain[1]}
            for case, asked in cases:
                seconds = 90 + (FAKE_SECONDS[person % 20] if condition == C else 0)
                self._step(person, "CASE", case, condition, seconds, asked)
                self._step(person, "RECALL", case, condition, 60, asked)
                for question in range(1, 9):
                    is_asked = question <= asked
                    mark = right[is_asked] > 0
                    right[is_asked] -= 1
                    self._answer(person, case, condition, question, is_asked, mark)

    def _step(self, person, kind, case, condition, seconds, asked):
        self.rows[STEPS].append(dict(
            participant=person, kind=kind, case=case, condition=condition, opened_s=0,
            finished_s=seconds, seconds=seconds, said_back=0, override=0, facts_asked=asked,
            **(dict(checks_answered=2, first_missed=1, checks_failed=1, restarts=0)
               if (kind, condition) == ("CASE", C) else {})))

    def _answer(self, person, case, condition, question, asked, mark):
        key = next(self._ids)
        self.rows[ANSWERS].append(dict(
            id=key, participant=person, case=case, condition=condition, question_number=question,
            question="FAKE?", answer="FAKE", asked=int(asked), came_up=int(asked),
            slip=int(question == SLIP), answered_s=900))
        for sheet in SHEETS:
            self.rows[sheet].append(dict(
                id=key, question="FAKE?", answer="FAKE", record="FAKE", sent="FAKE",
                right_by_record=int(mark), right_by_sent=""
                if question != SLIP else int(not mark)))

    def of(self, name, **wanted):
        """The rows of a file with these values."""
        return [r for r in self.rows[name] if all(r[k] == v for k, v in wanted.items())]

    def drop(self, name, rows):
        gone = {id(r) for r in rows}
        self.rows[name] = [r for r in self.rows[name] if id(r) not in gone]

    def write(self, folder, delimiter=","):
        folder.mkdir(parents=True, exist_ok=True)
        columns = {**COLUMNS, **{sheet: SHEET_COLUMNS for sheet in SHEETS}}
        for name, rows in self.rows.items():
            with (folder / name).open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.DictWriter(file, columns[name], delimiter=delimiter)
                writer.writeheader()
                writer.writerows(rows)
        return folder


def three(asked=FAKE_ASKED, unasked=FAKE_UNASKED):
    return Fake(asked, unasked, conditions=(N, C, R))
