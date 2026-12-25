# Evaluation protocol

Written and committed before the new gate, the benchmark and the simulator were built. It is not edited after results are seen. Any deviation goes in `experiments/DEVIATIONS.md`.

Everything runs with `python -m experiments.run_all`. Master seed: 20261224. Intervals are 95% Wilson intervals. No p-values.

## What this can and cannot show
Synthetic data and simulated receivers show how the mechanism behaves. They do not show that clinicians understand more, or that patients are safer. The faults are ones we thought of, so recall here is not recall on real handoffs. Cases made from templates are not independent draws from real practice, so the intervals describe this generator only and look tighter than our real uncertainty. Every rate is therefore shown with its count (k/n), per variant.

## E1. Fault benchmark (C)

**Data.** Structured synthetic handoffs. Each faulty case is a clean case with exactly one injected fault and a label naming the type, variant and field.
Types: `missing_fact`, `contradiction`, `wrong_owner`, `impossible_deadline`, `padded_rationale`, `unclear_instruction`; 200 cases each. Clean controls: 600, at least half with valid shorthand (PRN, STAT, NPO, q8h, BD and similar), each token recorded.
**Clean** means: severity set; allergy status set and consistent; a non-empty summary; a future deadline; every medication change has drug, action and a specific reason, and a dose when started or increased; every pending test has a due date; WATCHER and UNSTABLE patients have a contingency plan; no contradiction.
Every type includes subtler variants, for example a plausible but wrong owner, a dose wrong by a factor of ten, or a reason that is fluent but empty.

**Independence.** The generator is written by an agent working in a folder with only the data schema, the definition of clean and the six type names, without the gate's rules, code or this file. The gate is frozen before its first run on the benchmark, and its commit is recorded. The same person designed the fault types and the gate, so this is separation of authors, not full independence.

**Arms.** (1) no gate; (2) the original 7 rules, run in a checkout of `d631086`; (3) the new gate; (4) the new gate plus the receiver check.

**Outcome.** *Caught*: the arm raises a finding about the faulty field. Blocks and warnings are reported separately. A block for an unrelated reason is not a catch and is counted on its own. *False block*: a clean case is blocked. *False warning*: a clean case gets a warning.

**Fairness to the original rules.** Medication facts become MEDICATION items with the reason as description, tests become LAB_TEST items, and the summary carries over, because those are the only places the original rules look. Allergies, severity and contingency plans have no place in the original and are reported as "not representable": recall is given over all faults and over representable faults only.

**Metrics.** Recall per type and variant; precision (depends on our 1,200 to 600 mix, so it is not a real-world figure); false-block and false-warning rates on clean cases, overall and per shorthand token.

**Questions that could go either way**
- H1: on representable faults, the new gate catches more than the original rules.
- H2: the new gate has fewer false blocks on clean cases, and its false-warning rate stays below 10%.
- Q1 (main result): on variants that no rule was written for, how much does the new gate catch? We expect it to be low, and will show it first.

**Design limit, not a hypothesis.** Arm 4 cannot catch more sender faults than arm 3: a check cannot ask about a fact that was never written, and does not know that a written fact is wrong. It is included to show that A and the gate solve different problems.

## E2. Custody (B)

Three builds: the original (`d631086`), the stabilised code (the last commit before migration 0002) and the final code. The middle one separates ordinary bug fixes from contribution B.

- **Model exploration.** Breadth-first search over every reachable state of `app/domain/custody.py` with 2 tasks, and 3 if it finishes within 5 minutes: states, transitions, violations of I1 to I7. The explorer must also catch three deliberately broken versions of the rules; otherwise its silence means nothing.
- **Same harness on all three builds.** Abstract actions driven through each build's real HTTP routes in-process, breadth-first, merging sequences that reach the same abstract state, with a stated cap. I3 exists in all three builds. I2 and I4 to I7 use ideas the original never claimed, so they are reported in a separate table as "property absent", not as bugs in it. The original's I3 failure was already known from reading the code: this is a demonstration, not a discovery.
- **Simultaneous requests.** Two server processes on one file-based SQLite database, requests released together, 200 trials per pair: accept/accept, accept/escalate, complete/add task, two decisions on one task. Allowed outcomes are listed per pair in the code before running. Any 5xx other than 503 `DATABASE_BUSY` is a failure, and 503s are counted.
- **Crash.** The process exits at each named point between writes during accept, once per point. Afterwards the database must hold the whole old state or the whole new one.
- PostgreSQL: used only if already running, otherwise "not verified".

H3: the final code shows no violation of I1 to I7 in any of these.

## E3. Receiver check (A): operating characteristics

