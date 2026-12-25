"""The analysis on FAKE data whose difference is known. No number here is a result."""

import json

import pytest

from app.study import __main__ as cli
from app.study import analysis
from app.study.analysis import agreement, compute, interval, report
from app.study.place import StudyRefused
from app.study.records import ANSWERS, PARTICIPANTS, RATINGS, SHEETS, STEPS
from tests.study.FAKE_export import (
    FAKE_SECONDS, FAKE_UNASKED, NOTHING, SLIP, Fake, three)


@pytest.fixture(autouse=True)
def fewer_resamples(request, monkeypatch):
    """Enough for most tests. Those marked here run the analysis as it is."""
    if request.node.get_closest_marker("usefixtures") is None:
        monkeypatch.setattr(analysis, "RESAMPLES", 1000)


@pytest.fixture
def as_it_is():
    assert (analysis.RESAMPLES, analysis.SEED) == (10_000, 20261228)


full = pytest.mark.usefixtures("as_it_is")


@pytest.fixture
def twenty_are_enough(monkeypatch):
    """The FAKE data has 20 people. Below the limit the report draws no conclusion."""
    monkeypatch.setattr(analysis, "ENOUGH_PEOPLE", 20)


def found(result, facts, basis="record", rule="both", minus="N"):
    return next(r for r in result["recall"] if (r["facts"], r["basis"], r["rule"], r["minus"])
                == (facts, basis, rule, minus))


@full
def test_it_finds_the_known_difference_on_the_asked_facts_only(tmp_path, twenty_are_enough):
    result = compute(Fake().write(tmp_path))

    asked, unasked, every = (found(result, facts) for facts in ("asked", "unasked", "all"))
    assert asked["mean"] == pytest.approx(15)
    assert unasked["mean"] == pytest.approx(0)
    assert every["mean"] == pytest.approx(100 * 18 / (20 * 16))
    assert asked["interval"][0] > 0
    assert unasked["interval"][0] < 0 < unasked["interval"][1]
    assert asked["people"] == 20 and len(asked["by_person"]) == 20
    assert asked["by_person"]["1"] == pytest.approx(100 * 2 / 6)
    text = report(result)
    assert "Asked facts: +15.0 points" in text and "The whole interval is above 0." in text
    assert "Unasked facts: +0.0 points" in text


@full
def test_it_finds_no_difference_where_there_is_none(tmp_path, twenty_are_enough):
    result = compute(Fake(NOTHING, FAKE_UNASKED).write(tmp_path))

    for facts in ("all", "asked", "unasked"):
        low, high = found(result, facts)["interval"]
        assert low < 0 < high
        assert found(result, facts)["mean"] == pytest.approx(0)
    recall = report(result).split("## Time from")[0]  # the FAKE times do differ
    assert recall.count("The interval includes 0, so no difference was found.") == 3
    assert "above 0" not in recall and "below 0" not in recall


def test_it_finds_a_loss_as_well(tmp_path, twenty_are_enough):
    result = compute(Fake([-d for d in [2, 1, 1, 0, 1] * 4], NOTHING).write(tmp_path))

    assert found(result, "asked")["interval"][1] < 0
    assert "The whole interval is below 0." in report(result)


def test_the_third_condition_is_compared_as_well(tmp_path):
    result = compute(three().write(tmp_path))

    assert found(result, "asked", minus="R")["mean"] == pytest.approx(15)
    assert [t["minus"] for t in result["time"]] == ["N", "R"]
    assert "receiver check minus say it back" in report(result)


def test_the_time_is_compared_in_the_same_way(tmp_path):
    [time] = compute(Fake().write(tmp_path))["time"]

    assert time["mean"] == pytest.approx(sum(FAKE_SECONDS) / 20) == pytest.approx(60)
    assert 0 < time["interval"][0] < 60 < time["interval"][1]


def test_the_record_and_what_was_sent_are_kept_apart(tmp_path):
    """In the FAKE data each slip is marked the other way round by what was sent."""
    result = compute(Fake().write(tmp_path))

    for row in result["slips"]:
        assert row["record"] + row["sent"] == row["answers"] == 40
    assert found(result, "asked", basis="sent")["mean"] == pytest.approx(15)
    assert found(result, "unasked", basis="sent")["mean"] != pytest.approx(
        found(result, "unasked")["mean"]) or result["slips"]


