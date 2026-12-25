# Progress of the final audit

For a new session: read this first, then `audit/FINDINGS.md`. The branch is `final-audit`, made from `integration`. Never push `main`, and never touch the repository of the teammate.

**Commits:** one per part, not one per fix (the user, 25 December 2026). An amendment in `docs/EVALUATION.md` is committed on its own, before the code and results it covers.

| Part | State |
|---|---|
| 0. Start | Done |
| 1a. Lists hide the content until the handoff is opened | Done; the registered run is part 5 |
| 1b. `docs/DEMO.md` | Done; walk through it again after part 3 |
| 2. Audit | Done: 59 findings, 2 critical, 7 high, 25 medium, 25 low |
| 3. Fix | Done: both critical, all high, 21 of 25 medium. F-13, 14, 17 and 19 are left for the user |
| 4. Second look | Not started |
| 5. Full test run | Not started |
| 6. Documents | Not started |

## Part 0, 25 December 2026

- All local branches were merged into `integration` already, and every worktree was clean.
- No secret and no text of the outside dataset is in Git. The scan compared runs of 8 words of all 405 dataset files with every tracked file and with the lines added lately, and printed only counts, so the held-out half stays unread.
- Tests run by the auditor on `38d7b0a`: 2,892 Python tests, 70 web unit tests, lint, build (143.56 kB gzipped) and 80 browser tests passed. One browser test ("Back does not bring the old page") was skipped in the full run, because the computer was short of memory, and passed when run alone.
- `integration` (`38d7b0a`) was pushed to the user's own fork as a backup.

## Part 1, 25 December 2026

- 1a: Amendment 5 (`40d05e8`) and its addition (`9e6eefd`) were committed before the code. Server: `app/api/openings.py`, `entries_for`, `/me/tasks`, migration 0007. Tests: `tests/test_unopened_lists.py`, `web/e2e/leak.spec.ts`, `tests/experiments/test_unopened.py`.
- Two faults of the audit's own first version were found and fixed: the version numbers counted the tasks (decision 111), and the demo data hid the tasks of the person who had accepted (decision 114).
- **The registered run is still to come** (part 5, once, on the final code): `python -m experiments.receiver.unopened --out experiments/results --keep <new folder> --minutes 9`, again and again until it ends. Only a trial on development seeds exists so far, and it is no result.
- Tests at the commit of part 1: 2,923 Python tests, 71 web unit tests, types, lint, build (142 kB gzipped) and all 82 browser tests passed. The browser tests ran in two halves; two of them first failed because of how the tests themselves were written, and passed after that was fixed.
- README, Results 3 and "Limits" still describe the lists as they were. Correct them in part 6 with the new numbers.
- 1b: every step was clicked through in Edge with two people (`web/e2e/demo.spec.ts`), and the start commands were run as they stand in the file. Not verified: that a person needs five minutes for it.

## Part 2, 25 December 2026

- Thirteen auditors run as one workflow, at most three at a time. They write into `C:/Users/toruc/audit-out/<area>/` and read a worktree of `88fd6c5` in `C:/Users/toruc/wt-audit`. Both are to be removed at the end.
- Every finding in `audit/FINDINGS.md` was shown again by the main session, most with a script in `audit/repro/` (run with `python -m audit.repro.<name>`).
- G, the browser: no fault. Measured on 26 pages, two sizes, two themes; whole flow of sender and receiver by keyboard alone; settings, shortcuts, printing, injected and very long text, signing out in another tab. Scripts in `audit/repro/browser/`.
- F, the history: `docs/EVALUATION.md` was only ever added to, apart from one line of Amendment 1 that was corrected in the minute it was committed. Amendment 3 has the wrong time, as deviation 34 says; its commit is before the code.
- References (part 6, begun early): every link of `docs/RESEARCH.md` was opened or looked up in PubMed, Crossref, arXiv or DataCite, and title, authors and year match. Two links refuse robots (403); the document says so for one. What each source is said to state is not checked yet.

## Part 3, 25 December 2026

- Fixed with a test that failed before: F-01 to F-12, F-15, F-20, F-21, F-23, F-30 to F-34, F-56, F-57. Texts corrected: F-16, 18, 22, 24 to 29, 35, 38, 40, 45, 51 to 55. The rest is in `docs/KNOWN_ISSUES.md`. How each was shown is in `audit/FINDINGS.md`.
- Decisions 116 to 125, deviations 45 to 48, Amendment 6 (`6579496`, before the code).
- New names in `experiments.run_all`: `unopened` (with attacker 7c), `marking_audit`, `blind_audit`, `e1_audit`, `e3_audit`, `restart_audit`, `races_audit`. The files of before are kept and never written again. None of the new ones has been run yet: that is part 5.
- Tests at this commit: 3,011 Python tests, 71 web unit tests, types, lint, build (143.87 kB gzipped by Vite's count) and 83 browser tests in two halves. Three Python and three browser tests failed first, because they described the old behaviour (an override with an old version is refused, no entry in "My tasks", no `export.json`). They were changed and run again alone.

### Plan for part 3 (decided 25 December, 20:35, after asking a second reviewer)

First Amendment 6, alone; the draft is in `C:/Users/toruc/audit-out/amendment6-draft.md`. It must be corrected first:
- **Attacker 7c:** the auditor's severity term never worked ("STABLE" against "Stable"). On development seeds a working one did not help, the deadline did (`audit/repro/attacker_terms.py`). Give those figures.
- **Override during a check:** do not refuse it. When the handoff is locked, ignore `expected_version`, so that the answer is the same whatever is hidden.
- **Marking:** only make it stricter (strength, saline, "with", route, letter A, eight pairs, OxyNorm and OxyContin, 24 hours and 12 leads). Leave PRN, a remark after a dash and new synonyms for the user. Test: whatever the new rules accept, the old ones accepted too, and what can be asked by name stays the same.
- Because `app/domain/` changes, run E1's arm with the check, E3 and the restart experiment again under new names, and the marking list too. The races too, because requests run in threads since c926bff.

Small fixes: `/me/tasks` from `locked_entries`; `proxy_headers=False`; address limit before account limit, no empty keys; `lock_row` always in `update_user`; trimmed MRN and name; the web app sends the version with a decision and with both reassignments.

More fixes, found last: every upgrade in one transaction that locks first (F-08), the ACCEPT entry decides in migration 0002 (F-09), and the study's analysis (F-30 to F-34).

For the user, not fixed: what an admin's reassignment should hand over (stuck handoffs, the old receiver who can take it back), and STOP IV with START oral. Both would change `custody.py` or `gate.py`, and with them the state search and the outside test, whose held-out half may not be used twice.

## Notes

- The brief asks for "Amendment 4" for 1a. That number is taken by the outside test, so it is Amendment 5.
- A demo of the user listens on port 8000. It was not started by the audit: do not stop it, and do not use its database.
- `test.db` must stay as it is: SHA-256 starts with `804fb8e2`.
- One heavy job at a time. The full browser run takes almost 10 minutes with `FULL=1`.
