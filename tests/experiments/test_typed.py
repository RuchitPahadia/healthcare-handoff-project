"""The simulation itself: that it reads every question, and that it counts what it says."""

import json
from random import Random

import pytest

from experiments.receiver import typed
from experiments.stats import rate

SMALL = (7, (8, 60), 4, 2)  # seed, (learning seed, learning cases), single checks, all attempts


@pytest.mark.parametrize("content", typed.CONTENTS)
def test_a_cell_plays_every_attacker_and_twice_the_same(content):
    # an unknown question, or an answer the app cannot read, would raise
    first = typed.cell((*SMALL, content, "WATCHER"))
    assert set(first["attackers"]) == set(typed.ATTACKERS)
    for rows in first["attackers"].values():
        assert (rows["single"]["n"], rows["first_failure"]["n"], rows["all"]["n"]) == (4, 4, 2)
    assert first["reader"]["no luck"]["n"] == 4
    assert typed.cell((*SMALL, content, "WATCHER")) == first


def test_a_cell_that_was_stopped_ends_with_the_same_numbers(tmp_path, monkeypatch):
    job, steps = (*SMALL, "realistic", "UNSTABLE"), tmp_path / "cell.steps"
    whole, attack, played = typed.cell(job), typed.attack, []

    def stops(*args):
        played.append(args[4])
        if len(played) == 11:
            raise KeyboardInterrupt
        return attack(*args)

    monkeypatch.setattr(typed, "attack", stops)
    with pytest.raises(KeyboardInterrupt):
        typed.cell(job, steps)
    assert len(json.loads(steps.read_text(encoding="utf-8"))) == 3  # 4 + 2 + 4 were finished
    assert typed.cell(job, steps) == whole
    assert played.count("random") == 6  # and not played again


def test_a_run_that_was_stopped_goes_on_with_the_cells_it_has(tmp_path, monkeypatch):
    monkeypatch.setattr(typed, "cell", lambda job, steps, until: {"job": list(job[4:])})
    first = typed.play(7, 4, 2, (8, 60), 1, str(tmp_path))
    kept = sorted(tmp_path.glob("after-*.json"))
    assert len(first) == len(kept) == 6
    kept[0].unlink()
    monkeypatch.setattr(
        typed, "cell", lambda job, steps, until: {"job": list(job[4:]), "again": True})
    second = typed.play(7, 4, 2, (8, 60), 1, str(tmp_path))
    assert sum("again" in row for row in second) == 1
    assert [row["job"] for row in second] == [row["job"] for row in first]


def test_a_run_out_of_time_says_so_and_writes_no_report(tmp_path):
    with pytest.raises(SystemExit) as stopped:
        typed.main(["--raw", str(tmp_path / "raw.json"), "--single", "2", "--all", "1",
                    "--learning-cases", "20", "--processes", "1", "--minutes", "0.00001",
                    "--keep", str(tmp_path / "cells")])
    assert stopped.value.code == 3 and not (tmp_path / "raw.json").exists()


def test_the_target_needs_the_upper_end_of_the_interval():
    assert typed.verdict(rate(10, 2000)) == "met"  # 0.5%, at most 0.9%
    assert typed.verdict(rate(19, 2000)) == "not shown"  # 0.95%
    assert typed.verdict(rate(20, 2000)) == "missed"  # 1.0% is not below 1%


def share(questions, accepted, key):
    failed = [typed.reader(questions, Random(i), accepted)[key] for i in range(4000)]
    return sum(failed) / len(failed)


def test_the_reader_pays_for_missed_facts_and_refused_misspellings():
    choices, names = ["CHOICE"] * 3, ["NAME"] * 3
    # 1 - 0.9^3, and with a lucky guess 1 - 0.925^3
    assert share(choices, [], "no luck") == pytest.approx(0.271, abs=0.03)
    assert share(choices, [], "0.00") == pytest.approx(0.209, abs=0.03)
    # a name cannot be guessed, and only a refused misspelling costs anything
    assert share(names, [True], "0.20") == pytest.approx(0.271, abs=0.03)
    assert share(names, [False], "0.20") == pytest.approx(1 - 0.72 ** 3, abs=0.03)
    assert share(choices, [False], "0.20") == share(choices, [False], "0.00")


def test_the_report_names_the_best_attacker_of_each_cell(tmp_path):
    cells = [typed.cell((*SMALL, "one fact", "STABLE"))]
    cells[0]["attackers"]["commonest"]["single"] = rate(4, 4)
    for name in set(typed.ATTACKERS) - {"commonest"}:
        cells[0]["attackers"][name]["single"] = rate(1, 4)
    cells = json.loads(json.dumps(cells))
    text = typed.markdown({"name": "typed", "before": cells, "after": cells})
    row = next(line for line in text.splitlines() if line.startswith("| one fact | STABLE | after"))
    assert row.endswith("| commonest 100.0% | missed |")
