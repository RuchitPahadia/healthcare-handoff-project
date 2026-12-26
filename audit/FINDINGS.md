# Findings of the final audit

25 December 2026, on the code of commit `88fd6c5`. Thirteen independent auditors looked at one area each. A finding stands here only if I showed it again myself.

- **Critical:** content leaks during a check, acceptance without check or override, a lost task or responsibility, access to someone else's data, or a wrong published result.
- **High:** a documented rule the server does not enforce, a crash, lost data, or a different medicine or a tenfold dose accepted.
- **Medium:** wrong behaviour with a workaround, or a misleading statement.
- **Low:** everything else.

Scripts are run from the project folder with `.venv/Scripts/python -m audit.repro.<name>`. They end with `FAULT` or `OK`. Scripts called "auditor's" or "reviewer's" are in `audit/repro/records/`, as a record; they do not run from there. Those under `audit/repro/browser/` are explained in the README there.

**59 findings:** 2 critical, 7 high, 25 medium, 25 low. The second look (part 4) added 44: 16 high, 12 medium, 16 low.

| Number | Severity | Where | What is wrong | Shown by | State |
|---|---|---|---|---|---|
| F-01 | Critical | `app/api/v1/my_tasks.py:32` | During a check, `GET /me/tasks` holds an entry for the hidden handoff only if a task is offered in it. The contract promises one for each locked handoff. | `locked_tasks` | fixed |
| F-02 | Critical | `app/api/v1/handoffs.py:266` | During a check, accepting with an override and a wrong `expected_version` answers `409 VERSION_CONFLICT` with `current_version`, which grows with every task and edit of the hidden handoff. Nothing is accepted and the check stays open. | `override_version` | fixed |
| F-03 | High | `app/domain/answers.py:85,99` | A wrong strength inside a medicine's name counts as right: digoxin 125 mg for "Digoxin 0.125", heparin 5000 mg for 5000 units, morphine 10 mg/ml for 10 mg/5 ml. | `marking` | fixed |
| F-04 | High | `app/domain/known_names.py:126` | "Normal saline" (0.9%) counts as right for sodium chloride 3% and 0.45%. | `marking` | fixed |
| F-05 | High | `app/domain/answers.py:216` | "Paracetamol (with codeine)" is passed by "paracetamol", "Piperacillin (with tazobactam)" by "piperacillin". | `marking` | fixed |
| F-06 | High | `app/schemas/patient.py:13` | A written rule is not enforced: spaces around a patient's MRN and name are kept, so "MRN-7", "MRN-7 " and " MRN-7" are three patients, and both fields may be blank. | `rules_not_kept` | fixed |
| F-07 | High | `main.py:375` | The limit of 10 failed logins can be avoided by any program on this computer: the server believes the address in `X-Forwarded-For`. 40 of 40 further guesses were checked. Signing up is limited the same way. | `login_limits` | fixed |
| F-08 | High | `migrations/env.py:40` | Each statement that changes a table is final on its own. An upgrade that is cut off, or that two starts run at once, leaves a database that no later start can upgrade ("table … already exists"). Cut off at 64 places, 52 were beyond repair; of 6 double starts, 3. After a first start that was cut off, the message also gives wrong advice (`main.py:133`). | `cut_off` | fixed |
| F-09 | High | `migrations/versions/0002_receiver_check_and_custody.py:66` | Upgrading a database of revision 0001: where the receiver had accepted and an escalation was resolved later, the sender becomes responsible again and finished tasks go back as offers. Nothing records it. | `old_accept` | fixed |
| F-10 | Medium | `app/domain/answers.py:304` | One wrong letter makes another test, procedure or allergen that no list holds: urethroscopy for ureteroscopy, pyelogram for myelogram, MRI ilium for ileum, custard for mustard. | `marking` | fixed |
| F-11 | Medium | `app/domain/answers.py:75` | A wrong route counts as right: IV for oral vancomycin. A route may be left out, not changed. | `marking` | fixed |
| F-12 | Medium | `app/domain/known_names.py:214` | The letter A is dropped from test names: "vitamin" for "Vitamin A level", "hepatitis IgM" for "Hepatitis A IgM". | `marking` | fixed |
| F-13 | Medium | `app/domain/answers.py:62` | "paracetamol" is wrong for "Paracetamol PRN", "penicillin" for "Penicillin - anaphylaxis". | `marking` | known issue, for the owner to decide |
| F-14 | Medium | `app/domain/custody.py:701` | After an admin has moved an accepted handoff to someone else, an escalation and its end leave only the removed receiver able to check and accept. The new responsible person cannot accept, return or complete it. If sender and old receiver are both deactivated, nobody can. | `reassigned_receiver` | known issue with a way out, for the owner to decide |
| F-15 | Medium | `docs/EVALUATION.md`, Amendment 5; `experiments/receiver/unopened.py` | "6b and 7b see the severity and use it as well as they can" is not true. They never weigh a learning case by the deadline that the lists still show. An attacker that does passes more often (development seeds: 175 against 109 of 1,200 checks), so the planned run would have made part 1a look better than it is. Weighing the severity did not help. Nothing was published yet. | `attacker_terms` | fixed; the run is part 5 |
| F-16 | Medium | `README.md:93,103`, `experiments/DEVIATIONS.md:145` | The races marked "Finished app" were run on 89e0401, where requests were handled one after the other (`async def`). Since c926bff they run in threads. Neither text says so. | `git log -S` | text corrected |
| F-17 | Medium | `app/domain/gate.py:665` | A change from IV to oral, written as STOP and START, is always blocked, and a block cannot be explained away. The benchmark cannot see it: no clean handoff names a drug twice. | `gate_counts` | known issue with a way out, for the owner to decide |
| F-18 | Medium | `README.md:82` | 25 of the 282 faults that our first gate "caught" were warnings it gives on the same handoff without the fault: 25 of the 50 for which no rule was written, and 25 of the 185 that can be written down. The present gate has none. | `gate_counts` | text corrected |
| F-19 | Medium | `app/domain/custody.py:450` | Handoffs that nobody can move: after the steps `OWNS_OPEN_WORK` asks for, a draft or a handoff under review has a responsible person who may not edit, send, return, accept or complete it. The admin may not either. Way out: switch the old account on again. | `stuck` | known issue with a way out, for the owner to decide |
| F-20 | Medium | `web/src/api/client.ts:195,206,212` | A task decision, a task reassignment and a handoff reassignment are sent without the version, so one from an old page goes through: an ACCEPT for "Recheck potassium" is stored for "Stop the potassium infusion now". | `old_pages` | fixed |
| F-21 | Medium | `app/services/user_service.py:75` | Two admins changing one role at once leave a trail that names the wrong old role. | `role_race` | fixed |
| F-22 | Medium | `README.md:21` | "Without a ward, a nurse can create nothing." The server refuses patients, handoffs and shift handovers, but a nurse without a ward who takes part in a handoff can add tasks and questions to it. | `ward_rules` | text corrected |
| F-23 | Medium | `app/auth/routes.py:111`, `app/auth/throttle.py:35` | An address that is already refused can make the app forget the failed logins of another one, by naming 10,000 made-up accounts. | `login_limits` | fixed |
| F-24 | Medium | `README.md:82,148` | "Needless warning": 17 of 25 for the original rules against 8 of 25 for ours, and 600 of 600 in Results 1. Every one of the original's is the same reminder, "items are still open". Without it they would have none. The README does not say so. | `outside_facts`, `e1.md` | text corrected |
| F-25 | Medium | `README.md:143`, `docs/EVALUATION.md:165` | "Spoken Australian handovers, written down". The archive says that the texts were written first and spoken afterwards. | `outside_facts` | text corrected |
| F-26 | Medium | `experiments/outside/records.py:57` | Amendment 4 promises that nothing is dropped silently. Words that the archive gave no label (1,539 of 3,991 in the development half) are left out, and nothing says so. | `outside_facts` | text corrected |
| F-27 | Medium | `README.md:120,162` | Says the lists show the summary and the offered tasks before a handoff is opened, and gives the attacker's rate with them. Since part 1 they show neither. | read, `tests/test_unopened.py` | text corrected; new rates in part 6 |
| F-28 | Medium | `docs/NOVELTY.md`, `docs/PLAN.md`, `docs/DEMO.md:69` | The missed target of under 1% is not named, and the demo answers "can it be passed without reading?" with "sometimes". It passed 48 to 57% of single checks. | read | text corrected |
| F-29 | Medium | `web/src/components/common/PublicPage.tsx:18`, `docs/DEMO.md:24` | "Changes only after the receiver passes a short check, or uses a logged override". An admin can also move it. | `reassigned_receiver`, first line | text corrected |
| F-30 | Medium | `app/study/analysis.py:43` | One answer with a pasted line separator (U+2028) or vertical tab, as Word makes them, crashes the whole analysis. | `study_files` | fixed |
| F-31 | Medium | `app/study/analysis.py:52` | The analysis gives numbers for damaged files: lost lines, lines that stand twice, conditions swapped, a person missing from the list, marks given twice. One of them turns +5.6 points into -5.6. | `study_files` | fixed |
| F-32 | Medium | `app/study/analysis.py:255` | "The whole interval is above 0" is written for two people as well. Without any true difference that happens in 46% of draws with 2 people, 18% with 5, 14% with 12 and 4.5% with 24. | `study_files` | fixed |
| F-33 | Medium | `app/study/__main__.py:60` | An export after the cases were changed puts the new right answers beside the old answers. The server refuses such a database, the export does not. | read; test in part 3 | fixed |
| F-34 | Medium | `app/study/analysis.py:328` | Nothing in an export or a report tells whether the numbers come from a study database. A report on made-up files looks like a real one. | `study_files`, `tests/study/FAKE_export.py` | fixed |
| F-35 | Low | `README.md:116` | The three rows "Only one fact" are one set of cases shown three times, not three confirmations. | `typed_final.json` | text corrected |
| F-36 | Low | `app/domain/custody.py:650` | A task stays offered to an account that was switched off, and cannot be offered again. The owner can still complete it. | `stuck` | known issue |
| F-37 | Low | `app/domain/custody.py:370` | A return or a new receiver clears a recorded task decision without an entry of its own. | `custody_small` | known issue |
| F-38 | Low | `docs/API_CONTRACT.md:87` | Says that a new receiver of a draft takes over the old one's tasks, recorded as REASSIGN. They are only offered. | `custody_small` | text corrected |
| F-39 | Low | `app/db/versioning.py:16` | Somebody who has never opened a handoff learns its version from a refused accept (3 tasks: 5, none: 2). The lists leave it out because it counts the tasks. | `rules_not_kept` | known issue |
| F-40 | Low | `docs/API_CONTRACT.md:99,139,293` | Says that an admin can return a handoff (403) and that tasks can be added unless COMPLETED (also refused under review and when escalated). `GET /auth/health` is missing. | `rules_not_kept` | text corrected |
| F-41 | Low | `app/api/v1/shift_sessions.py:69` | During a check the session page still gives the record number of a patient who was taken out of the session. PLAN allows id, name, status and check id only. | `ward_rules` | known issue |
| F-42 | Low | `app/api/v1/patients.py:41` | A nurse of another ward can find out that a record number is in use (409 instead of 201). | `ward_rules` | known issue |
| F-43 | Low | `main.py:287` | No `Content-Security-Policy`, no protection against being shown inside another page, no `nosniff`. `/api/docs` loads a script from a public server. | auditor's `headers.py` | known issue |
| F-44 | Low | `app/api/v1/search.py:10` | A search that starts with a NUL character finds every record the person may see anyway. | shown once | known issue |
| F-45 | Low | `README.md:141` | Leaves out some limits of the outside test: both halves have the same authors, how little fits our form (1 of 34 medicines got an entry), and that the 8 of 26 depends on which kinds of error the seed drew. | `outside.md` | text corrected |
| F-46 | Low | `app/domain/text.py:12` | An override reason of twelve invisible characters (U+1D159) is accepted. | `accept_small` | known issue |
| F-47 | Low | `app/services/custody_service.py:179` | An override that finds the pass just used is told `CHECK_REQUIRED`. | `accept_small` | known issue |
| F-48 | Low | `app/domain/custody.py:685` | A pass stays valid after an admin moves the task whose owner was asked. | `accept_small` | known issue |
| F-49 | Low | `app/domain/known_names.py:214` | "international normalised ratio" for "INR" and "iodinated contrast media" for "Iodinated contrast" are refused. | `marking` | known issue |
| F-50 | Low | `app/domain/answers.py:335` | A local time that a clock change skipped is accepted as a deadline. | blind list | known issue |
| F-51 | Low | `docs/PLAN.md:123` | The rates of the source-line copier are those of the four-option check. With typed answers it does better: 100% for 10 facts and a stable patient, not 0%. | `e3_typed.json` | text corrected |
| F-52 | Low | `README.md:103` | Lists what changed since the race and crash tests, but not the wards and shift handover. | `git diff --stat 89e0401` | text corrected |
| F-53 | Low | `README.md:122` | "Passed exactly as often" is true for handoffs with one fact, not for the typical ones (1153 and 1146 of 2000). | `typed_final.json` | text corrected |
| F-54 | Low | `experiments/DEVIATIONS.md:120` | Does not say that the first committed E3 results (fc34899) were replaced by others: 1,784 of 26,274 values differ. | compared both | text corrected |
| F-55 | Low | `README.md` | "All tables: RESULTS.md", but `further.md`, a part of `e3.md` and `restart.md` are not in it. | read | text corrected |
| F-56 | Low | `app/study/analysis.py:39` | A score sheet saved in the Windows code page crashes the analysis instead of being refused with advice. | read | fixed |
| F-57 | Low | `app/study/analysis.py:77` | An answer that is only a control character makes the analysis refuse the sheets with the wrong reason. | auditor's `s1_roundtrip.py` | fixed |
| F-58 | Low | `app/study/session.py:158` | The reason for an override is free text and is exported. The consent form does not name it. | read | known issue |
| F-59 | Low | `migrations/versions/0002_…py:150`, `0003_…py:32` | Going back to an older revision loses more than its text says: names, allergy status, severity, refused and queried tasks (they come back as accepted). The README says to copy the file first. | auditor's `after_roundtrip.py`, `losses.py` | known issue |

