# Deviations from, and clarifications of, docs/EVALUATION.md

Entries 1 to 12 were written by the harness author before the first official run of E1,
except 8b. The author did not write the gate or the generator. No gate had been run on the
benchmark when they were written: the harness was developed with stub gates on seed 1 and
tried on one hand-written case. The E3 entries 9 to 12 were written before the first E3 run
that was kept. They fill gaps and change no question, metric, seed or sample size.

**Entries 8b and 13 onwards were written on 24 December 2026 after results had been seen,
13 onwards after an independent review.** They are marked as such.

## E1
1. **Matching.** "A finding about the faulty field" is defined in
   `experiments/benchmark/matching.py`: exact field after one shared vocabulary. A second
   figure, "linked fields", also counts a finding on the other end of a two-ended fault (an
   allergy and the drug that conflicts with it, a change named in a note and the list it is
   missing from). Both are reported. The primary one is the strict one.
2. **Original rules, other tasks.** The protocol names medication facts and tests. Every
   other task is carried over too, with its own type, because the original rules read all
   item descriptions and follow-up assignment.
3. **Original rules, clock.** They read the real clock, and each case has its own "now".
   Every date of a case is moved by the difference. The code of d631086 is not changed.
4. **Original rules, messages.** They return sentences. Each is mapped to a field in
   `gates.original_findings`. "N items are still open" gets no field, so it can never be a
   catch; it does count as a warning on a clean case.
5. **Representable.** The list is per variant, in `experiments/benchmark/classes.py`. Dose,
   route and frequency have no column in the original either; the protocol does not exclude
   them, so they stay in, and a sensitivity figure without them is added.
6. **Q1, "no rule written for it".** The protocol does not list those variants. The list is
   in `classes.py`: a rule counts only if its written definition is meant to fire on the
   variant. It is a judgement by the harness author. It was revised for the gate frozen at
   0a248c8, before any benchmark run: `dose_by_reference` (a placeholder rule now says a
   dose that only points elsewhere is empty) and `deferred_to_authority` (the filler words
   of the padded-reason rule are words about who decided) were added. Both count as having a
   rule whether or not the rule's word list happens to cover the generator's wording.
   The generic "no tasks" warning names the list `tasks`, so when the removed task was the
   only one it counts as a catch of `drug_monitoring_not_listed`, which is listed as having
   no rule. Such catches show in the per-variant table.
7. **Precision** is computed by case, not by finding.
8. **Arm 4** has the findings of arm 3. The harness also reports how often the check would
   ask about the faulty record, which is not a catch.
8a. **Frozen gate.** The official run refuses to start unless `app/domain/gate.py` and
   `types.py` equal those of commit 0a248c8, and records that commit.

8b. **Exploratory analysis, added after the results.** The official first run (commit 84f27b9)
   gave a false-warning rate of 89.7% on clean cases, against the 10% of H2.
   `experiments/benchmark/ablation.py` was then written to see which rules cause it. It was
   not planned, changes no result, and the gate was not changed because of it.

## E3
9. **Actual number asked.** b is min(budget, n). With n = 3 an unstable patient is asked 3
   facts, not 4, so the pass rule is "none wrong". The formulas and t* use this b.
10. **Clustered misses.** A handoff is "rushed" with probability w = p / r and then misses
    each fact with probability r = max(0.8, p); otherwise it misses nothing. The average miss
    rate stays p. r = 0.8 is an assumption.
11. **Source-line copier.** It answers "I am not sure" until it has been shown a source line
    for the fact, and afterwards picks an option found in a line it remembers, across the 3
    attempts. It is assumed to know which line belongs to which question.
12. **Shared handoffs.** The same 2,000 handoffs and the same random draws are used for
    every p and g at a given n and severity. Settings are therefore not independent.

### After the results (written after a review)
13. **E3, t\* assumes a shown correction is taken in. Exploratory.** The registered formula
    t\* = 1 - (b/n)(1 - g) counts a first wrong answer as a miss detected. If a source line
    shown after a miss is ignored with chance s, the general form is
    t\* = 1 - (b/n)(1 - g)(1 - s). **With s = t, read-back is never worse than our check at
    any setting:** the difference in undetected misses is p (1 - t)(n - b + b g), never below
    zero. Our advantage in the registered table exists only because it assumes that a shown
    correction is always taken in. We have no data for s or t. The registered formula and
    table stay; the general form is printed beside them.
14. **E3, the cheating strategies do not model the present service.** `e3.attempts()` gives
    each new attempt the history of questions asked, but not the fixed wrong options per
    question or the text already shown, both of which the service now passes. Its 3-attempt
    pass rates are for the check without them. Not changed.