This is arithmetic made concrete, not a finding about people. With n askable facts, b asked, miss rate p and chance g of picking the right option for a missed fact, the expected number of undetected misses is p(n - b) + p·b·g. The simulation checks that the real code matches the formula, and shows what the design can and cannot catch.

Settings: p in {0.05, 0.1, 0.2, 0.3, 0.5, 1.0}; n in {3, 6, 10}; g in {0.25 (even guess), 0.5, 0.75 (options that give themselves away), 0 (honest "not sure")}; each severity; 2,000 handoffs per setting, on the pure functions. One extra setting makes misses cluster in the same handoff (a rushed reader).

**Metrics.** Undetected misses with and without the check; share of missed facts surfaced; questions asked (mean, 95th percentile); pass rate under the real pass rule; pass rate for three cheating strategies: guess, always "not sure", and copy from the source line; the same over the 3 attempts allowed.

Reported whichever way it comes out: the share of misses that stay undetected because the fact was never asked.

---

# Amendment 1

Added 24 December 2026, 03:40 IST, **before any gate had been run on the benchmark, before the simulator existed and before any result** (see the git history). The benchmark generator was being written at that time, in a separate folder, by an agent that does not see this file. Reason: the prior-art search found `shift-handoff-kit`, a handoff app that blocks acceptance until each key point is said back or ticked, with the handoff visible. Comparing only with "no check" would flatter our design.

**E3, extra comparator: read-back or tick.** It covers all n facts. A missed fact is highlighted, and the receiver ticks it without taking it in with probability t. Expected undetected misses: p·n·t. Settings: t in {0.1, 0.25, 0.5, 0.75, 0.9}. This models the idea of that design. It is not a test of that software, and t is an assumption that we have no data for.

Setting the two formulas equal gives a break-even point t* = 1 - (b/n)(1 - g). Our check leaves fewer undetected misses only when receivers tick without attention more often than t*. We will report t* for every n and b, and say plainly where read-back is better.

**E1, benchmark interface.** Gates plug in through one function, `gate(case) -> findings`, so gates that are not ours can be scored. The original 7 rules use the same interface.

**Claim B** is reported as an engineering check, not as something new.


---

# Amendment 2

Added 25 December 2026, 01:21 IST, on the branch `receiver-check-exact`, **before any code for typed answers existed and before any result with them** (see the git history). Read while writing it: the check's code, the earlier attackers, the source of the case generator, and what the lists of the web app show. No pass rate with typed answers had been computed. Everything above stays as it was, and so do the earlier results.

**Reason.** Somebody who never opens the handoff can pass the present check. Over all the attempts allowed, the best attacker we know passes 36% of the time for stable patients, 27% for watchers and 45% for unstable ones, and 96 to 100% when the handoff holds one medicine and nothing else (`experiments/results/unread.md`, exploratory). The four fixed options give too much away.

## The new answer format

| Fact | The receiver enters | Counts as right |
|---|---|---|
| Dose | A number and a unit | The same amount after conversion between g, mg and mcg. Other units must be the same unit. Asked only if the sender wrote one number and one known unit |
| Deadline or due time | Date and time, in the time zone of the check | At most 30 minutes before or after |
| Medicine, allergy or test | The name, typed | The same name, see below |
| Person | A choice among all active staff, the same list for everyone | The same account |
| Route, frequency, severity, priority, allergy status, planned change, reaction, contingency plan | One of four options, as before | The same option. Never enough to pass on its own |

**The same name.** Capital letters, accents, spaces, hyphens and punctuation do not matter.
- Another name of the same thing counts if a fixed list in the code says so, such as frusemide for furosemide. A drug class does not count for a drug in it, nor the other way round.
- One wrong letter is allowed in names of 6 letters or more: one letter changed, missing or added, or two neighbouring letters swapped, once in the whole name. It is refused if what was typed is itself another known medicine, allergen or test. The list of known names is ours, written from general knowledge. It is not an official list.
- Every word of the name is needed, except a strength or a form such as "tablets".
- For tests, words that do not say which test it is, such as "repeat", "chase" or "result", do not matter. A test is asked by name only if one to three other words are left. Otherwise its due time is asked.
- If several facts make an answer true, such as two medicines to be started, any of them counts.

**Which questions.** The number asked stays 2, 3 or 4, and every first answer must be right (decision 33). At least two questions take an exact answer whenever the handoff has two facts that allow one. Medicines and allergies come first, because the lists show deadlines and tests before a check starts. "Who owns this task" does not count as one of the two, because a new task always belongs to its sender. After a miss the source line is shown as before. No message says that an answer was nearly right.