def test_the_same_data_gives_the_same_report(tmp_path):
    folder = Fake().write(tmp_path / "data")
    for out in ("one", "two"):
        assert cli.main(["analyse", "--data", str(folder), "--out", str(tmp_path / out)]) == 0
    for name in ("analysis.md", "analysis.json"):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()
    json.loads((tmp_path / "one" / "analysis.json").read_text(encoding="utf-8"))


def test_fewer_than_24_people_give_an_interval_and_no_conclusion(tmp_path):
    """With 5 people and no difference, 18% of such intervals leave 0 out."""
    text = report(compute(Fake().write(tmp_path)))

    assert "Asked facts: +15.0 points" in text and "Too few people to say whether" in text
    assert "above 0" not in text and "below 0" not in text and "includes 0, so" not in text


@pytest.mark.parametrize("people, title", [(20, "Feasibility study"), (24, "Study")])
def test_fewer_than_24_people_are_called_a_feasibility_study(tmp_path, people, title):
    more = ([1, 0] * 12)[:people]

    text = report(compute(Fake(more, more).write(tmp_path)))

    # no export wrote these files, and the title says so before anything else
    assert text.splitlines()[0] == f"# NOT STUDY DATA. {title}: recall of {people} people"
    assert "no result of the study" in text.splitlines()[2]


# ---------------------------------------------------------------- drop-outs

def stop(fake, person, kinds, reason="TIME"):
    """FAKE person ``person`` stopped before finishing any step of these kinds."""
    fake.of(PARTICIPANTS, participant=person)[0].update(status="stopped", stop_reason=reason)
    for step in fake.of(STEPS, participant=person):
        if step["kind"] in kinds:
            step.update(finished_s="", seconds="")
    gone = fake.of(ANSWERS, participant=person)
    keys = {a["id"] for a in gone}
    fake.drop(ANSWERS, gone)
    fake.drop(RATINGS, fake.of(RATINGS, participant=person))
    for sheet in SHEETS:
        fake.drop(sheet, [r for r in fake.rows[sheet] if r["id"] in keys])


def test_everybody_who_started_is_listed_and_counts_for_what_they_finished(tmp_path):
    fake = Fake()
    stop(fake, 1, ("RECALL",))
    stop(fake, 2, ("CASE", "RECALL"), "NOT_GIVEN")
    fake.of(PARTICIPANTS, participant=3)[0].update(status="deleted", year_of_study="")
    stop(fake, 3, ())
    fake.of(PARTICIPANTS, participant=3)[0].update(status="deleted", stop_reason="")
    fake.drop(STEPS, fake.of(STEPS, participant=3))

    result = compute(fake.write(tmp_path))

    counts = {p["participant"]: (p["status"], p["reason"], p["recall_counts"], p["time_counts"])
              for p in result["people"]}
    assert len(counts) == 20
    assert counts["1"] == ("stopped", "no time left", False, True)
    assert counts["2"] == ("stopped", "no reason given", False, False)
    assert counts["3"] == ("deleted", "", False, False)
    assert found(result, "all")["people"] == 17 and result["time"][0]["people"] == 18
    assert result["people_counted"] == 17
    text = report(result)
    assert "| 1 | stopped | no time left | 4 of 4 | 0 of 4 | no | yes |" in text
    assert "| 3 | deleted |" in text


def test_half_a_recall_test_does_not_count(tmp_path):
    fake = Fake()
    fake.of(PARTICIPANTS, participant=5)[0].update(status="stopped", stop_reason="TIME")
    fake.drop(RATINGS, fake.of(RATINGS, participant=5))
    last = fake.of(STEPS, participant=5, kind="RECALL")[-1]
    last.update(finished_s="", seconds="")

    result = compute(fake.write(tmp_path))

    assert "5" not in found(result, "all")["by_person"]


def test_a_person_without_an_asked_fact_has_no_value_there(tmp_path):
    fake = Fake()
    for a in fake.of(ANSWERS, participant=4, condition="N"):
        a["asked"] = 0

    row = found(compute(fake.write(tmp_path)), "asked")

    assert row["by_person"]["4"] is None and row["people"] == 19