15. **Guess and restart, added.** DECISIONS 21 quotes 97.6% from a simulation that was not
    kept. `experiments/receiver/restart.py` replays the attack under the old and the present
    rules. It is exploratory and does not reproduce that figure exactly: the number of checks
    the old simulation allowed is not recorded.
15b. **Passing without opening the handoff, added.** `experiments/receiver/unread.py` plays the
    strongest strategies an independent attacker found against the app's own check service. It
    was written after the attacks had been seen, so it is exploratory. It also compares the
    pass rule used until entry 24 with the present one.

## E1, reporting added after the results
16. The text now states the verdicts (H1 holds; H2 fails on both parts), how much of Q1
    comes from one rule, how many "blocked, but not on the labelled field" cases are blocked
    on the linked field, and precision over every flagged case. The ablation also counts
    linked matches. No metric registered before, no rule and no case changed. The row was
    called "not caught but blocked for something else".

## E2. Custody
17. **An outcome outside the table.** In "two decisions on one task", one trial of 200 gave
    the responses `ok, 403` (INSUFFICIENT_PERMISSIONS), with the task accepted and taken
    once. This happened in both recorded runs of the final build: at commit 08fc7fb
    (`results/custody_races.json` as of commit 4fb2317) and at 795a04d (`results/custody_races_795a04d.json`).
    The table fixed before the first run allows `ok` with 409 or 503 only, so both count as
    not allowed. **The table has not been changed.** In both runs it was trial 0, the first
    pair sent after the servers started. Sent one after the other on the build that was
    measured, the same two decisions give 200 and then this 403: `custody._decide` checked
    that the task was proposed to the caller before it checked its state. So it is inferred,
    not traced, that in trial 0 the second request read after the first had committed, while
    in the other trials where accept won the loser had read the old state and got 409. H3
    (no violation in any of these) is therefore not met for the recorded runs without this
    qualification. A later app change (commit fae4a4c) answers that order with 409, which
    the table allows, and a test (`tests/experiments/test_custody_harness.py`) now expects
    409. **The final run, on commit 89e0401, had no outcome outside the table in 200 trials of
    any pair.** The two earlier runs stay on record here.
18. **The search of the final build was not complete.** Both runs stopped at their time
    limit (`results/custody_builds.json`), so "none found" holds only as far as they went.
19. **Search limits used** (states, seconds per task bound): original 2000 and 240 for 1 and
    2 tasks; stabilised 8000 and 900 for 1 and 2 tasks; final 30000, with 780 for 1 task and
    480 for 2. Race trials: 200. `run_all` now passes these; before, it used the smaller
    defaults of `compare_builds` and could not repeat the recorded searches.
20. **Search key changed after the recorded searches.** The key of the final build left out
    how many checks of the current content had been closed without counting; after two, the
    next restart fails. So states that behave differently could be merged. The count is now
    part of the key. The final searches (commit 89e0401) were made with it.
21. **Harness key.** The application now refuses the `SECRET_KEY` that was written in the
    harness. Each run makes its own.
22. **How the final runs were made (24 December, commit 89e0401).** Two `run_all` commands ran at
    the same time, so the searches with a time limit shared the machine and got less far than
    in the earlier run; a repeat will reach a different number of states. The laptop ran short
    of memory after the search of the three builds had been saved, and the race test was
    stopped before it wrote anything. It was then run once more, alone and in full.

## Changes after the results (24 December 2026, the owner's decisions)
23. **The gate was changed, and is tested again on new cases.** The rule `TASK_AFTER_DEADLINE`
    was dropped because the registered results showed it warning about 439 of 600 clean
    handoffs. The registered result (E1, commit 0a248c8 of the gate) stands and is not replaced;
    `score.py` and `ablation.py` now read that gate from git. The changed gate is scored once by
    `experiments/benchmark/revised.py`, with **seed 20261225** (the master seed plus one), the
    same sizes, the same measures and the same matching, next to the original rules and the
    registered gate on the same cases.
    *Written before that run.* From the ablation on the old cases we expect about 233 of 1,200
    faults caught (fewer than the 282 of the registered gate) and a needless warning on about
    239 of 600 clean handoffs, so **the aim of under 10% will most likely be missed again**. We
    expect no clean handoff to be blocked.
    It is a fresh sample, not an independent test: the generator, its templates and its kinds of
    fault are the same, and the change was made knowing the results on them.
24. **The pass rule of the check was changed.** No first answer may be wrong any more, also when
    4 are asked. Before, one of four could be. E3 reports "the pass rate under the real pass
    rule", so its pass rates for 4 questions change; the undetected misses do not depend on the
    rule. The E3 results under the old rule are in the git history (commit 89e0401).
    `unread.py` reports both rules side by side.
25. **E2 was not run again.** The custody rules and services did not change after commit 89e0401.
    The two changes above are in `app/domain/gate.py` and `app/domain/receiver_check.py`.

