# Improvement plan: healthcare handoff system

For Claude Code, working in my `healthcare-handoff-project` folder. Updated on the evening of 24 December 2026 against branch `receiver-verified` at commit `420dbd6`. This replaces the version from that afternoon, because much of it has been done since.

**Do `handoff-frontend-plan.md` first.** It fixes the server, updates the packages, and adds names, sorting, history and the new screens. This plan builds on all of that.

Add this file's name to `.git/info/exclude`, then save a copy as `docs/IMPROVEMENT_PLAN.md`.

## The job

Finish the ten improvements from my research report. Go phase by phase without waiting for me, except where a step says "ask me". Use ultracode workflows to build and to review.

| # | Improvement | Where | State on `420dbd6` | Now: 26 December 2026, branch `final-audit`. Tests, build, load test and the figures of item 5 are of commit `a6958cb`, those of item 8 of `08ed190`; the gate has not changed since. Item 10 is about documents, not a run |
|---|---|---|---|---|
| 1 | Save safely, then make it fast | Frontend plan, Step 0 | Fix written and tested, not applied | Load test passes: home page for 40 people 1.2 s, 100 people logging in at once 6.1 s for the slowest, worst wait during 30 logins 41 ms. The tests of simultaneous saves pass |
| 2 | Deadlines that work in every time zone | Done | Done | Holds: the backend and browser tests with other time zones pass |
| 3 | Safe packages and a working release build | Frontend plan, Step 0 | Updates tested, not applied | `npm audit`: 0 known problems. Release build passes, main script 143.9 kB gzipped (limit 150). Python packages match their pins, and `pip-audit`, run in a temporary environment on 25 December, knows no problem of the 44 |
| 4 | Nurses hand over a whole ward, sickest first | Phase 2 | Not started | Done. A nurse handed over 20 patients in the browser, by script, with one override, one return and one patient added late. The order holds, and the page takes the same number of queries for 5 patients as for 20. Repaired after a review: who counts as done, the order of "next patient", at most 60 patients, and what each person may see. No nurse has used it |
| 5 | Receiver check | Phase 1 | Working and measured, but too easy to pass unread | Done with typed answers and with lists that hide what is not opened, but **the target is missed**. The best attacker passes 18, 13 and 12% of single checks on typical handoffs (98, 96 and 94% with four options) and 13% with only one fact (99%). The aim was under 1%. A careful reader fails the first try 27 to 38% of the time (13 to 26% before) |
| 6 | "Ask the sender" and per-task acceptance | Phase 1 | Tasks done. Questions about the handoff not started | Done. The receiver can ask about the handoff or one line of it, the sender answers, and both see it. Hidden during a check. Tested in the browser |
| 7 | Time budget and emergency override | Phase 1 | Override done. Times are stored but not shown | Done. Every finished check shows its time to the sender, and the median stands beside the missed facts. Whether the median stays under 30 seconds is not known: no person has used it |
| 8 | Test on public handover records | Phase 3 | Our own benchmark is done. Outside test not started | Done, with a poor result. The gate finds 8 of 26 planted errors and warns needlessly about 8 of 25 records. Set 3 is not in the archive, so the final figures come from half of set 1. Nothing is known about severity, allergies, doses and plans |
| 9 | Small pilot | Phase 4 | Designed. No study mode yet | The study mode is built (`python main.py --study`) and tested from the consent form to the exported files, by script. **The pilot itself has not started: nobody has taken part.** It needs the college's written answer first, and a clinician has not read the cases |
| 10 | India's DPDP rules | Phase 5 | Not started | A mapping is written (`docs/DPDP_MAPPING.md`), the log of a crash no longer holds what somebody typed, and the app cannot change a row of the audit log. The final audit checked it against Rules 1 and 3 to 16 and the code. No lawyer has read it. No claim of compliance |

Before Phase 1, add a "Now" column to this table in `docs/IMPROVEMENT_PLAN.md`, filled in by running things rather than by reading reports.

## Rules for the whole run