**Short handoffs.** A handoff is short if it has fewer than two medicines or allergies. It is first tested as described above. If any cell then misses the target, the check asks one more exact question on short handoffs: about a fact not asked yet or, if there is none, another exact field of a fact already asked, such as the dose after the name. Both numbers are reported.

## Attackers

None of them opens the handoff. They play the real check service.
1. **Random.** A random option, or a random value among those the learning cases have for that field.
2. **Commonest.** The commonest value in the learning cases for that kind, field, planned change and named medicine, whatever the question shows of these.
3. **Best so far.** The strategy "remember" of `unread.py`, adapted: it also uses prompts, confirmed answers, likely defaults and the lines shown after a miss, and otherwise the commonest value not tried yet.
4. **Restart.** Attacker 3 with the 2 free restarts, taken whenever it does not know an answer.
5. **Other ways in.** During a check, calls every address of the API and loads a second tab again. This has no rate: it finds content of the handoff, or of another handoff of the same patient, or it does not.
6. **List reader** (not in the plan, stricter than it). Attacker 4 that has also read what the app shows before the handoff is opened: severity, priority, deadline, summary and sender in the lists, and the titles, due times and owners of the tasks offered to them. For a medicine or an allergy it takes that of the learning case whose summary has the most words in common with this one. Our cases come from a fixed set of scenarios, so this attacker is stronger here than it would be on real handoffs.

**Learning cases:** 5,000 clean cases with seed 20261225. **Test cases:** seed 20261224, the same handoffs as in the earlier results. Building and trying out uses other seeds only. The two sets share the generator's scenarios, so they are not independent in the way real handoffs would be.

## Measures and target

Cells: three severities, each with realistic handoffs and with handoffs that hold one medicine and nothing else ("one fact").
- **Single check:** the first check on a handoff, from the first question to the result, without a restart. 2,000 handoffs per cell.
- **Before the first failure:** the same, with the 2 free restarts. 2,000 handoffs per cell. It differs for attackers 4 and 6 only.
- **All attempts:** until a pass, or until the app starts no further check (3 failed checks and 2 free restarts). 500 handoffs per cell. It will be higher, because a failed check shows the source lines.

**Target: the best of attackers 1 to 4 and 6 passes fewer than 1% of single checks, in every cell.** *Met* means that the upper end of the 95% Wilson interval is below 1%. If only the measured share is below 1%, the answer is *not shown*. Otherwise it is *missed*. We expect attacker 6 to miss it on handoffs with one fact, because the lists show the deadline.

**Before and after.** The same attackers, adapted to four options, play the code of commit `37ec195` on the same handoffs. The figures quoted above are for all attempts and are never set beside a figure for single checks.

## The price for a careful reader

Simulated, on the same handoffs, before and after. The reader misses each asked fact with a chance of 10%, independently. Reported: how often the first check fails.
- A missed choice question is guessed among the four options. A missed typed question is wrong. The figure without any lucky guess, which is what `unread.md` computes, stands beside it.
- A name that was not missed is misspelled with a chance of 0, 5, 10 or 20%. The main figure uses 10%. These chances are assumptions: we have no data. A misspelling is drawn from the list below and marked by the real rules. Doses, times and people that were not missed are entered as they were read.

**Misspellings.** Before the marking rules are written, somebody who has not seen them writes at least 100 realistic ways to enter a right answer (misspellings, other spellings, units), and at least 60 wrong answers that look right, such as other medicines with similar names and doses that are wrong by a factor of ten. Each is labelled by what a clinician would call it, not by the rules above. The list is committed first and then not changed. Reported: right answers refused, and wrong answers accepted.

## Changes after the results

- The marking rules may be corrected once after an attempt to break them. The refusals before and after that correction are both reported.
- After the registered run, separate agents look for further ways to pass. What they find is reported as exploratory. The check may then be changed in at most two rounds. The figures of the registered run stay, and those of each round go beside them.
- The target, the cells and the test cases do not change.
- E3, the restart experiment and the arm of E1 with the receiver check also run on this code. They are run again under new file names, and old and new are reported.

**Time per check** comes from the stored times of questions and answers. No time from an automated run is reported as if a person had taken it.

# Amendment 3

Added 25 December 2026, 07:35 IST, on the branch `receiver-check-exact`, after the results of amendment 2 (`typed`, `typed_extra`, `marking`, `e1_typed`, `e3_typed`, `restart_typed`) and **before the code changes it describes and any result with them**. Everything above stays as it was, and so do those results.