@pytest.mark.parametrize("people", [0, 1])
def test_too_few_people_give_a_report_without_an_interval(tmp_path, people):
    result = compute(Fake([1] * people, [0] * people).write(tmp_path))

    assert found(result, "all")["interval"] is None
    assert "too few people for an interval" in report(result)


# ---------------------------------------------------------------- the two scorers

def test_scorers_who_disagree(tmp_path):
    """B gives every tenth right answer a 0: right for "either", not for "both"."""
    fake = Fake()
    right = [r for r in fake.of(SHEETS[1], right_by_record=1) if r["right_by_sent"] == ""]
    changed = right[::10]
    for row in changed:
        row["right_by_record"] = 0

    result = compute(fake.write(tmp_path))

    share = 1 - len(changed) / len(fake.rows[ANSWERS])
    assert result["agreement"]["record"]["agree"] == pytest.approx(share)
    assert 0.8 < result["agreement"]["record"]["kappa"] < 1
    assert found(result, "asked", rule="either")["mean"] == pytest.approx(15)
    assert found(result, "asked")["mean"] != pytest.approx(15)
    assert f"the same mark on {100 * share:.1f}%" in report(result)


def test_agreement_of_two_scorers():
    # worked by hand: they agree on 7 of 10; chance is .6 x .5 + .4 x .5 = .5
    pairs = [(True, True)] * 4 + [(False, False)] * 3 + [(True, False)] * 2 + [(False, True)]

    assert agreement(pairs) == {"answers": 10, "agree": 0.7, "kappa": pytest.approx(0.4)}
    assert agreement([(True, True)] * 5) == {"answers": 5, "agree": 1.0, "kappa": None}
    assert agreement([])["agree"] is None


@pytest.mark.parametrize("change, words", [
    (dict(right_by_record=""), "not scored with 0 or 1"),
    (dict(right_by_record="yes"), "not scored with 0 or 1"),
    (dict(right_by_record=1, right_by_sent=0), "two different marks"),
])
def test_a_sheet_that_is_not_finished_is_refused(tmp_path, change, words, capsys):
    fake = Fake()
    fake.rows[SHEETS[0]][0].update(change)  # its question is number 1, without a slip
    folder = fake.write(tmp_path / "data")

    with pytest.raises(StudyRefused, match=words):
        compute(folder)
    assert cli.main(["analyse", "--data", str(folder), "--out", str(tmp_path / "out")]) == 1
    assert SHEETS[0] in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_a_slip_needs_both_marks(tmp_path):
    fake = Fake()
    key = fake.of(ANSWERS, question_number=SLIP)[0]["id"]
    fake.of(SHEETS[1], id=key)[0]["right_by_sent"] = ""

    with pytest.raises(StudyRefused, match=key):
        compute(fake.write(tmp_path))


def test_the_sheet_of_another_export_is_refused(tmp_path):
    fake = Fake()
    fake.rows[SHEETS[0]].pop()

    with pytest.raises(StudyRefused, match="does not hold the same answers"):
        compute(fake.write(tmp_path))


def lost_lines(fake):
    gone = {a["id"] for a in fake.of(ANSWERS, condition="N", question_number=1)}
    for name in (ANSWERS, *SHEETS):
        fake.drop(name, [r for r in fake.rows[name] if r["id"] in gone])


def marks_twice(fake):
    first = fake.rows[SHEETS[0]][0]
    fake.rows[SHEETS[0]].append({**first, "right_by_record": 1 - first["right_by_record"]})


def swapped(fake):
    for row in fake.rows[ANSWERS]:
        row["condition"] = {"N": "C", "C": "N"}[row["condition"]]


def conditions_of_the_cases_swapped(fake):
    for row in fake.of(STEPS, kind="CASE"):
        row["condition"] = {"N": "C", "C": "N"}[row["condition"]]


def everything_of_one_person_lost(fake):
    gone = {a["id"] for a in fake.of(ANSWERS, participant=2)}
    for name in (STEPS, ANSWERS, RATINGS):
        fake.drop(name, fake.of(name, participant=2))
    for name in SHEETS:
        fake.drop(name, [r for r in fake.rows[name] if r["id"] in gone])


