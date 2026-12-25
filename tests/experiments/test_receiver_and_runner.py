import json
import subprocess
from itertools import product
from random import Random
from types import SimpleNamespace
from unittest import mock

import pytest

from app.domain import receiver_check as rc
from app.models.receiver_check import ReceiverCheck
from app.services import check_service
from app.services.people import labels
from experiments import run_all
from experiments.receiver import e3, restart, typed, unread
from experiments.stats import ROOT


@pytest.mark.parametrize("n, severity", product(e3.SIZES, e3.SEVERITIES))
def test_views_have_exactly_n_askable_facts(n, severity):
    for built in e3.build(5, n, severity, 25):
        assert len(rc.askable_facts(built["view"])) == n
        facts = min(rc.budget(built["view"]), n)
        # a short handoff gets one more question, about another fact or one of these
        assert facts <= len(built["asked"]) <= len(built["state"].questions) <= facts + 1


def test_which_wrong_option_is_picked_changes_nothing():
    """A typed answer has no options, and there "not sure" is the only wrong entry."""
    built = e3.build(5, 6, "UNSTABLE", 5)
    for h in built:
        state = h["state"]
        outcomes = set()
        for index in (0, -1):
            current, surfaced = state, 0
            question = rc.next_question(current)
            while question:
                wrong = [rc.Entry(option_id=o.id) for o in question.options
                         if o.id != question.correct_option_id] or [rc.wrong_entry(question)]
                current, _ = rc.answer(current, question.id, wrong[index])
                surfaced += not question.is_follow_up
                question = rc.next_question(current)
            outcomes.add((surfaced, rc.result(current).passed))
        assert len(outcomes) == 1


@pytest.mark.parametrize("extra", [0, 1])
@pytest.mark.parametrize("n, severity", [(3, "STABLE"), (6, "UNSTABLE")])
def test_simulation_agrees_with_the_formulas(monkeypatch, extra, n, severity):
    monkeypatch.setattr(rc, "EXTRA_WHEN_SHORT", extra)
    built = e3.build(5, n, severity, 600)
    for clustered in (False, True):
        s = e3.setting(built, n, severity, 0.3, 0.25, clustered)
        for key in ("undetected_with_check", "undetected_without_check"):
            assert abs(s[key]["mean"] - s[key]["formula"]) < 4 * s[key]["se"]
        for row in s["read_back"]:
            assert abs(row["mean"] - row["formula"]) < 4 * row["se"]
        assert s["pass"]["rate"] == pytest.approx(s["pass"]["formula"], abs=0.08)
        # at least two questions are typed, so at most two can be guessed
        assert 0 < s["questions"]["choice_mean"] <= s["questions"]["asked"] - 1
        # some handoffs are short and get one more; with 3 facts nothing is left to ask exactly
        more = s["questions"]["asked"] - {3: 2, 6: 4}[n]
        assert 0 < more < 1 if extra and n == 6 else more == 0
        assert s["b"] <= s["questions"]["asked"]
        assert s["surfaced_share"]["rate"] == pytest.approx(
            s["surfaced_share"]["formula"], abs=0.08)


def test_exact_pass_rates_for_guessing():
    assert e3.exact_pass(2, 1.0, 0.25) == pytest.approx(1 / 16)
    assert e3.exact_pass(3, 1.0, 0.25) == pytest.approx(1 / 64)
    assert e3.exact_pass(4, 1.0, 0.25) == pytest.approx(1 / 256)
    assert e3.exact_pass(4, 1.0, 0.25, typed=2) == 0  # nobody guesses what must be typed
    assert e3.exact_pass(4, 0.1, 0.25, typed=2) == pytest.approx(0.9 ** 2 * 0.925 ** 2)


def test_break_even():
    rows = {(r["n"], r["budget"], r["c"], r["g"]): r for r in e3.break_even()}
    # both questions typed: what the guesser gets is nothing, whatever g is
    assert rows[10, 2, 0, 0.25]["t_star"] == pytest.approx(0.8)
    row = rows[10, 2, 2, 0.25]
    assert row["t_star"] == pytest.approx(0.85)
    assert row["read_back_better_at"] == [0.1, 0.25, 0.5, 0.75] and row["check_better_at"] == [0.9]