## How each fix was shown

Every test below failed on the code before the fix and passes now. All fixes are in one commit, as the user asked. "Script" is the one in the table above; it said FAULT before and says OK now.

| Finding | What changed | Tests | Before, after |
|---|---|---|---|
| F-01 | Every hidden handoff has the same entry in `proposed`; `owned` leaves their tasks out | `tests/test_locked_lists.py`, `tests/integration/test_leak.py` | 7 failed; 138 passed. Script OK |
| F-02 | An override during a check does not look at `expected_version` | `test_an_override_during_a_check_does_not_tell_the_version`, `test_an_override_outside_a_check_still_needs_the_right_version` | 4 failed, 1 passed; 5 passed. Script OK |
| F-03, 04, 05, 10, 11, 12 | Amendment 6, points 1 to 6 | `tests/check/test_answers.py`, "amendment 6" | 27 failed, 133 passed; 160 passed. Script OK. `stricter`: nothing newly accepted, and what can be asked by name is the same |
| F-06 | MRN and name are trimmed and must be visible | `tests/test_patients.py` | with F-07, 21 and 23: 12 failed, 77 passed; 118 passed (with two more files) |
| F-07 | `X-Forwarded-For` is not believed | `tests/test_demo_sign_in.py`, `tests/test_hardening.py` | see F-06. Script OK |
| F-08 | An upgrade is one transaction that locks the file first | `tests/test_migrations.py` | with F-09: 3 failed, 18 passed; 21 passed. Script: 52 of 64 cut-off states and 3 of 6 double starts beyond repair before, 0 of 65 and 0 of 6 now |
| F-09 | The ACCEPT entry of the present receiver decides, not only the status | `tests/test_model_migration.py` | see F-08. Script OK. It did not work on a real old database: F-60 |
| F-15 | Attacker 7c, which weighs the deadline | `test_7c_weighs_a_learning_case_by_how_near_its_deadline_is` | new; the measurement itself is part 5 |
| F-20 | The web app sends the version with a decision, a reply, an offer and both reassignments | `web/e2e/flow.spec.ts`, "a decision on a task that was changed meanwhile is not stored" | failed; passes. Script OK |
| F-21 | The account is locked and read again before the old role is noted | `tests/test_race_regressions.py` | see F-06. Script OK |
| F-23 | The address limit is asked first, and a refused address is not counted | `tests/test_hardening.py` | see F-06. Script OK |
| F-30 to 34, 56, 57 | Amendment 6, "The study's analysis" | `tests/study/test_analysis.py`, `tests/study/test_records.py` | 26 failed; all 183 of `tests/study` pass. Script OK |

