# Study mode

How `python main.py --study` runs the plan in [PILOT_STUDY.md](PILOT_STUDY.md). **Nobody has taken part yet, and there are no results.** Do not recruit anyone before the college has answered in writing.

## One session
Two people: the participant, and a facilitator who sits beside them. One computer, one participant at a time.
1. The facilitator opens `/study`, enters the participant number from the list, ticks that the [consent form](CONSENT_FORM.md) is signed, and may choose a year of study. No name is asked for or stored anywhere. The page links to the form to print.
2. The app leads through the steps. Nobody can go back. Reloading the page continues at the same step.

| Step | What happens |
|---|---|
| Practice | One handoff with the receiver check. Not scored |
| Four cases (six with three conditions) | Read the handoff, then accept it in the way the list says |
| Break | Five minutes of number puzzles. The answers are not stored. The button to go on appears when the time is up |
| Recall | Eight short questions for each case, in the order the cases were seen. Free text. Nothing of the handoffs can be opened |
| Ratings | How demanding was the check, how annoying, would you use it: 1 to 7 each |
| End | "Thank you", and that each case held one slip by the sender on purpose. The facilitator closes the session, and the next one can start |

Before each handoff a page says what to do with it. The clock of a handoff starts when it is opened and stops at "Accept". Reading it again after a missed question counts as part of it. The tasks need no answers of their own here: "Accept" takes them all, in every condition.

## Conditions
- **N:** read, then "Accept".
- **C:** read, then pass the real receiver check, then "Accept". The check is the one of the app, with its limits, its restarts and its emergency override. After passing, only "Accept" is shown and not the handoff again, or C alone would get one more look at it.
- **R** (only with `--conditions 3`): read, then say it back aloud with the handoff in view. The facilitator ticks "Said back", then "Accept".

The list `study/assignment-2.csv` (and `-3`) says for each participant number which case comes when, with which condition. It is made once by `python -m app.study assign` with seed 20261228 and committed. With two conditions the order is N C C N or C N N C, half each, and every case is used equally often with each condition within a block of four people. Each condition gets one stable and one unstable patient. Numbers that are not on the list are refused, and so is a number that was used.

## Cases
`study/cases.json`: one practice case and six scored ones, all invented, half stable and half unstable, of similar length. The first four are used with two conditions. Each scored case has
- the **patient record**: eight key facts, each with a question and the right answer,
- the **handoff** as the sender wrote it, which passes the readiness gate,
- for each key fact where it stands in the handoff (kind and field), so that asked and unasked facts can be told apart.

**In each scored case one key fact is wrong in the handoff:** the sender made a slip that the gate does not find. So "right by the record" and "right by what was sent" differ, and the study can show whether a check only teaches what was sent. Tests check that the other seven agree.

The consent form says before the start that a handoff can contain a mistake, as real ones do, and that the participant is told at the end which ones did.

## What is stored
In a database of its own (`study-data/study.db`, not in git), in tables that only study mode makes:
- participant: number, number of conditions, year of study, when consent was ticked, started, finished or stopped
- step: case, condition, when the handoff was opened and accepted, first answers missed, checks failed, restarts, whether the override was used and its reason
- **asked facts: the key facts that are answers to the planned questions of the first check. For N and R the check is built in the same way but not shown,** so that the same split exists in every condition. A follow-up question or a second check can only happen in C, so what they ask does not count as asked. A wider list, "came up", holds every key fact whose entry any question was about
- answers of the recall test, with their times, and the three ratings

A session can be stopped at any time ("Stop the session"). What was recorded stays, marked as stopped, unless the participant wants it deleted: `python -m app.study delete --participant 7`. That removes the answers, times, ratings, handoffs, checks and audit rows of this person. The number stays in the list as used and deleted. Folders that were exported before still hold the person: delete them and export again.

**A try-out** gets a database of its own, so that it never mixes with the study: set `DATABASE_URL=sqlite:///study-data/tryout.db` before `python main.py --study`, and delete that file afterwards.

