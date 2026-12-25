"""The list of who sees what, when and with which condition."""

from collections import Counter

import pytest

from app.study import __main__ as cli
from app.study.assign import CONDITIONS, PEOPLE, C, N, assignment, committed, orders
from app.study.cases import by_severity, load_cases

STABLE, UNSTABLE = by_severity(load_cases()[1])
BLOCK = {2: 4, 3: 6}
both = pytest.mark.parametrize("conditions", [2, 3])


def blocks(conditions):
    people, size = orders(committed(conditions)), BLOCK[conditions]
    return [[people[n] for n in range(first, first + size)]
            for first in range(1, PEOPLE + 1, size)]


@both
def test_the_committed_list_is_the_one_of_the_seed(conditions):
    assert committed(conditions) == assignment(conditions, STABLE, UNSTABLE)


@both
def test_everybody_sees_each_case_once_and_two_with_each_condition(conditions):
    people = orders(committed(conditions))

    assert list(people) == list(range(1, PEOPLE + 1))
    for order in people.values():
        assert sorted(case for case, _ in order) == sorted(
            STABLE[:conditions] + UNSTABLE[:conditions])
        for condition in CONDITIONS[conditions]:
            mine = [case for case, c in order if c == condition]
            assert len(mine) == 2 and len(set(mine) & set(STABLE)) == 1


@both
def test_within_a_block_each_case_has_each_condition_equally_often(conditions):
    for block in blocks(conditions):
        pairs = Counter(pair for order in block for pair in order)
        assert set(pairs.values()) == {2}
        assert len(pairs) == conditions * 2 * conditions


def test_with_two_conditions_half_of_a_block_starts_with_each():
    for block in blocks(2):
        found = Counter("".join(c for _, c in order) for order in block)
        assert found == {N + C + C + N: 2, C + N + N + C: 2}


def test_with_three_conditions_a_block_holds_every_order_once():
    for block in blocks(3):
        found = ["".join(c for _, c in order) for order in block]
        assert len(set(found)) == 6
        assert all(order == order[::-1] for order in found)


def test_the_command_writes_the_list_and_never_changes_one(tmp_path, capsys):
    assert cli.main(["assign", "--out", str(tmp_path)]) == 0
    assert cli.main(["assign", "--out", str(tmp_path)]) == 0
    assert "already" in capsys.readouterr().out

    file = tmp_path / "assignment-2.csv"
    changed = file.read_text(encoding="utf-8").replace("1,1,case", "1,1,other", 1)
    file.write_text(changed, encoding="utf-8")
    assert cli.main(["assign", "--out", str(tmp_path)]) == 1
    assert "not changed" in capsys.readouterr().err
    assert file.read_text(encoding="utf-8") == changed