- **Git.** Small commits. Do not push, force, reset or delete branches. Never write to Danish's original repository.
- **Agents.** Subagents run on Sonnet (decisions 19 and 27), heavy jobs on Opus where needed (decision 80). At most 3 at once, each in its own worktree outside OneDrive.
- **My laptop has 8 GB of memory.** Never run two test suites, builds or load tests at the same time.
- **Limits.** No paid APIs, no AI model inside the product, nothing installed system-wide, synthetic data only.
- **Honesty.** Never invent a number, result or citation. Open a source before citing it. Write "not verified" where you could not check.
- **Evaluation.** Never edit the registered protocol. A change goes in a dated amendment, committed before the new results exist.
- **My decisions stand.** Every first answer must be right (33), and the gate no longer warns about tasks due after the follow-up date (34).
- **Other decisions.** Pick a sensible default, log it in `docs/DECISIONS.md` with the next number, and carry on. If this plan and the code disagree, trust what you can test, and log it.
- **Look.** Follow `DESIGN.md` on every new screen.
- **Leave out.** AI-written handoffs, AI that finds gaps, blockchain or hash chains as a contribution, ABDM or FHIR export, and any claim of compliance, production readiness or safer patients.
- **Finishing a phase.** Run its "Done when" checks yourself, commit, and update the table.
- **Running low on usage.** Finish the step, commit and stop. The end of each phase is a good stopping point.

---

## Phase 1: Make the check hard to pass unread, and quick once read

*Improvements 5, 6 and 7*

**Why.** Someone who never opens the handoff can still pass: 36% of the time for stable patients, 27% for watchers and 45% for unstable ones (README, Results 3). The fixed answer options and the lines shown after a miss give too much away.

**First, register the change.** Add Amendment 2 to `docs/EVALUATION.md` with the new answer format, the attackers and the target below. Commit it before any new result. Keep the multiple-choice results and show both.

### Exact answers

| Fact | The receiver enters | Counts as right |
|---|---|---|
| Dose | A number and a unit | The same amount after conversion, so 0.5 g equals 500 mg |
| Deadline or due time | Date and time, in their own time zone | Within 30 minutes |
| Medicine, allergy or test | The name, typed | The same name. One wrong letter is fine in names of 6 letters or more, unless it spells another known medicine |
| Person | A search over all active staff | The same person |
| Route, frequency, severity, allergy status, start or stop, contingency plan | A choice, as now | Never enough to pass on its own |

- At least two questions take exact answers whenever the handoff has two such facts.
- Fixed rules mark the answers. Reuse `normalise`, `parse_dose` and the route and frequency tables in `receiver_check.py`.
- Nothing on screen may hint at the answer: no autocomplete from this handoff, the same staff list for everyone, and no "nearly right" messages. After a miss, the source line is shown as now.
- Prefer "Which medicine is being stopped?" to "What dose of amoxicillin?", because usual doses can be guessed.
- Start with a medicine or allergy fact when there is one. In one study, plain facts got across 38% of the time and tasks 65% (Chang et al., 2010, doi 10.1542/peds.2009-0351).
- Ask about reasons in a form that has an exact answer, such as "Which medicine was stopped because of a rising creatinine?"
- Before tuning the matching rules, write at least 100 realistic misspellings and unit variants. Report how many are wrongly refused.

### Attackers and target

Extend `experiments/receiver/unread.py` and `restart.py`. Test at every severity:
1. Guesses at random.
2. Always enters the commonest value for that field, worked out from the generated cases.
3. The best attack found so far, adapted to exact answers.
4. Restarts or reopens as often as the rules allow, and copies from the lines shown after a miss.
5. Reloads a second tab, or calls other endpoints, during a check.

**Target:** the best attacker passes fewer than 1% of single checks. Also report the chance over all attempts allowed on one handoff. It will be higher, because a failed check shows the source lines. If short handoffs miss the target, ask one more fact and report the number either way.

**Report the price too:** how often a careful reader who misses 1 fact in 10 now fails the first try, beside today's figure.

### Ask the sender

- The receiver can ask about the handoff, or about one fact, at any time. The sender sees unanswered questions first. Both sides see the answers, and everything goes in the audit trail.
- For tasks, use the existing query action instead of building a second one.
- Asking never blocks accepting. If the answer changes the content, the handoff goes back to draft and is submitted again.
- Questions and answers are hidden during a check, like the rest of the content. Add them to the leak test.

### Time budget

- Work out the seconds per check from the stored `asked_at` and `answered_at`. Show the sender the median beside the missed facts.
- The target is a median under 30 seconds. Only people can show whether that holds. Do not report a time from an automated run as if a person had taken it.
- Make entry quick: number pad for doses, the device's own date and time picker, one question per screen.

