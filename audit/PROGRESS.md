# Progress of the final audit

For a new session: read this first, then `audit/FINDINGS.md`. The branch is `final-audit`, made from `integration`. Never push `main`, and never touch the repository of the teammate.

**Commits:** one per part, not one per fix (the user, 25 December 2026). An amendment in `docs/EVALUATION.md` is committed on its own, before the code and results it covers.

| Part | State |
|---|---|
| 0. Start | Done |
| 1a. Lists hide the content until the handoff is opened | Done; the registered run was made in part 5 |
| 1b. `docs/DEMO.md` | Done; walked through again by script on the final code (`web/e2e/demo.spec.ts`) |
| 2. Audit | Done: 59 findings, 2 critical, 7 high, 25 medium, 25 low |
| 3. Fix | Done: both critical, all high, 21 of 25 medium. F-13, 14, 17 and 19 are left for the user |
| 4. Second look | Done: 30 more findings, 6 of them high. All high and medium ones are fixed or corrected |
| 5. Full test run | Done, all passed; the start from a new clone is noted in part 6 |
| 6. Documents | Done |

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

- Thirteen auditors run as one workflow, at most three at a time. They read a worktree of `88fd6c5` outside OneDrive.
- Every finding in `audit/FINDINGS.md` was shown again by the main session, most with a script in `audit/repro/` (run with `python -m audit.repro.<name>`).
- G, the browser: no fault. Measured on 26 pages, two sizes, two themes; whole flow of sender and receiver by keyboard alone; settings, shortcuts, printing, injected and very long text, signing out in another tab. Scripts in `audit/repro/browser/`.
- F, the history: `docs/EVALUATION.md` was only ever added to, apart from one line of Amendment 1 that was corrected in the minute it was committed. Amendment 3 has the wrong time, as deviation 34 says; its commit is before the code.
- References (part 6, begun early): every link of `docs/RESEARCH.md` was opened or looked up in PubMed, Crossref, arXiv or DataCite, and title, authors and year match. Two links refuse robots (403); the document says so for one.

## Part 3, 25 December 2026

- Fixed with a test that failed before: F-01 to F-12, F-15, F-20, F-21, F-23, F-30 to F-34, F-56, F-57. Texts corrected: F-16, 18, 22, 24 to 29, 35, 38, 40, 45, 51 to 55. The rest is in `docs/KNOWN_ISSUES.md`. How each was shown is in `audit/FINDINGS.md`.
- Decisions 116 to 125, deviations 45 to 48, Amendment 6 (`6579496`, before the code).
- New names in `experiments.run_all`: `unopened` (with attacker 7c), `marking_audit`, `blind_audit`, `e1_audit`, `e3_audit`, `restart_audit`, `races_audit`. The files of before are kept and never written again. None of the new ones has been run yet: that is part 5.
- Tests at this commit: 3,011 Python tests, 71 web unit tests, types, lint, build (143.87 kB gzipped by Vite's count) and 83 browser tests in two halves. Three Python and three browser tests failed first, because they described the old behaviour (an override with an old version is refused, no entry in "My tasks", no `export.json`). They were changed and run again alone.

## Part 4, 25 and 26 December 2026

- Six fresh reviewers (Sonnet, three at a time) read a worktree of `77e206d`, repeated the steps of every fixed finding and looked for faults in the audit's own changes. A seventh read the corrections before they were committed. The main session showed every fault again. F-60 to F-89 in `audit/FINDINGS.md`.
- Amendment 7 (`4fbcf0e`) and its addition (`59515ed`) were each committed alone, before their code and before any run.
- Decisions 126 to 130, deviations 49 and 50.
- Tests at this commit: 3,124 Python tests. The web app did not change since part 3.

## Part 5, 26 December 2026

- The runs that amendments 6 and 7 list were made once, at `a6958cb` with a clean tree. Results: `experiments/DEVIATIONS.md`, 51 to 53, and `experiments/results/RESULTS.md`.
- Tests on that code: 3,124 Python tests; 71 web unit tests, types and lint; build, main script 143.87 kB gzipped by Vite's count; 83 browser tests in two halves (35 and 48); load test passed (home page for 40 people 1.2 s, 100 people logging in at once 6.1 s for the slowest, worst wait during 30 logins 41 ms). None failed and none was skipped.

## Parts 4 and 5 again, 26 December 2026

- Three more reviewers (Sonnet, one after the other) read what the seventh had not seen: the code of the first addition to Amendment 7, the correction of that, and the gate that replaced both. F-90 to F-103, of which 10 high; all shown again by the main session. All are fixed except **F-103 (High), which is only partly fixed and waits for a decision. The audit is not signed off.**
- The second (`809ca61`) and third addition (`a3fac56`) to Amendment 7 were each committed alone before their code (`f7cd639`). Decisions 130 to 133, deviations 54 to 57.
- All runs that depend on the marking were made again at `f7cd639`. No figure changed.
- Tests on that code: 3,225 Python tests; 71 web unit tests and types; build, main script 143.87 kB gzipped; 83 browser tests in two halves (65 and 18); load test passed (40 people 1.1 s, 100 logins 6.0 s, worst wait 39 ms).

## Part 6, 26 December 2026

- **A new clone started by the README alone:** `git clone`, `uv venv`, `uv pip install`, `main.py --demo`. It answered about 18 seconds after the last command, with a new database of its own. Signing in with a demo button and opening the waiting handoff worked in Edge without an error in the console.
- README: Results 2 and 3, the marking paragraph and the limits now have the figures of part 5. New pictures of all 26 pages in two sizes.
- References: title, authors and year of all 131 links were compared with a register or the document where there is one. The 45 claims that rest on an abstract are supported by it. **Not checked line by line:** claims that rest on a full text, on the text of a patent or on a vendor's page.
- Search again: 5 web searches and 16 GitHub queries. No narrower claim is needed (`docs/RESEARCH.md`, 6.6).
- `docs/DPDP_MAPPING.md` has rows for Rules 3 to 16 now, checked against the official text of the Rules.
- `docs/FINAL_REPORT.md` is new. The corrections of references in `docs/IMPROVEMENT_PLAN.md` concern the author's own report, which is not in this repository.

## Notes

- The brief asks for "Amendment 4" for 1a. That number is taken by the outside test, so it is Amendment 5.
- The user's demo on port 8000 was stopped at about 21:31 by Claude Code itself, because the laptop was short of memory. The user has to start it again. Do not use or change its database.
- `test.db` must stay as it is: SHA-256 starts with `804fb8e2`.
- One heavy job at a time. The full browser run takes almost 10 minutes with `FULL=1`.