## Amendment 2 (typed answers)
Written on 25 December 2026, after the results. What 26 and 27 describe was in the code before the
registered run.

26. **E3 and the restart attack with typed answers.** Only a question with options can be
    guessed, so the formulas have a second number, c: how many of the b questions have options.
    The guessing strategy leaves a typed question unanswered. b counts the facts asked about,
    not the questions, because a short handoff can be asked about one fact twice.
27. **What an attacker does when unsure.** An unanswerable typed question is answered "I am not
    sure". Attackers 3, 4 and 6 also use it after a miss, because it shows the line for certain.
28. **The registered run was made in parts.** The laptop ran out of memory and stopped it once.
    Finished steps are kept in a file and the same command goes on. No step depends on another:
    each has its own seed. The first two cells came out the same, byte for byte, in both tries.
29. **"Before" was played once.** `typed_extra` takes it from `typed.json`: same code, seeds and
    handoffs.
30. **The attackers were not told about the extra question.** Attackers 3, 4 and 6 read the
    severity from the number of questions, and a short handoff now has one more. Attacker 6
    sees the severity in the lists, so the best figure does not depend on this. The figures of 3
    and 4 on handoffs with one fact may be slightly too low.
31. **E1's arm with the check** changes only in which record the check would ask about. The gate
    is the one of the registered run.
32. **The first search for further ways led to no change of the check** (`docs/DECISIONS.md`,
    76). One fault in the lists of the app was fixed after the run (75). It is not part of the
    check, and no attacker of the simulation used it.
33. **The list of misspellings was changed 49 seconds after its first commit**, although the
    protocol says that it is not. The second commit (92cc509) dropped "Elastaplaster", moved
    two cases between the groups for one and two slips, and came before the first commit of the
    marking rules (e5ae62c). The figures are over the second version: 322 cases, not 323.

## Amendment 3 (corrections after the final review)
34. **The time in the amendment is wrong.** It says 07:35; git shows that it was committed at
    07:26, three minutes before the code.
35. **One more fault was found while writing the tests**: "1:10,000" passed for "1:1000". It is
    corrected with the other strengths, and the amendment does not name it.
36. **What changed.** Of 2,000 handoffs for an unstable patient, attackers 3, 4 and 6 each pass
    one fewer (6: 989 to 988 single checks). Every other cell, the marking list (36 of 185 refused,
    0 of 136 accepted), E1's arm with the check, E3 and the restart experiment are the same in
    every figure. Those three files hold the new run; the earlier one is in git (commit 76b4ca7).

## Amendment 4 (records that somebody else wrote)
37. **Three errors were expected to be found "by a rule", and there is no such rule**: the
    receiver is the sender, a task goes back to the sender, and a task that only says "Follow
    up". The amendment was written without checking this in the code. They stay in the figures
    and count as missed: 11 of the 26 errors of the main figure. The app refuses a handoff to
    its own sender (`app/policy.py`), but that is not the gate and is not counted.
38. **"Task gone" was expected to be missed by every gate.** The gate finds it when it was the
    only task, because then there are no tasks at all: 16 of 36 records.
39. **Two kinds of error could hardly be tested.** No held-out record allows "dose ten times
    too high", and one allows "medicine swapped". The records seldom give a dose, and seldom
    say that a medicine was changed.
40. **The 8 false alarms are all one warning** (UNSTRUCTURED_MEDICATION_NOTE): medicines stand
    in the free text. Our conversion put them there, because the form has no place for a
    medicine that a patient simply is on. So they show a gap in the form as much as a fault of
    the rule. The amendment calls them false alarms, and they stay counted as such.
41. **Decided when the scoring was written, before any gate ran on these records:** which finding
    codes mean "missing", which count for each error, and that 25 of the 50 development records
    get an error. The amendment names none of these.
42. **Repaired between the development half and the held-out half** (commit 08ed190): the check is
    counted only for errors in an entry, its figure stands under the main table, "1,000" is read as
    one number, and one sentence was reworded. Nothing was changed after the held-out run.

## The simulation run again on the final code
43. **`typed_final` is run once more, and this entry was committed before the run** (25 December 2026).
    The simulation starts and answers checks through the app's services. Those changed after commit
    2a6545a, where it was measured: wards, shift handovers and their repairs. No file in `app/domain`
    changed, so the check and the marking are the same. The seed, the cells, their sizes, the
    attackers and the target stay as registered, so this is no new method and no amendment. The
    earlier report is kept as `results/typed_final_2a6545a.json` and `.md`. Any difference is
    reported here. *Result, added after the run at commit 7eeae29:* every number is the same; only
    the commit and the date differ.