**Done when**
- The attacker results and the price are written up against the target
- "Ask the sender" works in the browser
- Every check shows its time to the sender

---

## Phase 2: Let nurses hand over a whole ward

*Improvement 4*

**Why.** Nurses run most shift handovers, but only doctors and admins can create patients (`patients.py:26`) and handoffs (`handoffs.py:48`). Nurses also see only patients they meet in a handoff.

1. **Wards.** Add a ward to users and patients. An admin sets a user's ward. A new patient gets the ward of whoever created it.
2. **Access.** Nurses and interns can create patients and handoffs in their own ward, and see that ward's patients. Without a ward they can create nothing, so a stranger who signs up gets no new power. Change `app/policy.py` and extend the authorisation matrix tests: ward A must not reach ward B.
3. **Shift session.** Add a `shift_sessions` table (ward, sender, receiver, start, end) and `handoffs.session_id`. The sender picks patients from the ward list, with the ones they already hold pre-selected. All drafts are created in one transaction. Never copy an old summary into a new draft.
4. **Order.** Sender and receiver see the same list, sorted like the handoffs list. Locked handoffs come first and never take part in the sorting. Use compact rows. Add "save and next", progress such as "7 of 20", and the running time.
5. **No shortcut.** There is no "accept all". Each patient has their own check. A session can end only when every patient is accepted, overridden or returned, and it always shows who is responsible for whom.

This makes the app useful, but it is not new. Do not claim it as novel.

**Done when**
- A nurse hands over 20 patients in one session, through the API and once in the browser, including one override, one return and one patient added late
- The sickest-first order survives those changes
- The list for 20 patients does not run one query per patient

---

## Phase 3: An outside test

*Improvement 8*

Our own cases were written by us, which is weak evidence. Use the CSIRO/NICTA synthetic nursing handover records, doi 10.4225/08/58d097ee92e95, described at pmc.ncbi.nlm.nih.gov/articles/PMC4427705.

- Keep the data outside Git. If the site will not let you download it, ask me.
- According to the paper, the first set has 101 records, labelled under headings such as MEDICATION, APPOINTMENTS and FUTURE CARE. Look only at Set 1 while you write fixed rules that turn the labels into handoff fields. Commit those rules before any gate runs. If Set 3 has the same labels, report the final numbers on Set 3.
- The paper mentions no heading for allergies, severity or contingency plans. Say at the top of the results that this test cannot cover those rules.
- Count the records and fields that do not fit. Never drop them silently.
- Plant one known error in half of the records. Compare four versions: no gate, the original seven rules, the present rules, and the present rules plus the receiver check.
- Leave Set 2 alone. The archive asks people not to reuse it repeatedly for evaluation.
- Publish the code that plants errors, not the altered records. The archive and the paper state different licences.

**Done when** `python -m experiments.run_all` also rebuilds this table, and the result is in the README beside our own, good or bad.

---

## Phase 4: Prepare the pilot, without any people

*Improvement 9*

1. Add a study mode, `python main.py --study`, that follows `docs/PILOT_STUDY.md`: practice case, four scored cases, a break, a recall test and three ratings.
2. Assign conditions from a list made in advance with a fixed seed. Add the optional third condition, reading back with the handoff in view, because the closest existing tool works that way.
3. Record a participant number, answers, times and overrides. Never record names. Export to CSV.
4. Write the analysis script: difference per person, mean, 95% bootstrap interval, and asked facts apart from unasked facts. Score answers against the case's own patient record, not only against what the sender wrote. Test the script on made-up data with a known difference, and keep that data in the tests, clearly marked as fake.
5. Write a printable consent form from the points already listed.
6. Update the sample size: about 24 people could detect a 15-point gain in recall if gains vary by about 25 points between people (80% power, 5% significance). With 12 to 20, call it a feasibility study.

Do not recruit anyone, and never present simulated people as participants.

**Done when**
- One person can run a whole session from consent form to export
- The analysis script finds the known difference in the fake data

---

## Phase 5: Documents

*Improvement 10*

