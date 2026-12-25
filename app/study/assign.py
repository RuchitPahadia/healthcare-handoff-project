"""Which case comes when, with which condition: made once from a seed, then committed.

Two conditions: blocks of four people, in the order N C C N or C N N C. Three conditions:
blocks of six, each order forwards and then backwards. Within a block every case is used
equally often with each condition, and everybody gets one stable and one unstable patient
in each condition.
"""

import csv
import io
from itertools import permutations
from pathlib import Path
from random import Random
from typing import Dict, List, Tuple

from app.study.place import assignment_file

SEED = 20261228
PEOPLE = 48
N, C, R = "N", "C", "R"
CONDITIONS = {2: (N, C), 3: (N, C, R)}
HEADER = ["participant", "position", "case", "condition"]

Split = Dict[str, Tuple[str, str]]  # condition: (stable case, unstable case)


def _block_of_four(rng: Random, stable: List[str], unstable: List[str]) -> List[Tuple[Split, tuple]]:
    """The four ways to share out two stable and two unstable cases. Opposite ways get
    opposite orders."""
    block = []
    for swap in (0, 1):
        both = [(N, C, C, N), (C, N, N, C)]
        rng.shuffle(both)
        for i, order in enumerate(both):
            j = i ^ swap
            block.append(({N: (stable[i], unstable[j]), C: (stable[1 - i], unstable[1 - j])},
                          order))
    return block


def _block_of_six(rng: Random, stable: List[str], unstable: List[str]) -> List[Tuple[Split, tuple]]:
    """Each order of the conditions, and each way to share out the cases, once."""
    orders, first, second = (list(permutations(p)) for p in (CONDITIONS[3], stable, unstable))
    for column in (orders, first, second):
        rng.shuffle(column)
    return [({c: (s[k], u[k]) for k, c in enumerate(CONDITIONS[3])}, order + order[::-1])
            for order, s, u in zip(orders, first, second)]


def assignment(conditions: int, stable: List[str], unstable: List[str]) -> List[tuple]:
    """Rows of (participant, position, case, condition)."""
    rng = Random(f"{SEED}|{conditions}")
    block = _block_of_four if conditions == 2 else _block_of_six
    people: List[Tuple[Split, tuple]] = []
    while len(people) < PEOPLE:
        fresh = block(rng, stable[:conditions], unstable[:conditions])
        rng.shuffle(fresh)
        people += fresh
    rows = []
    for number, (split, order) in enumerate(people, 1):
        # which of a condition's two patients comes first is left to chance
        waiting = {c: rng.sample(cases, 2) for c, cases in split.items()}
        rows += [(number, position, waiting[c].pop(), c) for position, c in enumerate(order, 1)]
    return rows


def as_csv(rows: List[tuple]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return out.getvalue()


def read_rows(path: Path) -> List[tuple]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return [(int(r["participant"]), int(r["position"]), r["case"], r["condition"])
                for r in csv.DictReader(file)]


def orders(rows: List[tuple]) -> Dict[int, List[Tuple[str, str]]]:
    """{participant: [(case, condition), ...]} in the order of the positions."""
    found: Dict[int, List[Tuple[str, str]]] = {}
    for number, _, case, condition in sorted(rows):
        found.setdefault(number, []).append((case, condition))
    return found


def committed(conditions: int) -> List[tuple]:
    """The rows of study/assignment-2.csv or -3."""
    return read_rows(assignment_file(conditions))