## The lists hide what is not opened (amendment 5)
44. **The new attackers were changed after a trial, and before the registered run** (25 December 2026).
    The trial used development seeds (777, learning 778, 60 handoffs a cell). There 6b and 7b passed
    none of the unstable patients with one fact. The cause was in our test handoffs: they always give
    an unstable patient the priority High, and the learning cases say Critical. The two are now told
    the priority. That makes them stronger, and is written down in the addition to amendment 5, which
    was committed before the code (9e6eefd). `further.py` got two optional inputs for this, a seed
    and the guess at the priority. Without them it plays as before.

## The audit (amendment 6)
45. **The marking was corrected a third time**, two more than amendment 2 allowed. The registered
    figures stay those of the first correction. The rerun is `marking_audit`; `blind_audit` holds
    the list of an auditor who had read neither the rules nor our list.
46. **Entry 25 is out of date.** The race and crash tests were made at commit 89e0401, where
    requests were handled one after the other. Since c926bff (24 December 2026, 23:12) they run
    in threads. `races_audit` is the same harness on the final code. The search through the real
    API (`custody_builds`) is not made again: `app/domain/custody.py` has not changed.
47. **The first E3 results were replaced** without a word here. They were committed as fc34899 at
    08:11 on 24 December, measured at 6de3b9b. Changes to the check and to the simulator followed,
    and the file was written again, twice (0974d24, 2581f6c). 2,104 of the 26,274 values in it
    differ from the ones published now. The old ones are in git.
48. **25 of the 282 catches of the registered gate are warnings it also gives on the same handoff
    without the fault**, all of them among the 50 "no rule was written for". The measure as
    registered counts them. The present gate has none.

## The second look (amendment 7)
49. **The marking was corrected a fourth time.** Amendment 6 promised that nothing would be newly
    accepted and that the same names would be asked. Neither was true, because our comparison held
    no such names. None of its runs had been made, so no result was marked with those rules.
    The code for amendment 7 was then reviewed once more, which gave its addition.
50. **One pair is newly right that amendment 7 does not list:** "perindopril 5/1.25" for
    "Perindopril 5 mg 1.25 mg". It is the reading it does list, the other way round.
51. **Results of the runs that amendments 6 and 7 list,** all at commit a6958cb with nothing
    uncommitted, 26 December 2026. In `marking_audit`, `e1_audit`, `e3_audit` and `restart_audit`
    every figure is the same as before the audit. In `blind_audit` 7 of 87 right answers are refused
    and 5 of 108 wrong ones accepted, all five of them times. In `races_audit` the present app breaks
    no rule in 4 x 200 races and at 9 crash points. In `unopened` the best attacker passes 11.6 to
    17.5% of single checks on typical handoffs and 13.0% with one fact (60.6 to 68.2% and 54.2%
    with the old lists). The target of under 1% is missed in every cell.
52. **Three runs were cut off and started again.** `unopened` runs in portions of a few minutes and
    keeps each finished step; one portion was stopped by a time limit in the middle of a step.
    `restart_audit` and `e3_audit` were stopped once each before they had written anything. No
    result of a stopped run was seen.
53. **The honest reader was played again, and no amendment asks for it:** the figures of
    `typed_final` are the same on the present code (`audit/repro/reader_again.py`).
54. **The marking was corrected a fifth time, after results existed** (second and third addition to
    amendment 7). Reviewers of the first addition's code found wrong strengths again. The runs of
    number 51 were made with that code. The second addition was never run or committed as code.
55. **The gate is narrower than the third addition lists it.** One more review attacked it and found
    texts that got through, and that addition says what to do then: make it narrower. Also stopped
    now: any bracket that is not a strength, a remark from a short list, another listed name of the
    same thing, or a class; a strength between two names; ranges; a ratio with a point; "+" at the
    end. Also wrong now: one half of "30/500", a "per" that is not written, and six more names one
    letter away. "Thiamine (Pabrinex)" is let through by name, because it is in our own lists. This
    last version was not reviewed again. It was compared with the reviewed one on 11,300 written names:
    nothing is newly asked and none of its accepted answers is new. The script for that is not in the
    repository; `audit/repro/stricter.py` makes the same comparison with the rules before the audit.
56. **"Offers four names instead" is mostly not what happens.** The third addition says this of a name
    that is not asked by typing. In 350 checks the check asked for the dose, the frequency, the reaction
    or another fact instead, and a short handoff lost its extra question (`audit/repro/odd_spelling.py`).
57. **Results of the second round of runs,** all at commit f7cd639 with nothing uncommitted, 26 December
    2026: `unopened`, `marking_audit`, `blind_audit`, `e1_audit`, `e3_audit` and `restart_audit`. Every
    figure is the same as in number 51; only commit and date differ. `races_audit` was not run again,
    as the second addition says. `unopened` was run in portions of 6 or 7 minutes, and after it
    had finished it was called twice more by mistake, which wrote the same kept steps out again.
