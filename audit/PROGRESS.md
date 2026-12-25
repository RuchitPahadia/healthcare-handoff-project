# Progress of the final audit

For a new session: read this first, then `audit/FINDINGS.md`. The branch is `final-audit`, made from `integration`. Never push `main`, and never touch the repository of the teammate.

**Commits:** one per part, not one per fix (the user, 25 December 2026). An amendment in `docs/EVALUATION.md` is committed on its own, before the code and results it covers.

| Part | State |
|---|---|
| 0. Start | Done |
| 1a. Lists hide the content until the handoff is opened | Done; the registered run is part 5 |
| 1b. `docs/DEMO.md` | Done; walk through it again after part 3 |
| 2. Audit | Not started |
| 3. Fix | Not started |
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

## Notes

- The brief asks for "Amendment 4" for 1a. That number is taken by the outside test, so it is Amendment 5.
- A demo of the user listens on port 8000. It was not started by the audit: do not stop it, and do not use its database.
- `test.db` must stay as it is: SHA-256 starts with `804fb8e2`.
- One heavy job at a time. The full browser run takes almost 10 minutes with `FULL=1`.