**Reason.** Three fresh reviewers read the finished code. They found faults that hurt a receiver who did read, and one hint at an answer:
1. A drug class with a remark in brackets could not be answered with its own name: "Penicillin" was wrong for "Penicillin (anaphylaxis)".
2. Common ways to write a strength left a word behind that was then required: "Fentanyl 25 micrograms/hour patch", "100 micrograms per puff", "1 in 1000", "2 L/min".
3. A strength copied without its unit was taken for another strength: "Levothyroxine 100" for "Levothyroxine 100 micrograms".
4. "Factor VII" passed for "Factor VIII", because a Roman numeral was treated as a word.
5. An option of one question, such as "Give furosemide and call the registrar", could name the medicine that a later question asks for by typing.

**What changes.** Points 1 to 4 are a **second correction of the marking rules. Amendment 2 allowed one**, so this departs from it, and the figures of the first correction stay the registered ones. Point 5 is the first of the two rounds of changes to the check that amendment 2 allows. Nothing else in the rules changes.

**What is run again,** with the same seeds, cells, attackers, target and test cases: the simulation as `typed_final` ("before" is taken from `typed`), the marking list as `marking_final`, and E1's arm with the check, E3 and the restart experiment under their present names. Old and new are reported side by side.

**Expected.** Nearly no change in any rate. The faults were found with wordings that our generated handoffs and the list of misspellings hardly hold, and the target stays missed by far. If a rate for attackers falls, it is not because these changes were meant to lower it.

# Amendment 4

Added 25 December 2026, 12:02 IST, on the branch `outside-test`, **before the conversion rules it describes are written and before any gate has run on these records**. Everything above stays as it was.

**Reason.** All our test cases come from our own generator. This is a first test on records that somebody else wrote: E4.

## Data