1. **`docs/DPDP_MAPPING.md`.** One table: the rule, what it asks, the code that meets it, and what is missing.
   - Cover Rule 6 (access control, encryption or masking, logs kept for a year), Rule 7 (breach reports, with details to the Board within 72 hours) and Rule 8 (keeping and erasing data).
   - Work from the official text on the ministry's website or in the Gazette, not from blogs. My report took the start date, 13 May 2027, from a compliance website, so confirm it.
   - Fix cheap gaps. For example, check that logs hold no patient names. List the rest as missing, and do not claim compliance.
2. **Earlier work missing from `docs/RESEARCH.md`.** Open each one before adding it:
   - Berger et al., 2012, doi 10.3233/jrs-2012-0573
   - Riley et al., 2017, doi 10.1097/pcc.0000000000001231
   - The 2021 study of receiver-led handoffs, PubMed 32299957
   - Conway et al., 2026, doi 10.2196/106133
   - The 2022 critical-results framework, doi 10.68159/h818574697
   - Pilcher et al., 2022, doi 10.1371/journal.pone.0268239 (three hospitals in Kerala)
   - The 2024 study of handover time in two ICUs, doi 10.1186/s12913-024-12007-7
   - AHRQ's TeamSTEPPS handoff guidance
3. **Novelty.** Keep the narrowed claim and the "Do not write" list in `docs/NOVELTY.md`. Search GitHub and the web again, because the four closest projects appeared in the last three months. Finish checking the papers that cite the 2014 PKAT study, which `docs/RESEARCH.md` says was only partly done. Narrow the claim further if needed.
4. **README.** Update it for everything that changed, with new pictures and results.
5. **References.** The audit report got these wrong. Correct them wherever they appear, including in my written report:

| Ref. | Audit says | Correct |
|---|---|---|
| 3 | Menghrajani et al. (2025) | Agha-Mir-Salim et al. (2025) |
| 7 | Chow et al. (2022) | Huang et al. (2022). Chow is the last author |
| 8 | BMJ Quality Improvement Reports (2014) | Till, Sall and Wilkinson (2014) |
| 9 | BMC Health Services Research (2023) | Tataei et al. (2023) |
| 10 | JMIR Formative Research (2023) | Gottumukkala (2023) |
| 12 | MDPI (2026) | Li and Fujita (2026), in *Smart Cities* |
| 14 | LogProof (2025) | Nagpal et al. (2025) |
| 15 | Scientific Reports (2025) | Chakravarthy et al. (2025) |

*State on 26 December 2026: all eight corrections were confirmed in Crossref or PubMed. None of the wrong forms stands in this repository. The audit report and the written report are not in it, so they still have to be corrected there. The DOIs, in the same order: 10.2196/70358, 10.1097/JMQ.0000000000000044, 10.1136/bmjquality.u202926.w1359, 10.1186/s12913-023-09502-8, 10.2196/43758, 10.3390/smartcities9100179, 10.1109/ises67504.2025.00073, 10.1038/s41598-025-13831-5.*

The audit also says that only 4% of handover tools make responsibility explicit. The source (PMC12312997) counts 3 of 80 stated reasons for building a tool, not 4% of tools.

**Done when**
- Every claim in the README points to a test, a result or a source
- Every DPDP row names code or says "missing"
- Every reference opens

---

## Phase 6: Independent check

1. Use fresh subagents that have not seen the work. Give each one job:
   - Follow the README from a clean clone on this laptop
   - Try to accept without understanding, read content during a check, lose a task, or reach another ward
   - Compare every number in the documents with the result files
   - Open every reference
2. Fix what they find. Run the full suite, the load test and the web build once more.
3. Write `docs/FINAL_REPORT.md`, one page: each of the ten improvements as done, partly done or not done, with its proof. Add the results, including the poor ones, and what is not verified.

**Done when**
- The clean clone runs from the README alone
- All ten rows in the final report have proof beside them

---

## Things only I can do

List these at the end. Do not attempt them.
- Ask Danish for permission and a licence
- Get the college's written answer on ethics before anyone takes part in the pilot
- Ask the dataset's maintainers which licence applies
- Time myself on 10 handoffs, as a first look at the 30-second target
- Approve any push

## When you stop or finish

Tell me in under 300 words: the status table, what failed, what is not verified, what I need to do, and the exact push commands.

To continue in a new session, I will say: "Continue `docs/IMPROVEMENT_PLAN.md` from the first phase that is not done."