def test_t_star_with_a_shown_line_that_may_be_ignored():
    for row in e3.break_even():
        assert e3.t_star(row["n"], row["b"], row["g"], c=row["c"]) == pytest.approx(row["t_star"])
    for n, b, g, t, p in product(e3.SIZES, (2, 3), e3.CHANCES, e3.TICK_RATES, (0.05, 0.5)):
        with_check = p * (n - b) + p * b * g + p * b * (1 - g) * t  # s = t
        assert with_check - p * n * t >= -1e-12  # read-back is never worse
        star = e3.t_star(n, b, g, 0.5)
        at_star = p * (n - b) + p * b * g + p * b * (1 - g) * 0.5
        assert p * n * star == pytest.approx(at_star)
        for c in range(b):  # the same with only c of the questions open to a guess
            with_check = p * (n - b) + p * c * g + p * (b - c * g) * t
            assert with_check - p * n * t >= -1e-12
            at_star = p * (n - b) + p * c * g + p * (b - c * g) * 0.5
            assert p * n * e3.t_star(n, b, g, 0.5, c) == pytest.approx(at_star)


def test_the_committed_e3_result_renders_with_the_warning_about_s():
    data = json.loads((ROOT / "experiments" / "results" / "e3.json").read_text(encoding="utf-8"))
    text = e3.markdown(data)
    assert "read-back is never worse than our check at any setting" in text
    assert "written after a review" in text


def test_e3_is_deterministic_and_leaves_the_module_as_it_was():
    plain = rc.normalise

    def once():
        report = e3.e3(seed=7, handoffs=20)
        report.pop("meta")
        return report

    first = once()
    assert first == once()
    assert rc.normalise is plain
    assert e3.markdown({**first, "meta": {}})
    never = [c for c in first["cheating"] if c["strategy"] == "not_sure"]
    assert all(c["within_3_attempts"]["k"] == 0 for c in never)


def test_restarting_at_every_miss_under_the_old_and_present_rules(tmp_path):
    restart.main(["--out", str(tmp_path), "--handoffs", "60", "--seed", "5"])
    report = json.loads((tmp_path / "restart.json").read_text(encoding="utf-8"))
    rows = {(r["rules"], r["strategy"], r["n"]): r for r in report["rows"]}
    for n in e3.SIZES:
        # typed answers cannot be guessed, so only a memory of the lines shown gets there
        assert rows["old", "guess", n]["passed_within"]["100"]["rate"] < 0.45
        old, now = rows["old", "guess_and_remember", n], rows["present", "guess_and_remember", n]
        assert 2 <= old["b"] < 3  # facts asked about; short handoffs may have a third
        shares = [old["passed_within"][str(k)]["rate"] for k in restart.CHECKS]
        assert shares == sorted(shares) and shares[-1] > 0.9  # free restarts: nearly always
        # present rules: three checks and no more
        assert now["passed_within"]["100"] == now["passed_within"]["3"]
        assert now["passed_within"]["100"]["rate"] < shares[-1]
        assert old["failed_checks_on_record_mean"] < 0.5 < now["failed_checks_on_record_mean"]
    text = (tmp_path / "restart.md").read_text(encoding="utf-8")
    assert "not a reproduction" in text
    assert "not the best one, and these figures are no upper bound" in text


def test_runner_never_exceeds_three_processes():
    import threading
    import time
    lock, alive, peak = threading.Lock(), [0], [0]

    def job(name):
        with lock:
            alive[0] += min(run_all.WEIGHTS[name], 3)
            peak[0] = max(peak[0], alive[0])
        time.sleep(0.05)
        with lock:
            alive[0] -= min(run_all.WEIGHTS[name], 3)
        return name

    assert run_all.run_jobs(list(run_all.WEIGHTS), job) == list(run_all.WEIGHTS)
    assert peak[0] <= 3


def test_results_keep_sections_that_were_not_rerun(tmp_path):
    run = {"returncode": 0, "report": {
        "tasks": 2, "complete": True, "states": 5, "transitions_tried": 40,
        "transitions_accepted": 9, "violations": {"I1": 0, "I3": 0}, "seconds": 1.5}}
    (tmp_path / "model.json").write_text(json.dumps(
        {"meta": {"commit": "abc", "seed": 1}, "returncode": 0, "report": {"tasks_2": run}}))
    text = run_all.write_results(tmp_path).read_text(encoding="utf-8")
    assert "Commit abc" in text and "| 2 | yes | 5 | 40 | 9 | none found | 1.5 |" in text
    assert "Not run." in text


