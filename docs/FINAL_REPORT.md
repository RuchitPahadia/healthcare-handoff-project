# Final report

26 December 2026, branch `final-audit`. One page: what was planned in [IMPROVEMENT_PLAN.md](IMPROVEMENT_PLAN.md), what exists, and what does not. **Research prototype, synthetic data only. No clinician, nurse or student has used it, and nothing here shows that patients are safer.**

## The ten improvements

| # | Improvement | State | Proof |
|---|---|---|---|
| 1 | Save safely, then fast | Done | `races_audit` in [RESULTS.md](../experiments/results/RESULTS.md); load test: home page for 40 people in 1.1 s, 100 logging in at once in 6.0 s |
| 2 | Deadlines in every time zone | Done | Browser and backend tests in other time zones |
| 3 | Safe packages, release build | Done | `pip-audit` (44 packages) and `npm audit`: no known problem on 25 December. Main script 143.87 kB gzipped, limit 150 |
| 4 | Handing over a ward, sickest first | Done | 20 patients in one session, with one override, one return and one late patient (`audit/repro/twenty.py`). No nurse has used it |
| 5 | A check that is hard to pass unread | **Partly: target missed** | See below |
| 6 | Ask the sender, accept per task | Done | `web/e2e/questions.spec.ts`, `web/e2e/flow.spec.ts` |
| 7 | Time budget, override | Done, the budget is not measured | The app shows the time each check took. Whether the median is under 30 seconds is not known: nobody has used it |
| 8 | Test on public records | Done, poor result | 8 of 26 planted errors found; needless warning on 8 of 25 records |
| 9 | Small pilot | **Not done** | Study mode is built and tested by script. Nobody has taken part |
| 10 | India's DPDP Rules | Partly | [DPDP_MAPPING.md](DPDP_MAPPING.md) lists what is missing, for example encryption of stored data, full records of who read what, and everything about breaches. No claim of compliance |

## Results, the poor ones too

- **The check can be passed without opening the handoff.** The best simulated attacker passes 11.6 to 17.5% of first checks on typical handoffs (60.6 to 68.2% before the lists hid the content). Over all attempts a weaker attacker already passes 92 to 95%; the best one was not played there. The aim was under 1% of first checks. Whoever opens the page without reading it has the old lists back.
- **Honest readers pay for it.** Somebody who misses one fact in ten fails the first check 27 to 38% of the time (13 to 26% with four options).
- **The gate misses about four planted faults in five** (229 of 1,200 found) and warns needlessly about 220 of 600 clean handoffs. The aim was under 60.
- **A plain read-back may do as well or better** in our own model.
- **Responsibility:** no broken rule in 986,880 states and in 800 races of two simultaneous requests on SQLite.

Tests on 26 December, on the final code: 3,225 Python, 71 web unit and 83 browser tests, the load test and a start from a new clone by the README all passed. The README has the tables, [RESULTS.md](../experiments/results/RESULTS.md) the runs.

## The final audit

103 findings: 2 critical, 23 high, 37 medium and 41 low ([FINDINGS.md](../audit/FINDINGS.md)). Both critical and 22 of the 23 high ones are fixed, each with a test or a script that failed before. **One high finding is open (F-103): another medicine can pass as a spelling slip if our own list does not have it,** for example clorazepam for lorazepam. The audit is therefore not signed off. 43 of the 103 came from fresh reviewers who checked the audit's own fixes, and most of those were faults that the audit had made itself. What stays open is in [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

**Left for the author to decide:** whether a medicine or allergen may be typed with one wrong letter at all, or an official list is used (F-103); what an admin's reassignment should hand over (F-14, F-19); whether STOP by drip and START by mouth of one medicine is a contradiction (F-17); whether extra words in a name, such as "PRN", may be left out (F-13); one sentence in the consent form, that the reason typed for an override is kept (F-58).

## Not verified

- People: how long a check takes, whether it helps memory, whether anybody would accept it.
- The last change to the marking of names was read by no fresh reviewer. A comparison shows that it accepts nothing new, not that nothing wrong is left: every one of the last four reviews still found something.
- How often an attacker passes a check on a handoff with names that are not asked by typing. The rates come from made-up handoffs with none of those names.
- PostgreSQL, several server processes, browsers other than Edge, screen readers, real clinical wording.
- Whether the college must approve the pilot, and whether the original author agrees to the reuse of their code: that repository has no licence file.
- What 131 references say, line by line: titles, authors and years were checked, and the claims that rest on an abstract. Those that rest on a full text, a patent or a vendor's page were not read again.
- The Act behind the DPDP Rules, and any change to the Rules after December 2025.