Scripts that still say FAULT show known issues: `reassigned_receiver` (F-14), `gate_counts` (F-17), `stuck` (F-19, 36), `custody_small` (F-37), `rules_not_kept` (F-39), `ward_rules` (F-41, 42), `accept_small` (F-46 to 48). `ways_out` shows that the ways out in `docs/KNOWN_ISSUES.md` work.

The texts were checked against the stored results again before they were changed. New for F-24: on both sets of 600 clean handoffs, "items are still open" is the only warning of the original rules (600 of 600, twice).

## Second look (part 4)

26 December 2026. Six fresh reviewers repeated the steps of every fixed finding on commit `77e206d` and looked for new faults in the audit's own changes. What they found stands here only if I showed it again. A seventh reviewer read the corrections before they were committed (F-85 to F-89), and three more read each following round (F-90 to F-103). **44 more findings:** 16 high, 12 medium, 16 low. "Ours" means that the audit made the fault itself in part 3 or 4, or that its fix did not work.

| Number | Severity | Where | What is wrong | Ours | Shown by | State |
|---|---|---|---|---|---|---|
| F-60 | High | `migrations/versions/0002_…py` | The fix of F-09 did nothing for a real old database. The first version of the app wrote an accept as UPDATE of the status, never as ACCEPT, and my script had put an ACCEPT there by hand. The sender still became responsible, and a finished task went back as an offer. | yes | a database made by the code of cefacd9; `old_accept` | fixed |
| F-61 | High | `app/domain/answers.py` | "Digoxin 125 mg" counts as right for "Digoxin .125 mg": a strength that begins with a point was read without it. | no | `tests/check/test_answers.py` | fixed |
| F-62 | High | `app/domain/answers.py` | The normal saline rule also hit names that only contain the words. "Half-normal saline 0.45%" and "Normal saline + 5% dextrose" no longer matched their own copy, so the check stopped asking for them, and for other medicines asked in the same question. | yes | `stricter` | fixed |
| F-63 | Medium | `app/domain/answers.py` | "Paracetamol (plus codeine)" refused its own copy, and "Calcium carbonate (with vitamin D)" could no longer be asked. | yes | `stricter` | fixed |
| F-64 | Medium | `app/domain/answers.py` | A remark that names a medicine became a part of the name: "omeprazole" was refused for "Omeprazole (with aspirin cover)". | yes | `stricter -c` | fixed |
| F-65 | Medium | `app/domain/answers.py` | The letter A counted only right after its word: "influenza B and A" was refused for "Influenza A and B", "hepatitis A IgM" for "Hepatitis (A) IgM". | yes | `stricter -c` | fixed |
| F-66 | Medium | `app/domain/answers.py` | "Influenza swab" counts as right for "Influenza B swab", and "hepatitis swab" for "Hepatitis B swab": the b of "swab" was taken for the letter. | no | `tests/check/test_answers.py` | fixed |
| F-67 | Medium | `migrations/versions/0007_…py` | Whoever accepted a handoff whose escalation was resolved later did not count as having opened it, against decision 114. Their lists hid its summary and priority. | yes | reviewer's `b4.py` | fixed |
| F-68 | Medium | `app/study/__main__.py`, `analysis.py` | Any database file called `study.db`, in any folder, passed as the study's own. | yes | reviewer's `t4_db_and_change.py` | fixed |
| F-69 | Medium | `app/study/analysis.py` | Amendment 6 and `docs/STUDY_MODE.md` say that missing lines are refused. Lost lines of a handoff, of ratings or of a whole person were analysed, and so was a scorer's sheet whose numbers had been sorted without the rest, which turned a mean of 50 into 0. | yes | `study_files` | fixed |
| F-70 | Medium | `experiments/DEVIATIONS.md`, 47 | My correction of F-54 compared the first E3 file with the wrong version: 2,104 of 26,274 values differ from the published ones, not 1,784. | yes | reviewer's `e3_dev47.py` | text corrected |
| F-71 | Medium | `docs/EVALUATION.md`, Amendment 6 | "Nothing is newly accepted" and "what the check can ask by name does not change" were false. My comparison held no name of these kinds. | yes | reviewer's `diff2.py` | corrected by Amendment 7 |
| F-72 | Low | `app/domain/answers.py` | A misspelt other route counts as right: "intravenus vancomycin" for "Oral vancomycin". | no | `tests/check/test_answers.py` | fixed |
| F-73 | Low | `app/auth/demo.py` | Since F-07 the demo sign-in took somebody behind a proxy or tunnel on this computer for this computer. | yes | `tests/test_demo_sign_in.py` | fixed |
| F-74 | Low | `app/api/v1/handoffs.py` | Of two overrides sent at the same instant during a check on another handoff of the patient, the loser was told the version, as in F-02. | no | reviewer's `p6.py` | fixed |
| F-75 | Low | `app/study/analysis.py` | A damaged `export.json` crashed the analysis instead of being refused by name. | yes | `tests/study/test_records.py` | fixed |
| F-76 | Low | `experiments/receiver/unopened.py` | A run with `--keep` reused what the attackers had learnt from other learning cases. | yes | `tests/experiments/test_unopened.py` | fixed |
| F-77 | Low | `experiments/run_all.py` | Results of the marking were not called out of date when a list they depend on changed. | no | read | fixed |
| F-78 | Low | `README.md` | It called `e3.md` and `restart.md` later searches, and said "one result, not three" of a table in which one column differs. | yes | read | text corrected |
| F-79 | Low | `audit/repro/study_files.py` | The script named as the source of "18% with 5 people" no longer printed it. | yes | `study_files` | fixed |
| F-80 | Low | `docs/API_CONTRACT.md` | It said that `owned` holds locked entries. They are in `proposed`. | yes | read | text corrected |
| F-81 | Low | `app/services/handoff_service.py` | A new priority alone does not close the handoff in the lists again, so a receiver who had opened it reads the new priority there. | no | reviewer's `p5.py` | known issue |
| F-82 | Low | `app/services/check_service.py` | The page of an old failed check says that no attempts are left after the sender changed the handoff. | yes | reviewer's `p5.py` | known issue |
| F-83 | Low | `app/api/openings.py` | The first opening of a handoff answers 503 if another program holds the database for more than 5 seconds. | yes | reviewer's `gets_locked.py` | known issue |
| F-84 | Low | `app/domain/answers.py` | A strength without a unit can be read with any: "co-codamol 30 units" for "Co-codamol 30/500". | no | `stricter -c` | known issue; that example is refused since Amendment 7's third addition, "heparin 500 units" for "Heparin 500 tabs" is not |
| F-85 | High | `app/domain/answers.py` | The decimal comma was dropped: "digoxin 125 mg" counts as right for "Digoxin 0,125 mg", and "warfarin 15 mg" for "Warfarin 1,5 mg". | no | `tests/check/test_answers.py` | fixed |
| F-86 | Medium | `app/domain/answers.py` | "Normal saline" counts as right for "1/2 normal saline". | no | `tests/check/test_answers.py` | fixed |
| F-87 | High | `app/domain/answers.py` | "Warfarin" counts as right for "Aspirin (with clopidogrel) (warfarin)": after the first bracket had joined the name, the second counted as another name of it. | yes | `tests/check/test_answers.py` | fixed |
| F-88 | High | `migrations/versions/0002_…py` | A database taken down to the first version and up again forgot every admin's reassignment, although the audit trail names the person. The receiver or the sender became responsible again. | no | `tests/test_model_migration.py` | fixed |
| F-89 | Low | `app/study/analysis.py` | A missing column, an empty time or a word where a number belongs crashed the analysis instead of being refused by name. | partly | `tests/study/test_analysis.py` | fixed |
| F-90 | High | `app/domain/answers.py` | "Haloperidol 5 mg" counts as right for "Haloperidol:.5 mg", and "warfarin-.5 mg" for "Warfarin 5 mg": a leading point was read only after a space or a bracket. Amendment 7 had set this rule, so the rule was wrong too. | yes | `tests/check/test_strength_grid.py` | fixed |
| F-91 | High | `app/domain/answers.py` | "Normal saline" (0.9%) counts as right for "Sodium chloride 0.45% (1/2-normal saline)" and "0.18% (1/5 normal saline)". | yes | `tests/check/test_strength_grid.py` | fixed |
| F-92 | High | `migrations/versions/0002_…py` | The fix of F-88 went too far. If a database was taken down to the first version and somebody accepted a handoff there, the way up made the sender responsible again, because the trail names the sender in an older entry. | yes | `tests/test_migration_histories.py` | fixed |
| F-93 | Medium | `app/domain/answers.py` | "Clarithromycin" is refused for "Clarithromycin (with caution with warfarin)": any medicine in the bracket made it a combination. | yes | `tests/check/test_answers.py` | fixed: not asked by typing |
| F-94 | Medium | `migrations/versions/0007_…py` | A receiver who had accepted no longer counts as having opened a handoff if its sender had edited the draft before sending it. | yes | `tests/test_model_migration.py` | fixed |
| F-95 | High | `app/domain/answers.py` | F-85 was not fixed after a comma or a full stop: "digoxin 0.005 g" (5 mg) counts as right for "Digoxin,0,05 mg". Found by my own grid, not by a reviewer. | no | `tests/check/test_strength_grid.py` | fixed |
| F-96 | Low | `app/domain/answers.py` | "Influenza swaa" counts as right for "Influenza A swab". | yes | `tests/check/test_answers.py` | fixed |
| F-97 | Low | `app/study/analysis.py` | One time below zero, which the export writes if the clock was set back during a step, stopped the whole analysis. | yes | `tests/study/test_analysis.py` | fixed |
| F-98 | High | `app/domain/answers.py` | More odd spellings of a strength or a half: "normal saline" is right for "0.5 normal saline", "digoxin 125 mg" for "Digoxin ,125 mg", "paracetamol" for "Paracetamol (with low dose codeine)". | no | `tests/check/test_answers.py` | fixed |
| F-99 | High | `app/domain/answers.py` | A bracket that does not begin with "with" was left out, whatever it held: "paracetamol" is right for "Paracetamol (w/ codeine)", "aspirin 300 mg" for "Aspirin 75 mg (clopidogrel 300 mg)". | no | `tests/check/test_answers.py` | fixed |
| F-100 | High | `app/domain/answers.py` | So was a strength in it that the rules cannot read: "paracetamol 500 mg" is right for "Paracetamol (1 gm)", "morphine 100 mg" for "Morphine (10mgs)". | no | `tests/check/test_answers.py` | fixed |
| F-101 | High | `app/domain/answers.py` | Strengths were compared without the medicine they belong to: "aspirin 300 mg and clopidogrel 75 mg" is right for "Aspirin 75 mg and clopidogrel 300 mg", and "co-codamol 30/30" or "seretide 50" for one that is written "30/500" or "250/50". | no | `tests/check/test_answers.py` | fixed |
| F-102 | High | `app/domain/answers.py` | "Gentamicin 5 mg/kg" is right for "Gentamicin 5 mg". | no | `tests/check/test_answers.py` | fixed |
| F-103 | High | `app/domain/known_names.py` | Some other substances one letter away passed as a slip: "sodium nitrate" for "Sodium nitrite", "sodium chlorite" for "Sodium chloride", "coumarin" for "Warfarin". | no | `tests/check/test_answers.py` | **partly fixed, open, for the owner to decide:** the pairs that were found are refused now, but "clorazepam" is still right for lorazepam and clonazepam |