## Export and scoring
`python -m app.study export --out <folder>` writes
- `participants.csv`, `steps.csv`, `ratings.csv`. Times are seconds since consent, and no file holds a date: a diary could otherwise tell who a number is,
- `answers.csv`: participant, case, question, answer, asked or not, came up or not, slip or not, condition,
- `score_a.csv` and `score_b.csv`: one line per answer in random order with a random id, the question, the answer, the right answer by the record and the one that was sent, and two empty columns, `right_by_record` and `right_by_sent` (0 or 1). No participant and no condition, so the two people who score do not know them. An empty answer counts as wrong and is not in the sheets. The texts stand in quotation marks, so that a spreadsheet does not turn them into numbers or formulas.

- `export.json`: whether the data came from `study-data/study.db` or another file, and a checksum of the first four files. The sheets are not in it, because they are there to be filled in.

The export refuses if the cases or the assignment list have changed since the study was started. The folder has to be new: an export never writes over a sheet that may be scored already. Each scorer gets one sheet, not the folder, and `answers.csv` last, when both have finished.

**Rules for scoring**, the same for both:
- 1 is right and 0 is wrong. Every line needs a mark in `right_by_record`. `right_by_sent` may stay empty where both right answers are the same; where they differ, both need a mark, because an answer can be right by one of them only.
- Spelling and capital letters do not matter if it is clear which word is meant. Another name of the same medicine or illness counts.
- A dose needs the right number. The unit may be left out, but a wrong unit is wrong.
- A time needs the right hour and minute. "7" is right for 07:00. The day does not count.
- A reason or a sign needs its main point: "creatinine went up" is right for "Rising creatinine". Where the right answer holds a limit, the number has to be there.
- Of two answers in one line, one of them wrong, the line is wrong.
- Do not talk about lines before both sheets are finished.

## Analysis
`python -m app.study analyse --data <folder> --out <folder>` writes `analysis.md` and `analysis.json`. Fixed before any data exists:
- An answer counts as right if both scorers say so. The same with "either says so" stands beside it. Their agreement in percent and Cohen's kappa come first. A sheet with an open line is refused.
- Per person: share of key facts recalled with C minus the share with N (and with R), for all facts, for asked facts and for unasked facts, each by the record and by what was sent. One more line takes only the unasked facts that never came up.
- Recall counts for everybody who saved all pages of the recall test, and time for everybody who accepted all handoffs. Half a session would compare different cases. Handoffs accepted by override count like the others.
- The mean of these differences and a 95% bootstrap interval over people (10,000 resamples, fixed seed). Every person is listed. No significance test.
- The same for the time from opening to accepting.
- How often the slips were recalled as the record says and as they were sent, the misses, failed checks, restarts and overrides, and the ratings.
- Everybody who started is listed, with those who stopped and why. Nobody is dropped silently.
- With fewer than 24 people the report calls itself a feasibility study in its first line. It gives each interval but does not say whether it leaves out 0: with 5 people and no difference at all, 18% of such intervals do (200 draws, `audit/repro/study_files.py`).
- Files that contradict each other are refused: a line that is missing or stands twice, a person who is not in the list or without the whole plan (two handoffs and their two recall pages for each condition), somebody who finished with an open step or without ratings, a recall page without its eight answers, a cell that is not 0 or 1 or no number where one belongs, a missing column, a sheet that is not saved as UTF-8 or whose questions or answers are not those of `answers.csv`, a damaged `export.json`.
- **Only an unchanged export of `study-data/study.db` is called the study.** For anything else, such as a try-out, made-up files or files that were changed afterwards, the title begins with "NOT STUDY DATA" and the next line says why. This tells mistakes apart; it cannot stop somebody who forges the files on purpose.

## How many people
If the gain differs between people with a standard deviation of about 25 points, about 24 people are needed to detect a gain of 15 points (80% power, 5% significance, paired comparison). Both numbers are assumptions. With 12 to 20 people this is a feasibility study: it tests whether the session works and how much people differ.

## Limits of the mode
- It works only on this computer (loopback address), not together with `--demo`, and only with a database that study mode made.
- There is no sign-in, and no address of the app but the study answers. Whoever sits at the computer can go on with the open session, so the facilitator stays beside it.
- The check asks about few of the eight key facts: 2 in a stable case and 3 or 4 in an unstable one, in 300 checks built for each case. The share of asked facts of one person rests on 5 or 6 facts per condition and moves in large steps.
- The five minutes of the break are the server's. No option makes them shorter.
- It records what people answer, not whether they understood.