def test_every_section_has_a_job_or_is_kept_and_no_job_writes_over_a_kept_result():
    names = {name for name, _ in run_all.SECTIONS}
    assert names == set(run_all.WEIGHTS) | set(run_all.KEPT)
    assert not set(run_all.WEIGHTS) & set(run_all.KEPT)
    files = [run_all.FILES.get(name, name) for name in names]
    assert len(set(files)) == len(files)
    assert set(run_all.WRITERS) | set(run_all.SCRIPTS) | {"model"} == set(run_all.WEIGHTS)


def test_without_the_records_e4_is_skipped_and_its_file_is_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTSIDE_DATA", str(tmp_path / "nowhere"))
    (tmp_path / "outside.json").write_text("from before", encoding="utf-8")
    monkeypatch.setattr(run_all, "command", lambda *a: pytest.fail("nothing is to be run"))
    message = run_all.run_job("outside", tmp_path, False)
    assert message.startswith("outside: skipped") and "kept" in message
    assert (tmp_path / "outside.json").read_text(encoding="utf-8") == "from before"


def test_a_job_writes_under_its_own_name(tmp_path, monkeypatch):
    monkeypatch.setattr(run_all.outside, "missing_data", lambda: [])
    calls = []

    def command(module, *args):
        calls.append((module, args))
        return subprocess.CompletedProcess(module, 0, "", "")

    monkeypatch.setattr(run_all, "command", command)
    for name in run_all.WRITERS:
        assert "ok" in run_all.run_job(name, tmp_path, False)
    for (name, module), call in zip(run_all.WRITERS.items(), calls, strict=True):
        # the same script wrote a kept result
        named = ("--name", name) if module in run_all.KEPT.values() else ()
        assert call == (module, ("--out", str(tmp_path), *named))


@pytest.mark.parametrize("script, kept", [(e3, "e3"), (restart, "restart")])
def test_the_name_option_is_the_name_of_the_files(tmp_path, script, kept):
    script.main(["--out", str(tmp_path), "--handoffs", "3", "--name", f"{kept}_typed"])
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"{kept}_typed.json", f"{kept}_typed.md"]


def test_the_committed_custody_results_are_shown_as_tables():
    builds = run_all.section("builds", run_all.RESULTS)
    races = run_all.section("races", run_all.RESULTS)
    assert "```" not in builds + races and "Not run" not in builds + races
    assert "none found (cut)" in builds and "NO, time limit" in builds and "VIOLATED" in builds
    assert "not allowed" in races and "did not exit as planned" in races
    assert "outcomes outside the allowed set" not in races


def test_an_outcome_outside_the_table_is_said_out_loud(tmp_path):
    """An earlier recorded run had one. The script wrote that file itself: no run record."""
    earlier = run_all.RESULTS / "custody_races_795a04d.json"
    (tmp_path / "custody_races.json").write_bytes(earlier.read_bytes())
    races = run_all.section("races", tmp_path)
    assert "records no date or seed" in races
    assert "outcomes outside the allowed set: 1 of 200 trials of" in races


def test_the_custody_jobs_use_the_official_settings(tmp_path, monkeypatch):
    fake = """import json, sys
from pathlib import Path
args = sys.argv[1:]
out = Path(args[args.index("--out") + 1])
build = args[args.index("--builds") + 1] if "--builds" in args else "all"
out.write_text(json.dumps({build: {"ref": "x", "runs": [{"args": args[:-2]}]}}))
"""
    (tmp_path / "fake.py").write_text(fake, encoding="utf-8")
    monkeypatch.setattr(run_all, "ROOT", tmp_path)
    monkeypatch.setattr(run_all, "SCRIPTS", {"builds": "fake", "races": "fake"})
    assert "ok" in run_all.run_job("builds", tmp_path, False)
    assert "ok" in run_all.run_job("races", tmp_path, False)
    report = json.loads((tmp_path / "custody_builds.json").read_text(encoding="utf-8"))["report"]
    limits = {build: [(a[a.index("--max-states") + 1], a[a.index("--time-limit") + 1])
                      for a in (run["args"] for run in entry["runs"])]
              for build, entry in report.items()}
    assert limits == {"original": [("2000", "240")], "stabilised": [("8000", "900")],
                      "final": [("30000", "780"), ("30000", "480")]}
    races = json.loads((tmp_path / "custody_races.json").read_text(encoding="utf-8"))["report"]
    assert races["all"]["runs"][0]["args"] == ["--trials", "200"]