The seventh reviewer also found faults in corrections that had not been committed yet, so they are no findings of their own: "inj.10 mg" read as 0.10 mg, "normal saline 3%" right for "Normal saline", "paracetamol" right for "Paracetamol (with codeine and caffeine)", the exact copy of "Paracetamol (with codeine) from own supply" and "abdominl xray" refused, and a returned handoff counted as opened after a way down and up. All are corrected, each with a test (addition to Amendment 7).

**Why the rounds came to an end.** Each correction taught the rules one more odd spelling, and each review found the next. Since the third addition to Amendment 7 the rules read less instead: a gate lets only names through that have one meaning, and what a review still finds makes the gate narrower. The tenth reviewer attacked the gate and found F-99 to F-103. The version after that is not read by another reviewer. Instead, a comparison on about 11,000 written names shows that it accepts nothing and asks for nothing that the reviewed version did not. That holds for those names. It does not show that no gap is left. Two faults of versions that were never committed are no findings of their own: "morphine 0.1 mg" for "Morphine (MST).10 mg", and a crash on 160 circled numbers.

**What changed in the marking**, on the 429 answers that the reviewer wrote (not blind: the reviewer had seen the tests of Amendment 6): of 219 wrong answers that can be asked, 63 were accepted before the audit and 6 are now (one of them, "62,5 mcg" for 62.5 micrograms, is right since the decimal comma counts); of 193 right ones, 32 were refused before and 27 are now. On about 6,000 names drawn from the lists, the same names are asked as before the audit.

## Known before and described correctly, so not counted

- An admin who takes a check can find the owner of a hidden task by trying to deactivate people (KNOWN_ISSUES). I checked that such a question is only ever a follow-up: 0 of 600 first questions.
- A task owner who is nothing else sees the row of the handoff in the list, summary included. That also holds for a receiver who was replaced and still owns a task.
- The missed facts stay readable during a check. A helper who escalates voids a check with a wrong answer. OxyNorm counts for OxyContin. "24 hour ECG" and "12-lead ECG" count as one test.

## Checked by me and found right

- `twenty`: a shift of 20 patients with an override, a return and a late one. Order, responsible people and the trail agree with the database; one pass accepts nobody else; ward 5 and a nurse without a ward see and change nothing.
- `migrations`: all seven up, down and up again on copies of two filled databases. No row, key, owner or responsible person is lost on the way up.
- `recompute`: 9,722 rates and intervals.
- `browser/`: 26 pages and states at two sizes in both themes, keyboard only, printing, settings, shortcuts, injected text.
- Packages, 25 December: `pip-audit` on `requirements.txt` (44 packages) and `npm audit` find no known problem. The old packages in this folder's `.venv` that have some are not in `requirements.txt` and nothing imports them.
