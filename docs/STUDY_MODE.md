# Study mode

How `python main.py --study` runs the plan in [PILOT_STUDY.md](PILOT_STUDY.md). **Nobody has taken part yet, and there are no results.** Do not recruit anyone before the college has answered in writing.

## One session
Two people: the participant, and a facilitator who sits beside them. One computer, one participant at a time.
1. The facilitator opens `/study`, enters the participant number from the list, ticks that the consent form is signed, and may choose a year of study. No name is asked for or stored anywhere.
2. The app leads through the steps. Nobody can go back. Reloading the page continues at the same step.

| Step | What happens |
|---|---|
| Practice | One handoff with the receiver check. Not scored |
| Four cases (six with three conditions) | Read the handoff, then accept it in the way the list says |
| Break | Five minutes of number puzzles. The answers are not stored. The button to go on appears when the time is up |
| Recall | Eight short questions for each case, in the order the cases were seen. Free text. Nothing of the handoffs can be opened |
| Ratings | How demanding was the check, how annoying, would you use it: 1 to 7 each |
| End | "Thank you", and that each case held one slip by the sender on purpose. The facilitator starts the next session |

## Conditions
- **N:** read, then "Accept".
- **C:** read, then pass the real receiver check, then "Accept". The check is the one of the app, with its limits, its restarts and its emergency override.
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
- **asked facts: which key facts the check asks about. For N and R the check is built in the same way but not shown,** so that the same split exists in every condition
- answers of the recall test, with their times, and the three ratings

A session can be stopped at any time ("Stop the session"). What was recorded stays, marked as stopped, unless the participant wants it deleted: `python -m app.study delete --participant 7`.

## Export and scoring
`python -m app.study export --out <folder>` writes
- `participants.csv`, `steps.csv`, `ratings.csv`,
- `answers.csv`: participant, case, question, answer, asked or not, condition,
- `score_a.csv` and `score_b.csv`: one line per answer in random order with a random id, the question, the answer, the right answer by the record and the one that was sent, and two empty columns, `right_by_record` and `right_by_sent` (0 or 1). No participant and no condition, so the two people who score do not know them.

## Analysis
`python -m app.study analyse --data <folder> --out <folder>` writes `analysis.md` and `analysis.json`. Fixed before any data exists:
- An answer counts as right if both scorers say so. The same with "either says so" stands beside it. Their agreement in percent and Cohen's kappa come first.
- Per person: share of key facts recalled with C minus the share with N (and with R), for all facts, for asked facts and for unasked facts, each by the record and by what was sent.
- The mean of these differences and a 95% bootstrap interval over people (10,000 resamples, fixed seed). Every person is listed. No significance test.
- The same for the time from opening to accepting.
- Everybody who started is listed, with those who stopped and why. Nobody is dropped silently.
- With fewer than 24 people the report calls itself a feasibility study in its first line.

## How many people
If the gain differs between people with a standard deviation of about 25 points, about 24 people are needed to detect a gain of 15 points (80% power, 5% significance, paired comparison). Both numbers are assumptions. With 12 to 20 people this is a feasibility study: it tests whether the session works and how much people differ.

## Limits of the mode
- It works only on this computer (loopback address), not together with `--demo`, and only with a database that study mode made.
- A participant's account can open nothing but the study.
- It records what people answer, not whether they understood.