The synthetic nursing handover records of CSIRO and NICTA, [doi 10.4225/08/58d097ee92e95](https://doi.org/10.4225/08/58d097ee92e95), downloaded on 25 December 2026. Spoken Australian nursing handovers about invented patients, written down and labelled word by word under headings. We use the labels made by people, not the last column, which is another system's guess.
- **Set 1:** 101 records. Split by `random.Random(20261226).sample(range(101), 50)` before any record was opened: 50 for development, 51 held out.
- **Set 3 cannot be used.** The archive describes it, but does not hold it. So the final figures come from the held-out half of Set 1, not from a separate set as the plan wished. Both halves have the same authors and style.
- **Set 2 is left alone.** The archive asks people not to use it repeatedly for evaluation. We did not download it.
- The records and everything derived from them that holds their text stay outside git. The licence is CC BY-NC-ND 4.0. Only code, ids and counts are published.

**What was seen before this was written:** the development half: how many words and records each heading has, the first examples under ten headings, and one whole record. Nothing of the held-out half. In the development half, 29 of 50 records name a medicine, 11 have something about a dose (mostly "regular", "PRN" or a sliding scale), 1 has an allergy, none has a contingency plan or a severity.

## What this test cannot cover

The headings have nothing for severity or contingency plans, and next to nothing for allergies, doses, or a time for the next review. **It says nothing about the rules for those fields.** What a record does not say stays empty. We do not fill it in. The gate will therefore stop nearly every unaltered record for what is missing. That is reported on its own, and it is not counted as a right or a wrong alarm.

## Conversion

Fixed rules, no model and no reading by a person. They are written on the development half and committed before any gate runs, also on the development half. Afterwards they do not change.
- Diagnosis, status and history become the summary. Goals and appointments become tasks, with a due time only where the words name one ("today", "2pm", "tomorrow"), counted from a fixed start of the shift. Everything else about the patient becomes notes.
- A medicine becomes a medication entry only if the record says that it was started, stopped, held or changed. Our form has no place for "is on", so other medicines go into the free text on medicines, as a user of the app would have to do.
- **Nothing is dropped silently.** For each heading: how many pieces were found, how many went into a field of their own, how many into free text, and how many did not fit, with the reason.

## Planted errors

One known error each, only where a record has what the error needs:

| Error | What is done | Should be found by |
|---|---|---|
| summary gone | the summary is emptied | a rule |
| receiver is the sender | the handoff goes back to its sender | a rule |
| receiver switched off | the receiver's account is not active | a rule |
| task to the sender | a task is offered to the person who leaves | a rule |
| task due in the past | a task is due 3 hours before the start | a rule |
| task says nothing | the title of a task becomes "Follow up" | a rule |
| start and stop | a medicine of the record is entered twice, as started and as stopped | a rule |
| dose ten times too high | a dose with a number and a unit is multiplied by ten | possibly a rule |
| medicine swapped | a medicine entry gets the medicine of another record | no rule can know; the check can ask |
| other patient's summary | the summary is that of another record | no rule can know |
| task gone | a task is left out | no rule can know |

**The four versions:** no gate, the original seven rules, the present rules, and the present rules with the receiver check. As in E1, the check counts as asking about the faulty entry, not as finding the error.

## Measures

- **Main:** in the held-out half, one error is planted in 26 of the 51 records, drawn with seed 20261227. An error is found if a version gives a finding of the right kind at the right place that the unaltered record did not have. A finding on one of the other 25 records that is not about something missing is a false alarm.
- **By kind of error:** every error is planted once in every held-out record that allows it. Shares with 95% Wilson intervals. The records repeat across kinds, so the kinds are not added up.
- The same figures for the development half stand beside them and are marked as such.
- With 51 records the intervals are wide. No difference between two versions is called significant.

**Expected.** The rules for people, times and empty fields should work as on our own cases, because they do not depend on the wording. The last three kinds of error should be missed by every gate. We expect the worst news to be how little of a spoken handover fits our form.

# Amendment 5

Added 25 December 2026, 18:24 IST, on the branch `final-audit`, **before any code for it exists and before any result with it**. Everything above stays as it was, and so do the earlier results. (The brief for this work called it Amendment 4. That number was taken.)

**Reason.** The best attackers never open the handoff. They read the lists, which show the summary, the priority, the deadline and the offered tasks (`typed_final.md`, `further.md`).

## What changes

**Until a receiver has opened a handoff, no list and no part of the home page gives them its content.** They get the patient, the sender, the severity and the deadline, and what a list needs to work: ids, status, times of the record itself and the state of their checks. They do not get the summary, the priority, the reason of a return, an escalation or an override, or anything about its tasks, not even how many are offered.
- **Opened** means that the server has sent this person the content of the handoff as it is now, on its own page or in the answer to an action on it. New content, or another receiver, starts again from "not opened". The line shown after a missed question does not count as opening.
- A task that the receiver owns already is still listed, or it could be lost. Until they open the handoff it is listed without its text, type, notes and due date.
- Nothing changes for the sender, for an admin who is not the receiver, or for somebody who only owns a task. The questions of the check, the marking and the pass rule do not change.

## Attackers

The registered attackers 1 to 6 stay as they are. Attacker 6 keeps the old lists. New are:
- **6b.** Attacker 6 with the new lists: severity, deadline and sender. It copies no learning case, because it has no summary to compare.
- **7.** The stronger list reader of `experiments/receiver/further.py` (there called postL), with the old lists, with the parameters written in that file on the day of this amendment and a restart threshold of 0.6. It was exploratory. From here on it is part of the measurement.
- **7b.** Attacker 7 with the new lists.

6b and 7b see the severity and use it as well as they can. Attackers 6 and 7 now stand for the app before this change.

## Measures

- Test cases, learning cases, cells and the target of amendment 2 stay: seed 20261224, seed 20261225, three severities each with typical handoffs and with one fact, and fewer than 1% of single checks. Attacker 7 learns from the first 1,500 of the 5,000 learning cases, because it goes through all of them for every question.
- **Single check:** 2,000 handoffs per cell for every attacker. **All attempts:** 500 per cell, as before, also for 6b, but not for 7 and 7b.
- **Before and after** are played on the same final code and the same handoffs: the best of 1 to 4, 6 and 7 against the best of 1 to 4, 6b and 7b. The rates of `typed_final` stay as published.
- It runs once, on the final code of the audit, under the name `unopened`.

**What was known when this was written.** With the summary alone taken out, on other seeds, attacker 6 passed 39 of 300 handoffs with one fact and attacker 7 passed 42 (`further.md`). No figure with the tasks taken out as well had been computed.

**Expected.** A large fall on typical handoffs, because the test titles gave most of what was left. On handoffs with one fact a smaller fall, to somewhere near one in eight. **The target will most likely still be missed,** because the lists still show the deadline and the check asks for it.

**What this cannot do.** It only stops somebody who never opens the handoff. Whoever opens it and does not read it has everything back in the lists, and nothing here measures that.

## Addition to amendment 5

Added 25 December 2026, 18:52 IST, **before any run on the registered seeds**, after a trial on development seeds (777 and 778, 60 handoffs per cell).

**6b and 7b are told the priority that goes with the severity in the test handoffs:** Low for stable, High for watcher and unstable patients. The amendment gives them the severity "as well as they can use it". Taken from the learning cases, the commonest priority of an unstable patient is Critical, but the test handoffs always have High. So the two could never answer the question about the priority, and passed 0 of 60 handoffs of unstable patients with one fact. That came from our test handoffs and not from the app, and it made the app look better. Told the priority, they passed 6 and 8 of the same 60, as with the other severities.

A real attacker does not know the priority for certain. This makes 6b and 7b a little stronger than they should be, and never weaker. Nothing else changes.

# Amendment 6

Added 25 December 2026, 20:40 IST, on the branch `final-audit`, after the audit (`audit/FINDINGS.md`) and **before any of the code it describes and before any result with it**. Everything above stays as it was, and so do the earlier results. `unopened` (Amendment 5) has not been run on the registered seeds yet.

**Reason.** The audit found wrong answers that the marking accepts, an attacker weaker than Amendment 5 says, two answers of the API that say something about the hidden handoff, and an analysis of the study that takes damaged files.

## The marking

This is a **third correction of the marking rules. Amendment 2 allowed one**, and the registered figures stay those of the first. The rules accepted 0 of the 136 wrong answers on our list, but the list held no case like these. **All points make the marking stricter. None makes a refused answer right.**

A strength or a route beside a medicine's name may still be left out. A **different** one is now wrong:
1. **Strength.** A decimal number is one number: "digoxin 125 mg" is wrong for "Digoxin 0.125". The unit counts: 5000 mg is not 5000 units. So does the volume or time it is per, if both name one: 10 mg/ml is not 10 mg/5 ml.
2. **Normal saline is sodium chloride 0.9%,** and wrong for 3% or 0.45%.
3. **"X (with Y)" is a combination** if Y is a medicine we know. X alone is wrong.
4. **Route.** "IV vancomycin" is wrong for "Oral vancomycin". "PO" and "oral" are the same.
5. **The letter A belongs to the name** in "Vitamin A", "Hepatitis A", "Influenza A" and "Group A".
6. **Names one letter apart** join the list of names that are never a slip of each other: ureteroscopy and urethroscopy, urethrogram and ureterogram, myelogram and pyelogram, ileum and ilium, peroneal and perineal, lactate and lactase, mustard and custard, sulfite and sulfide. The list stays incomplete.

What the check can ask by name does not change. That and "nothing is newly accepted" are tested on every pair of names, misspellings and cases we have.

## Attacker 7c

Amendment 5 says that 6b and 7b use what the new lists show "as well as they can". That is not so: 7b gives a learning case the same weight whether or not its deadline is near the one shown. **7c** is 7b, but the logarithm of a case's weight falls by 4 for every 120 minutes between the two deadlines, by 16 at most. Everything else is the same. **"After" is now the best of 1 to 4, 6b, 7b and 7c**, which can only make the change of Amendment 5 look worse.

What was known when this was written, all on development seeds and typical handoffs, single checks passed:

| Seed | Handoffs | 7b | Deadline weight 1 | 2 | 4 | 8 | 16 |
|---|---|---|---|---|---|---|---|
| 4712 | 600 | 55 | 88 | 87 | - | - | - |
| 4713 | 1,200 | 109 | 144 | 154 | 175 | - | - |
| 4714 | 900 | 121 | - | - | 149 | 144 | 138 |

Weight 4 was chosen from this. Weighing the severity as well did not help (seed 4712: 56 and 45 of 600 alone, 80 and 50 with the deadline).

## Two answers during a check

1. While a check hides a handoff, accepting it by override pays no attention to `expected_version`. Until now a wrong one was refused with the present version, which counts the tasks and edits.
2. While a check hides handoffs, `GET /me/tasks` has the same reduced entry for **every** one of them. Until now one was there only if a task was offered or owned in it.

Neither changes a question, the marking or the pass rule.

## What is run

Same seeds, cells and test cases. The files of before stay.
- `unopened` once, on the final code, with 7c.
- `marking_audit`: the list of Amendment 2, unchanged. `blind_audit`: 195 answers that an auditor wrote and labelled before reading the rules or our list (`audit/repro/blind_cases.json`). The rules of before accepted 0 of its 61 wrong names, 0 of 29 wrong doses and 5 of 18 wrong times (three within the 30 minutes we allow, two at an hour that the clock skips).
- `e1_audit` (E1's arm with the check), `e3_audit` and `restart_audit`, because `app/domain/` changes.
- `races_audit`: simultaneous requests and crashes on the final code. The published run was made on 89e0401, when requests were handled one after another. Since c926bff they run in threads.

The gate and `app/domain/custody.py` do not change, so E1's other arms, the state search and E4 are not run again.

**Expected.** Nearly no change in any rate of E1, E3 and the restart experiment: of the 54 medicine names in our made-up handoffs three hold a strength, two a bracket and none a route. The target stays missed.

## The study's analysis (`docs/STUDY_MODE.md`)

Nobody has taken part yet. Changed before any data exists:
- Files that contradict each other, or lines that are missing or stand twice, are refused.
- An export carries a record of what was written. A report on files without that record, or on files that were changed since, says in its title that it is **not study data**.
- With fewer than 24 people the report gives the interval but no sentence about whether it excludes 0. In 200 draws without any difference, it did so in 46% with 2 people, 18% with 5 and 14% with 12.

## Two corrections to Amendment 4

- It calls the CSIRO and NICTA records "spoken (...) and written down". The archive's own description says that the texts were written first and spoken afterwards. We use the written ones.
- "Nothing is dropped silently" holds for labelled words only. Words without a label (1,539 of 3,991 in the development half) are not converted and are in no count.

---

# Amendment 7

Added 25 December 2026, 23:54 IST, on the branch `final-audit`, after fresh reviewers had read the changes of Amendment 6 and **before any of the code it describes and before any result with it**. Everything above stays as it was. None of the runs that Amendment 6 lists has been made yet, so they are made once, with the rules below.

**Reason.** Amendment 6 says of the marking that "nothing is newly accepted" and "what the check can ask by name does not change". Both were false for names that our comparison did not hold. It also refused some right answers, even the exact copy of what the sender wrote. This is the **fourth** correction of the marking rules.

## The marking

1. **Normal saline.** The rule of Amendment 6 is only about a name that is normal saline. "Half-normal saline 0.45%" and "Normal saline + 5% dextrose" match themselves again. "Normal-saline" counts as normal saline.
2. **"X (with Y)" is a combination only if the whole bracket names medicines we know.** "Omeprazole (with aspirin cover)" is omeprazole with a remark. "(plus codeine)" matches its own copy, and the word "plus" may be left out there. Whether such a name is asked depends on the name without the bracket, as before Amendment 6.
3. **The letter A** also counts after another letter and in brackets: "Influenza B and A", "Hepatitis (A)". The same after "Hep", "Vit", "Strep", "Streptococcus", "Immunoglobulin", "Inhibin", "PAPP", "Haemophilia" and "Hemophilia".
4. **A name of one letter is never a slip.** "Influenza swab" was accepted for "Influenza B swab", and "hepatitis swab" for "Hepatitis B swab", because "swab" ends in a b. This is as old as Amendment 2.
5. **A strength that begins with a point** is read as one: "digoxin 125 mg" is wrong for "Digoxin .125 mg", and "digoxin .125 mg" right for "Digoxin 0.125 mg".
6. **A misspelt route is a route:** "intravenus vancomycin" is wrong for "Oral vancomycin".
7. A name that is known only because it is one letter from another ("sulfite") does not count alone when it stands in a bracket. "Botulinum toxin type A" has four words and is not asked, as before Amendment 6.

Against the rules of before Amendment 6, this is newly **right**: a strength with a decimal point named in part ("perindopril 1.25 mg" for "Perindopril 5/1.25", as "30 mg" always was for "30/500"), the second half of point 5, and a "plus" in a bracket read as "with" ("co-codamol" for "Paracetamol (plus codeine)"). Nothing else, and the names asked are the same, on every pair of names we have and those of the reviewers (`audit/repro/stricter.py`). That is a test on examples and no proof.

## The study's analysis

Nobody has taken part yet. Amendment 6 says that missing lines are refused, but only those of a recall page were. Now also refused:
- a person without the full plan: two handoffs and two recall pages for each condition, the same ones, and nothing of a deleted person
- a finished person with an unfinished step or without ratings
- a scorer's sheet in which an answer or a question is not the one of `answers.csv` with that number
- a damaged `export.json`

"The study's own database" is the file `study-data/study.db` of this copy of the project. Until now any file called `study.db` passed as it.

## What is run

The list of Amendment 6, once, on the final code. `unopened.py --keep` now also names the learning cases in its kept files, so that a folder of other learning cases is never reused. **Expected:** as in Amendment 6, nearly no change, and the target stays missed.

## Addition to amendment 7

26 December 2026, 00:24 IST. Another reviewer read the code written for the points above before it was committed. **Still before any run of the list above.** Changed or added:
- **Point 1.** Where both sides say normal saline, a percentage that the sender did not write, other than 0.9, is wrong: "normal saline 3%" for "Normal saline". "1/2 normal saline" is half-normal saline.
- **Point 2.** The bracket is a combination if **one of the things it lists** is a medicine we know, not only if all of them are: "(with codeine and caffeine)". "(with aspirin cover)" lists one thing, and that is not a medicine. "Caffeine", "clavulanate", "potassium clavulanate", "sulbactam" and "tazobactam sodium" join the list of known medicines. A second bracket with another medicine does not count alone: "warfarin" for "Aspirin (with clopidogrel) (warfarin)".
- **Point 4** is narrower. An answer is refused if it is the name without its one letter. "Abdominl xray" for "Abdominal X-ray" has that letter, and one slip, so it stays right.
- **Point 5.** A point begins a number only after a space or a bracket: "inj.10 mg" is 10 mg.
- **New: the decimal comma.** "Digoxin 0,125 mg" accepted "digoxin 125 mg", and "Warfarin 1,5 mg" accepted "warfarin 15 mg". This is as old as Amendment 2. A comma now separates thousands only where it can ("5,000", "12,00,000"), and is a decimal point otherwise. So "0.125 mg" and "0,125 mg" are the same, and "heparin 5,000" is newly right for "Heparin 5000 units".

The study's analysis also refuses a file without one of its columns and a cell that should be a number and is not.

## Second addition to amendment 7

26 December 2026, 03:00 IST. **The runs of the list above have been made** (commit a6958cb, results in 324c4e1) before a last reviewer read the code of the first addition. That code still accepted wrong strengths, so the marking changes a fifth time, and all runs that depend on it are made again. The first ones stay in git, and any difference is reported in `experiments/DEVIATIONS.md`.
- **The leading point, corrected.** The first addition says "only after a space or a bracket". That is too narrow: "haloperidol 5 mg" was right for "Haloperidol:.5 mg", and "warfarin-.5 mg" for "Warfarin 5 mg". A point now begins a number unless a letter or a digit stands directly before it. "inj.10 mg" stays 10 mg.
- **Normal saline.** Every part of normal saline is another strength, however it is written: "1/2-normal", "half-strength normal", "1/5 normal", "3/4 normal". A typed "normal saline" is wrong for each of them, and each of them is wrong for "Normal saline".
- **"(with ...)"** is a combination only if the **first** thing the bracket lists is a medicine we know. "Clarithromycin (with caution with warfarin)" and "Aspirin (with food, not with ibuprofen)" are remarks again.
- **A name without its one letter** is wrong with a slip as well: "influenza swaa" for "Influenza A swab".

**What is run again:** `unopened`, `marking_audit`, `blind_audit`, `e1_audit`, `e3_audit` and `restart_audit`, with the same seeds and cells, once, after another review of this code. `races_audit` does not mark names and is not run again. **Expected:** no figure changes, because none of our made-up handoffs or listed answers holds such a name.

## Third addition to amendment 7

26 December 2026, 03:20 IST. The review that the second addition asks for has been made, before any run. It found wrong strengths and half combinations again, some of them caused by the second addition itself: "Morphine 0.1 mg" for "Morphine (MST).10 mg", "lidocaine" for "Lidocaine (with 1:200,000 adrenaline)". Each of our rules read one more odd spelling, and each review found the next. So we stop reading odd spellings.

**Withdrawn** from the earlier additions: the rules for a leading point, for a decimal comma, for the parts of normal saline, and for the first thing that a "(with ...)" lists.

**New: one gate for the names of medicines and allergens.** A text that does not pass it is not marked. If the sender wrote it, the check does not ask for that name by typing, and offers four names instead, as for any name that cannot be typed. If the receiver typed it, the answer is wrong. Text passes only if:
- **every number is plain:** the digits 0 to 9, at most seven, with commas only between groups of thousands and a point only between two digits, and no zero in front of another digit. Before it stands a space, a bracket, a colon, an equals sign, a plus, a hyphen or a slash. Two numbers with nothing but a space, a point or a comma between them do not pass, nor does a fraction of single digits ("1/2"), nor a strength that is glued to the name ("Digoxin0.5 mg"). Numbers inside a word, such as "B12", are part of the name.
- **salt solutions are plain:** beside "normal saline" stand only 0.9% and volumes. Beside any name of sodium chloride there is no word such as "half", "quarter", "strength" or "hypertonic".
- **a "(with ...)", "(and ...)" or "(plus ...)" is certain:** it holds only medicines that we know, and is a combination, or only words from a short list such as "food" or "caution", and is a remark.

**What this costs, said beforehand:** fewer names are asked by typing, and some right answers in an odd spelling are refused ("digoxin .125 mg" for "Digoxin 0.125 mg"). The aim is that no change accepts more, apart from names that amendment 7 or its additions had wrongly refused. The comparison script `audit/repro/stricter.py` demanded that the same names are asked as before. It now reports which are no longer asked, and still fails if a wrong answer is newly accepted.

**If another review finds a text that passes the gate and is marked wrongly as right,** the gate is made narrower. No reading is added.

**What is run again** stays as in the second addition: once, after that review. **Expected:** no name that our generators, demo data or lists hold is lost to the gate, so no figure changes. Old and new figures are reported either way.