FAKE_SCRIPT = """import json, sys
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--out") + 1])
assert not out.exists()
out.write_text(json.dumps({"original": {"runs": []},
                           "final": {"result": "not run: no migration 0002"}}))
print("a printed summary, not JSON")
"""


def fake_job(tmp_path, monkeypatch, source):
    if source is not None:
        (tmp_path / "fake_builds.py").write_text(source, encoding="utf-8")
    monkeypatch.setattr(run_all, "ROOT", tmp_path)
    monkeypatch.setattr(run_all, "SCRIPTS", {"builds": "fake_builds"})
    return run_all.run_job("builds", tmp_path, False)


def test_script_report_is_read_from_its_out_file(tmp_path, monkeypatch):
    message = fake_job(tmp_path, monkeypatch, FAKE_SCRIPT)
    assert "PARTLY NOT RUN" in message and "FAILED" not in message
    data = json.loads((tmp_path / "custody_builds.json").read_text(encoding="utf-8"))
    assert data["report"]["original"] == {"runs": []} and data["meta"]["seed"]
    assert "**Build final: not run: no migration 0002**" in run_all.section("builds", tmp_path)


@pytest.mark.parametrize("source", ["raise SystemExit(3)", "print('wrote nothing')"])
def test_a_failing_script_is_reported(tmp_path, monkeypatch, source):
    assert "FAILED" in fake_job(tmp_path, monkeypatch, source)
    assert "**FAILED.**" in run_all.section("builds", tmp_path)


def test_an_absent_script_is_skipped(tmp_path, monkeypatch):
    assert "skipped" in fake_job(tmp_path, monkeypatch, None)
    assert not (tmp_path / "custody_builds.json").exists()


def test_a_job_that_hangs_is_stopped(tmp_path, monkeypatch):
    (tmp_path / "hang.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setattr(run_all, "ROOT", tmp_path)
    monkeypatch.setattr(run_all, "TIMEOUTS", {"hang": 1})
    done = run_all.command("hang")
    assert done.returncode == -1 and "timed out after 1 s" in done.stderr


def test_passing_without_reading_is_repeatable_and_counts_attempts():
    """Against typed answers: the attacker of typed.py, which plays the real service."""
    learned = typed.Learned(6, 40)

    def play():
        app, seen = unread.App(5), []
        ids = [app.handoff("UNSTABLE", "one fact", i) for i in range(3)]
        names = labels(app.db)
        draws = Random(5)
        seeded = SimpleNamespace(SystemRandom=lambda: draws,
                                 token_hex=lambda size: draws.randbytes(size).hex())
        with mock.patch.object(check_service, "secrets", seeded):
            for attacker in ("random", "commonest"):
                for i, handoff_id in enumerate(ids):
                    world = typed.world_of(typed.case_of(5, i), "one fact", "UNSTABLE", learned,
                                           names, names[app.sender])
                    won = typed.attack(app, handoff_id, world, learned, attacker, "all",
                                       Random(f"{attacker}:{i}"))
                    checks = app.db.query(ReceiverCheck).filter_by(handoff_id=handoff_id).all()
                    seen.append((won, sorted(check.status.value for check in checks)))
                app.forget_checks()
        return seen

    first = play()
    assert first == play()
    # nothing typed can be guessed here, so every attacker uses up the 3 checks
    assert first == [(False, ["FAILED"] * 3)] * 6


def test_the_earlier_attack_on_four_options_is_still_reported_as_it_was_run():
    report = json.loads((ROOT / "experiments" / "results" / "unread.json").read_text(
        encoding="utf-8"))
    assert "does not prove" in unread.markdown(report)


def test_the_price_of_the_stricter_rule():
    old, present = unread.OLD_RULE, unread.PRESENT_RULE
    assert unread.RULES[present] is rc.passes
    assert unread.honest(0, present) == unread.honest(0, old) == 1
    assert unread.honest(0.1, present) == pytest.approx(0.9 ** 4)
    assert unread.honest(0.1, old) == pytest.approx(0.9 ** 4 + 4 * 0.1 * 0.9 ** 3)