def open_pages_of_a_stopped_person_lost(fake):
    stop(fake, 4, ("RECALL",))
    fake.drop(STEPS, fake.of(STEPS, participant=4, kind="RECALL"))


def a_recall_page_and_its_step_lost(fake):
    page = dict(participant=4, case="case1")
    gone = {a["id"] for a in fake.of(ANSWERS, **page)}
    fake.drop(ANSWERS, fake.of(ANSWERS, **page))
    fake.drop(STEPS, fake.of(STEPS, kind="RECALL", **page))
    for name in SHEETS:
        fake.drop(name, [r for r in fake.rows[name] if r["id"] in gone])


def numbers_of_a_sheet_sorted_alone(fake):
    rows = fake.rows[SHEETS[1]]
    for number, row in enumerate(rows):
        row["answer"] = f"FAKE {number}"
    texts = {row["id"]: row["answer"] for row in rows}
    for row in (*fake.rows[ANSWERS], *fake.rows[SHEETS[0]]):
        row["answer"] = texts[row["id"]]
    for row, key in zip(rows, sorted(texts, reverse=True)):
        row["id"] = key


def finished_with_an_open_step(fake):
    fake.of(STEPS, participant=5, kind="CASE")[0].update(finished_s="", seconds="")


def something_left_of_a_deleted_person(fake):
    fake.of(PARTICIPANTS, participant=6)[0].update(status="deleted")


def true_and_false(fake):
    for row in fake.rows[ANSWERS]:
        row["asked"] = "TRUE" if row["asked"] else "FALSE"


@pytest.mark.parametrize("damage, words", [
    (lost_lines, "do not fit together"),
    (marks_twice, "score_a.csv holds answer .* more than once"),
    (swapped, "do not fit together"),
    (true_and_false, "something else than 0 or 1"),
    (lambda fake: fake.rows[ANSWERS].append(fake.rows[ANSWERS][0]), "answers.csv holds answer"),
    (lambda fake: fake.rows[STEPS].append(fake.rows[STEPS][0]), "steps.csv holds step"),
    (lambda fake: fake.rows[PARTICIPANTS].append(fake.rows[PARTICIPANTS][0]), "participants.csv holds"),
    (lambda fake: fake.rows[PARTICIPANTS].pop(0), "has participant 1, participants.csv has not"),
    (lambda fake: fake.drop(STEPS, fake.of(STEPS, participant=1)), "do not fit together"),
    (lambda fake: fake.drop(STEPS, fake.of(STEPS, participant=1, kind="CASE")[:1]), "participant 1 .* plan"),
    (conditions_of_the_cases_swapped, "participant 1 .* plan"),
    (everything_of_one_person_lost, "participant 2 .* plan"),
    (open_pages_of_a_stopped_person_lost, "participant 4 .* plan"),
    (a_recall_page_and_its_step_lost, "participant 4 .* plan"),
    (lambda fake: fake.rows[RATINGS].pop(2), "participant 3 finished"),
    (finished_with_an_open_step, "participant 5 finished"),
    (something_left_of_a_deleted_person, "participant 6 was deleted"),
    (numbers_of_a_sheet_sorted_alone, "score_b.csv: the question or the answer of"),
])
def test_files_that_contradict_each_other_are_refused(tmp_path, damage, words):
    """Each of these changed a mean once, or dropped somebody, without a word."""
    fake = Fake()
    damage(fake)

    with pytest.raises(StudyRefused, match=words):
        compute(fake.write(tmp_path))


@pytest.mark.parametrize("name, change, words", [
    (PARTICIPANTS, lambda rows: rows[0].update(conditions="x"), "participants.csv: row 2 has \"x\""),
    (PARTICIPANTS, lambda rows: rows[0].update(conditions=""), "participant 1 .* plan"),
    (STEPS, lambda rows: rows[3].update(seconds="12s"), "steps.csv: row 5 has \"12s\""),
    (RATINGS, lambda rows: rows[1].update(annoying="nan"), "ratings.csv: row 3 has \"nan\""),
    (STEPS, lambda rows: next(r for r in rows if r["kind"] == "CASE").update(seconds=""), "no time"),
])
def test_a_cell_that_is_no_number_is_refused_by_name(tmp_path, name, change, words):
    fake = Fake()
    change(fake.rows[name])

    with pytest.raises(StudyRefused, match=words):
        compute(fake.write(tmp_path))


