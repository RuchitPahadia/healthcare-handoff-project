"""The measurement of Amendments 5 and 6: that its lists are those of the app, and that it repeats."""

import json

from app.api.v1.serializers import entries_for
from app.dependencies import CurrentUser
from app.domain import receiver_check as rc
from app.models.handoff import Handoff
from app.services import views
from experiments.receiver import further, typed, unopened
from types import SimpleNamespace

import pytest

SMALL = (7, (8, 60), 4, 2)  # seed, (learning seed, learning cases), single checks, all attempts


def test_the_new_lists_are_what_the_app_shows():
    """Nothing is taken from the attacker that the app still gives, and nothing added."""
    app = unopened.App(5)
    handoff = app.db.get(Handoff, app.handoff("WATCHER", "realistic", 1))
    names = views.labels(app.db)
    world = typed.world_of(typed.case_of(5, 1), "realistic", "WATCHER", typed.Learned(6, 40),
                           names, names[app.sender])
    world.seen_in_lists = SimpleNamespace(summary=frozenset("x"), titles=["y"], severity="WATCHER")
    receiver = CurrentUser(user_id=app.receiver, email="receiver@example.com", role="doctor")

    [entry] = entries_for(app.db, receiver, [handoff])
    new = unopened.new_lists(world)

    given = {k: v for record in new.lists for k, v in record.items() if k != "kind"}
    due = rc.format_datetime(handoff.follow_up_deadline)
    assert given == {"severity": "Watcher", "due": due, "date": due.split(",")[0]}
    assert (entry.illness_severity, entry.follow_up_deadline[:10]) == (
        "WATCHER", handoff.follow_up_deadline.isoformat()[:10])
    hidden = (entry.diagnosis_summary, entry.priority, entry.version, entry.content_version)
    assert hidden == (None,) * 4
    assert (new.seen_in_lists.summary, new.seen_in_lists.titles) == (frozenset(), [])
    left = (typed.read_time(given["due"]) - world.now).total_seconds() / 60
    assert new.seen_in_lists.minutes == left  # what 7c compares deadlines with is on the list
    assert new.hunch == [{"kind": "ILLNESS", "priority": "High"}]
    assert "priority" in world.lists[0]  # the old world is left alone


def test_the_new_attackers_are_told_the_priority_of_the_test_handoffs():
    """The learning cases would tell them "Critical" for unstable, which is never right here."""
    app = unopened.App(5)
    for severity in ("STABLE", "WATCHER", "UNSTABLE"):
        handoff = app.db.get(Handoff, app.handoff(severity, "one fact", 1))
        guess = unopened.PRIORITY_OF[rc.SEVERITY_LABELS[severity]]
        assert guess == rc.PRIORITY_LABELS[handoff.priority.value]


def test_7c_weighs_a_learning_case_by_how_near_its_deadline_is():
    """Amendment 6: minus 4 for every 120 minutes between the two, by 16 at most. Else it is 7b."""
    cases = further.Cases(40, 8)
    shown = SimpleNamespace(summary=frozenset(), titles=[], severity="STABLE",
                            minutes=cases.deadlines[0] + 30)
    plain = further.Model(cases, unopened.PARAMS, shown).base
    near = further.Model(cases, unopened.WITH_DEADLINE, shown).base

    lost = [before - after for before, after in zip(plain, near)]
    apart = [abs(minutes - shown.minutes) for minutes in cases.deadlines]
    assert lost == pytest.approx([min(4 * minutes / 120, 16) for minutes in apart])
    assert lost[0] == pytest.approx(1) and max(lost) == 16
    assert {k: v for k, v in unopened.WITH_DEADLINE.items() if k != "deadline"} == unopened.PARAMS


def test_a_cell_repeats_and_leaves_the_registered_attackers_alone():
    job = (*SMALL, "realistic", "WATCHER")

    first = unopened.whole_cell(job)

    assert unopened.whole_cell(job) == first
    registered = typed.cell(job)["attackers"]
    assert {name: first["attackers"][name] for name in registered} == registered
    assert set(first["attackers"]) == set(unopened.ATTACKERS)
    assert "post_due" in unopened.SIDES["after"] and "post_due" not in unopened.SIDES["before"]
    assert first["attackers"]["lists_new"]["all"]["n"] == 2
    assert "all" not in first["attackers"]["post"]
    assert first["before"] in unopened.SIDES["before"] and first["after"] in unopened.SIDES["after"]


def test_kept_files_belong_to_their_learning_cases(tmp_path):
    """The added attackers played on with what they had learnt in another run."""
    names = lambda: {path.name for path in tmp_path.iterdir()}
    one = (*SMALL, "realistic", "STABLE")
    other = tuple((learning[0] + 1, learning[1]) if isinstance(learning, tuple) else learning
                  for learning in one)
    assert one != other
    unopened.whole_cell(one, str(tmp_path))
    before = names()
    unopened.whole_cell(other, str(tmp_path))
    assert len(names()) == 2 * len(before)


def test_a_run_that_was_stopped_goes_on_and_ends_the_same(tmp_path, capsys):
    small = ["--single", "2", "--all", "1", "--learning-cases", "20", "--processes", "1"]
    unopened.main(["--out", str(tmp_path / "whole"), *small])
    try:
        unopened.main(["--out", str(tmp_path / "parts"), *small, "--minutes", "0.00001",
                       "--keep", str(tmp_path / "steps")])
        raise AssertionError("it had no time and must stop")
    except SystemExit as stopped:
        assert stopped.code == 3
    assert not (tmp_path / "parts").exists()
    unopened.main(["--out", str(tmp_path / "parts"), *small, "--keep", str(tmp_path / "steps")])

    whole, parts = (json.loads((tmp_path / d / "unopened.json").read_text(encoding="utf-8"))
                    for d in ("whole", "parts"))
    assert parts["cells"] == whole["cells"] and len(whole["cells"]) == 6
    assert "best after" in (tmp_path / "parts" / "unopened.md").read_text(encoding="utf-8")