@pytest.mark.parametrize("name, column", [
    (PARTICIPANTS, "conditions"), (STEPS, "seconds"), (SHEETS[0], "right_by_sent"),
    (STEPS, "participant"),
])
def test_a_missing_column_is_refused_by_name(tmp_path, name, column):
    file = Fake().write(tmp_path) / name
    text = file.read_text(encoding="utf-8-sig")
    # the whole file is empty, or a heading was changed
    file.write_text("" if column == "participant" else text.replace(column, "other", 1), encoding="utf-8")

    with pytest.raises(StudyRefused, match=f"{name} has no column {column}"):
        compute(tmp_path)


@pytest.mark.parametrize("mark", ["\u2028", "\u0085", "\v", "\f", "\x1c", "\r"])
def test_a_line_separator_pasted_into_an_answer_is_a_part_of_it(tmp_path, mark):
    fake = Fake()
    for name in (ANSWERS, *SHEETS):
        fake.rows[name][0]["answer"] = f"aspirin{mark}75"

    assert compute(fake.write(tmp_path / "a")) == compute(Fake().write(tmp_path / "b"))


def test_an_answer_of_a_control_character_was_scored_like_any_other(tmp_path):
    """The server keeps it as an answer, so it is on the sheets."""
    fake = Fake()
    for name in (ANSWERS, *SHEETS):
        fake.rows[name][0]["answer"] = "\x1f"

    assert compute(fake.write(tmp_path))["answers"] == {"all": 640, "empty": 0}


def test_a_time_below_zero_is_read(tmp_path):
    """The export holds one if the clock of the computer was set back during a step."""
    fake = Fake()
    next(r for r in fake.rows[STEPS] if r["kind"] == "CASE")["seconds"] = "-0.4"

    assert compute(fake.write(tmp_path))


def test_a_torn_line_is_refused_with_its_number(tmp_path):
    folder = Fake().write(tmp_path)
    lines = (folder / SHEETS[0]).read_text(encoding="utf-8-sig").splitlines()
    lines[4] = lines[4].rsplit(",", 2)[0]
    (folder / SHEETS[0]).write_text("\n".join(lines), encoding="utf-8")

    with pytest.raises(StudyRefused, match="score_a.csv: row 5 has too many or too few"):
        compute(folder)


def test_a_sheet_in_another_encoding_is_refused_with_advice(tmp_path):
    fake = Fake()
    fake.rows[SHEETS[0]][0]["answer"] = "\u201caspirin\u201d"
    folder = fake.write(tmp_path)
    text = (folder / SHEETS[0]).read_text(encoding="utf-8-sig")
    (folder / SHEETS[0]).write_text(text, encoding="cp1252")

    with pytest.raises(StudyRefused, match="score_a.csv is not saved as UTF-8"):
        compute(folder)


def test_an_empty_answer_is_wrong_and_was_never_on_a_sheet(tmp_path):
    fake = Fake()
    first = fake.rows[ANSWERS][0]
    first["answer"] = ""
    for sheet in SHEETS:
        fake.drop(sheet, fake.of(sheet, id=first["id"]))

    result = compute(fake.write(tmp_path))

    assert result["answers"] == {"all": 640, "empty": 1}
    assert result["agreement"]["record"]["answers"] == 639


def test_a_spreadsheet_may_have_saved_with_semicolons(tmp_path):
    comma, semicolon = (compute(Fake().write(tmp_path / d, delimiter=d))
                        for d in (",", ";"))

    assert comma == semicolon


@full
def test_the_interval_is_repeatable_and_covers_the_mean():
    values = [float(v) for v in range(-5, 20)]

    low, high = interval(values)

    assert interval(values) == (low, high)
    # close to mean -+ 1.96 standard errors, worked by hand: 7 -+ 1.96 x 7.36 / 5 (4.1 and 9.9)
    assert low == pytest.approx(4.1, abs=0.3) and high == pytest.approx(9.9, abs=0.3)
    assert interval([3.0]) is None and interval([]) is None
