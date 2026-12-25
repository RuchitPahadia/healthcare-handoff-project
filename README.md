# Healthcare Handoff: receiver-verified acceptance

> **Research prototype. Synthetic data only. Not for clinical use.**

When one clinician hands a patient to another, most software checks what the **sender** wrote. This prototype also checks what the **receiver** took in: before responsibility moves, the handoff is hidden and the receiver answers a few short questions about it, starting with the riskier kinds of fact: allergies, medication changes, "if X, do Y" plans and pending tests.

## The one new idea

We found no prior clinical handoff system that combines all of this: normal acceptance needs a passed check, the handoff is hidden during it, a miss cannot be ticked away, and fixed rules compute the questions and the answer key from the handoff's structured fields. Close work exists, some of it only weeks old: see [docs/NOVELTY.md](docs/NOVELTY.md) for what is and is not new.

Two ways around the check exist on purpose: an emergency override and a reassignment by an admin. Both are recorded.

How it works:

1. The sender fills in structured fields: severity, allergies, medication changes, "if X, do Y" plans, and tasks with deadlines. A readiness gate blocks the gaps it has a rule for, such as a missing dose or an unset allergy status, and warns about others. It misses faults it has no rule for (see Results).
2. The receiver reads it, then accepts, declines or queries **each task**. Nobody becomes a task's owner without agreeing to it, apart from an audited reassignment by an admin.
3. The handoff is hidden, and so is every other handoff of the same patient. The receiver gets 2 questions for a stable patient, 3 for a watcher, 4 for an unstable patient or a critical-priority handoff, and one more, where another can be built, if it has fewer than two medicines or allergies. At least two are answered by typing a name, a dose or a date and time whenever two facts allow it; the rest offer four options.
4. A wrong answer shows the exact source line and then, where another can be built, a different question on the same fact. That follow-up teaches but does not count. Passing needs every first answer right. After three failed checks the receiver must return the handoff or use the override.
5. Passing lets them accept. The emergency override is always there: it needs a reason, is recorded, and is shown to the sender.
6. The receiver can ask the sender about the handoff, or about one line of it. This never blocks accepting. The sender sees open questions on the home page, and how long each finished check took.
7. At the end of a shift a nurse can hand over up to 60 patients of their ward to one colleague, sickest first. Each patient still has their own handoff, check and acceptance: there is no "accept all". An admin puts people and patients into wards. Without a ward, a nurse or intern can create no patient, handoff or shift handover; in a handoff they take part in they can still add tasks and questions. This is for convenience and is not a new idea.

Questions come from fixed rules, never from a language model, so an answer key cannot be made up.

## What it looks like

| Home: what needs you now | Handoff: read, decide, take the check | Check: the handoff is hidden |
|---|---|---|
| ![Home page of a receiver](docs/design/after/home-receiver-1366.jpg) | ![A handoff waiting for its receiver](docs/design/after/handoff-receiver-1366.jpg) | ![One question of the receiver check](docs/design/after/check-1366.jpg) |

All pages, on a laptop and a phone, are in [docs/design/after](docs/design/after); the earlier design is in [docs/design/before](docs/design/before). All people and patients in them are made up.

## Run it

You need Python 3.11, [uv](https://docs.astral.sh/uv/), Node 20.19 or 22.12 (or newer), and git. One command starts everything:

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv -r requirements.txt
.venv/Scripts/python main.py --demo        # Windows
.venv/bin/python main.py --demo            # macOS, Linux
```

Then open http://127.0.0.1:8000. `main.py` sets up the database, builds the web app the first time (this needs npm), and serves the site and the API on one port. `--demo` adds synthetic patients, prints the demo logins once, and puts a button for each demo person on the login page. The buttons need no password, so they exist only when the app was started with `--demo` for this computer alone. Without `--demo`, activate the environment and create the first admin with `python -m app.seed admin --email you@example.org`.

If you update from an earlier version, delete `.venv` and create it again as above: a leftover of the old packages stops the tests. The first start also upgrades the database, and older versions of the app cannot open it afterwards, so copy the file first if you may want to go back.

Settings are listed in `.env.example`. Never use a secret that has been published anywhere, including in this repository's history.

## Architecture

```mermaid
flowchart LR
  W[Web app<br/>React, web/] -->|/api| M[main.py<br/>one process, one port]
  M --> A[API routes<br/>app/api]
  A --> S[Services<br/>app/services<br/>one transaction per request]
  S --> G[Readiness gate<br/>app/domain/gate.py]
  S --> C[Custody rules<br/>app/domain/custody.py]
  S --> R[Receiver check<br/>app/domain/receiver_check.py]
  S --> D[(SQLite or PostgreSQL<br/>migrations/)]
  X[experiments/] -.-> G
  X -.-> C
  X -.-> R
```

The three rule files are pure functions with no database or clock. The API and the experiments call the same code, so most experiments test what actually runs. The exceptions are listed in [experiments/DEVIATIONS.md](experiments/DEVIATIONS.md).

## Results

Everything here is simulated, on synthetic handoffs. Square brackets are 95% intervals. The tables: [experiments/results/RESULTS.md](experiments/results/RESULTS.md). Three files are not in it, or only in part: attacks found after the registered run ([further.md](experiments/results/further.md)), and two experiments as they were before answers were typed ([e3.md](experiments/results/e3.md), [restart.md](experiments/results/restart.md)).

### 1. Does the gate catch planted faults?

1,200 handoffs with one planted fault each, and 600 clean ones. The faults were written by a different agent from the one that wrote the gate, and the gate was frozen before it was first run on them. The same person planned both the fault types and the gate, so this is not full independence.

That first test showed one rule, about tasks due after the follow-up date, warning about 439 of 600 clean handoffs. We dropped it and tested the changed gate on 1,800 **new** cases, with the expected result written down first. This is a fresh sample, not an independent test: the generator and its kinds of fault are the same.

| | Original 7 rules, first test | Our first gate, first test | Original 7 rules, new cases | **Gate the app uses now, new cases** |
|---|---|---|---|---|
| Faults caught | 45 of 1,200 (3.7%) | 282 of 1,200 (23.5%) [21.2, 26.0] | 46 of 1,200 (3.8%) | **229 of 1,200 (19.1%)** [17.0, 21.4] |
| of these, by a hard block | 45 | 185 | 46 | 185 |
| Faults that no rule was written for | 0 of 761 | 50 of 761 | 0 of 761 | 4 of 761 |
| Clean handoffs wrongly blocked | 0 of 600 | 0 of 600 | 0 of 600 | 0 of 600 |
| Clean handoffs with a needless warning | 600 of 600 | 538 of 600 (89.7%) | 600 of 600 | **220 of 600 (36.7%)** |

- Our gate catches more than the original, but **still misses about four faults in five**. On the new cases it does best on missing facts (94 of 200) and worst on unclear instructions (3 of 200).
- **Some of the first gate's catches were luck.** On the first test, 25 of its 282 were warnings it gives on the same handoff without the fault. All 25 are among the 50 "that no rule was written for". The present gate has none of these.
- **All 600 needless warnings of the original rules are one reminder,** "items are still open". Without it they would have none, so on needless warnings that comparison flatters our gate.
- **Dropping the rule had a price.** On the same new cases our first gate caught 281 faults and the present one 229, all of the difference in impossible deadlines.
- **It met one of our two targets and failed the other.** It caught more than the original rules. But we had also aimed for fewer wrong blocks than the original, which was a tie at zero, and for needless warnings on under 10% of clean handoffs, which it missed by far. The present gate comes closer to that second aim and still misses it.
- Adding the receiver check changes none of these numbers: it cannot ask about something that was never written down.

### 2. Do simultaneous requests, crashes or odd sequences of actions break the handover rules?

| Test | Original code | **Our app** |
|---|---|---|
| Accept twice at once: both succeed | 184 of 200 | **0 of 200** |
| Accept while someone escalates: escalation lost | 189 of 200 | **0 of 200** |
| Complete while someone adds a task: closed with open work | 200 of 200 | **0 of 200** |
| Two decisions on one task at once: wrong result | no such feature | **0 of 200** |
| Crash between two writes during accept: half-saved record | 9 of 12 points | **0 of 9 points** |

- We also searched every state the rules can reach with four users and up to two tasks, treating equivalent states as one: 986,880 states, and no broken rule. With three tasks the search ran out of time.
- A similar search through the real API showed that the original code could close a handoff with open work, or reopen a closed one. In our app it found nothing, but it **stopped at its time limit**, so that is not proof.
- All of this ran on SQLite on one laptop. The table is from 26 December. Since then only the marking of typed answers, two database upgrades and the study's analysis changed. An earlier run on 24 December, when the app still handled requests one after the other, gave the same zeros. Both searches ran that day, at commit 89e0401. Since then the app got wards, shift handover, questions to the sender and typed answers. The rules of who is responsible (`app/domain/custody.py`) are the same.

### 3. What does the receiver check do?

- **It surfaces only some of what was missed.** Take a handoff of 10 facts for an unstable patient, and a receiver who misses each fact with a chance of 20% and guesses an option right one time in four. Without a check, 2.0 missed facts go unnoticed on average; with our 4 questions, 1.3, if every correction it shows is taken in. (It was 1.4 when all four questions had options.)
- **A plain read-back can do better.** In the same setting, a receiver who must go through all 10 points, but ticks one in four of the missed ones unread, is left with 0.5.
- **It can still be passed without opening the handoff.** We had aimed for the best attacker who never opens it to pass fewer than 1% of single checks. **That target was missed everywhere.** Two changes made it harder: since 25 December at least two answers must be typed whenever two facts allow it (a name, a dose, or a date and time), and the lists hide the summary, the priority and the tasks until the handoff is opened. Simulated, 2,000 handoffs per row, the first check on each:

| Handoff | Patient | Four options | Typed answers, old lists | **Typed answers, present lists** |
|---|---|---|---|---|
| Typical | Stable | 97.6% | 68.2% | **17.5%** [15.9, 19.2] |
| Typical | Watcher | 96.2% | 63.2% | **12.7%** [11.3, 14.2] |
| Typical | Unstable | 94.1% | 60.6% | **11.6%** [10.2, 13.0] |
| Only one fact | Stable | 98.9% | 54.2% | **13.0%** [11.5, 14.5] |
| Only one fact | Watcher | 98.7% | 54.2% | **13.0%** [11.5, 14.5] |
| Only one fact | Unstable | 99.1% | 54.2% | **13.0%** [11.5, 14.5] |

- **Each figure is the best attack that we know, not an upper limit.** The last two columns include stronger attackers that we built after the first registered run; without them the middle column was 57.3, 53.5 and 49.4% for typical handoffs and 48.4% for one fact ([that run](experiments/results/typed_final.md), [this one](experiments/results/unopened.md)). The stronger ones were not tried on the four options.
- **Opening it without reading it is enough to get the lists back.** Whoever opens the page once and closes it sees the summary in the lists again, as in the middle column. In our made-up cases the summary often gives the medicine away, so that attack is stronger here than on real handoffs; by how much is not known.
- **Over all attempts an attacker still nearly always gets through.** Each failed check shows the lines it asked about. The strongest attacker that we played over three failed checks and two free restarts passed 92 to 95% of typical handoffs with the present lists (99 to 100% with the old ones), and all 500 of each kind with one fact. It is weaker than the best one of the table, which was not played over all attempts, so the true share may be higher.
- **One more question on short handoffs did not help.** Handoffs with fewer than two medicines or allergies now get one, as planned for a missed target. On handoffs with one fact the best attacker passed exactly as often, on typical ones nearly so.
- **For typed answers the three rows with one fact are one result, not three.** They are the same handoffs with another severity.

**The price of typed answers is paid by honest readers.** This is how often somebody who misses 1 fact in 10 fails the first check. We assume that they misspell 1 name in 10; we have no data on that.

| Handoff | Patient | Four options | Typed answers |
|---|---|---|---|
| Typical | Stable | 14.1% | 26.6% |
| Typical | Watcher | 20.5% | 33.1% |
| Typical | Unstable | 25.5% | 38.1% |
| Only one fact | Stable | 13.1% | 28.0% |
| Only one fact | Watcher | 19.9% | 32.2% |
| Only one fact | Unstable | 26.2% | 38.0% |

Part of the difference is that a typed answer cannot be guessed. The rest is right answers that get refused, and the extra question.

**How typed answers are marked.** On 321 hand-written answers that could be asked for, the rules refused 36 of 185 right ones and accepted 0 of 136 wrong ones. Of 82 misspelled names 34 were refused: 2 of 49 with one slip, and 32 of 33 with two. One wrong letter is allowed in names of six letters or more. On 195 answers that an auditor wrote before reading the rules, they refused 7 of 87 right ones and accepted 5 of 108 wrong ones, all five of them times: three are within the half hour that we allow, and two fall in an hour that a clock change skips ([the list](experiments/results/blind_audit.md)). The rules were corrected five times, four times more than we had planned (amendments 2, 3, 6 and 7 of [the protocol](docs/EVALUATION.md), and an addition to the last): before the first correction they refused [38 of 184](experiments/results/marking_first.md). The last correction asks only for names that can be read in one way; it changed none of these figures. A few wrong names still pass ([known issues](docs/KNOWN_ISSUES.md)).

The one-fact rows are a stress test written straight to the database. For watcher and unstable patients the gate would refuse such a handoff, because it has no contingency plan.

### 4. Does the gate work on records that somebody else wrote?

Hardly. This is our first test on cases that did not come from our own generator: the [synthetic nursing handover records of CSIRO and NICTA](https://doi.org/10.4225/08/58d097ee92e95), Australian handovers about invented patients, first written as free text and later spoken for a recording. We use the written texts, which people labelled (Angel, Suominen, Zhou and Hanlen, 2014, CC BY-NC-ND 4.0; not part of this repository). Fixed rules turned the labels into our form. We wrote the rules on 50 records and measured on 51 others that nobody had opened. One known error went into 26 of those 51.

| | Original 7 rules | **Gate the app uses now** |
|---|---|---|
| Planted errors found | 3 of 26 (11.5%) [4.0, 29.0] | **8 of 26 (30.8%)** [16.5, 50.0] |
| Unaltered records with a needless warning | 17 of 25 (68.0%) [48.4, 82.8] | **8 of 25 (32.0%)** [17.2, 51.6] |

- **What it cannot show.** These records have no severity and no plans for emergencies, and hardly any allergies or doses. So this says nothing about the rules for those fields.
- **11 of the 26 errors are of kinds the gate has no rule for,** such as a task that only says "Follow up". We had expected rules for them and were wrong. The summary of another patient (6 errors) cannot be recognised by any fixed rule.
- **Every one of the 51 unaltered records was stopped,** because nobody had said how ill the patient is or when to review them. Real handovers would need these added by hand.
- **All needless warnings are of one kind on each side.** The 17 of the original rules are the reminder "items are still open"; without it they would have none. Our 8 say that a medicine stands in the free text. Our form has a place for medicines that change, but none for those a patient simply takes.
- **Little of these records fits our form.** Of 34 medicines in the 51 records one became an entry; the others stand in the free text. In the 50 records we wrote the rules on, 1,539 of 3,991 words have no label from the archive. Those are not converted, and no count of ours shows them.
- **It is not a second opinion.** Both halves were written by the same people. How many of the 26 errors a gate finds depends on which kinds the draw put there.
- The archive describes a third set of records that it does not hold. We split the first set instead ([amendment 4](docs/EVALUATION.md)).

`python -m experiments.run_all` measures the present code again (several hours on our laptop). Results of older code are kept as they were. The protocol was committed before any result: [docs/EVALUATION.md](docs/EVALUATION.md). Departures from it are in [experiments/DEVIATIONS.md](experiments/DEVIATIONS.md).

## Limitations

- **No people have used it.** Every number comes from synthetic cases and simulated receivers. Nothing here shows that clinicians understand more or that patients are safer. [docs/PILOT_STUDY.md](docs/PILOT_STUDY.md) describes a first small study.
- **A simpler design may do as well or better.** An app that makes the receiver say back or tick every point covers all facts; our check asks 2 to 5 questions. If people ignore a correction equally often in both designs, our own model says read-back never leaves more missed facts than our check. What ours adds is that the handoff is hidden and a miss cannot be ticked away.
- **It can be gamed.** In our simulation, someone who never opens the handoff passes 12 to 18% of first checks, and nearly always gets through within the attempts allowed ([Results 3](#3-what-does-the-receiver-check-do)). Someone who opens it and does not read it does better. So a passed check does not prove that the handoff was read. Another browser or device opened beforehand, a screenshot or a colleague also defeats the hiding.
- **How long a check takes a person is not known.** We aim for a median under 30 seconds. The app shows the times, but nobody has used it yet.
- **A right answer shows recall of a fact, not understanding.**
- **The gate warns too often.** It warns about 220 of 600 clean handoffs; we aimed for fewer than 60. Its drug and allergy matching is illustrative, not a clinical reference.
- Nothing escalates by itself: overdue handoffs are only escalated by a person.
- **Whether a shift handover saves anybody time is not known.** No nurse has used it.
- **It does not meet India's data protection rules.** [docs/DPDP_MAPPING.md](docs/DPDP_MAPPING.md) lists what is there and what is missing: encryption of the stored data, backups, records of who read what, and everything about breaches.
- PostgreSQL and real clinical wording are **not verified**. Load was tested with up to 100 simulated people logging in at once, on SQLite and one laptop, not with real use.

## Tests

Activate the environment first (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` elsewhere). The web tests need Node 22.12 or newer.

```bash
python -m pytest -q -n 3
cd web && npm ci && npm run lint && npm test && npm run build
npm run e2e                                # in web/: the real app in the installed Edge
cd .. && python -m experiments.load_test   # about a minute, with nothing else running
```

The browser tests need Node 22.13 or newer. They start the app on a database of their own, on port 8123. Set `BROWSER_CHANNEL=chrome` to use Chrome.

## Documents

| File | What is in it |
|---|---|
| [docs/NOVELTY.md](docs/NOVELTY.md) | The claim, and the closest prior work |
| [docs/RESEARCH.md](docs/RESEARCH.md) | Prior-art table, evidence, and the case against us |
| [docs/PLAN.md](docs/PLAN.md) | Design and the rules it must keep |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Protocol, fixed in advance |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | The API calls |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Choices made, with reasons |
| [DESIGN.md](DESIGN.md) | Colours, type, words and layout of the web app |
| [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) | Confirmed problems that are not fixed yet |
| [docs/DPDP_MAPPING.md](docs/DPDP_MAPPING.md) | India's data protection rules (DPDP Rules 2025, 3 to 16) against the code |
| [docs/PILOT_STUDY.md](docs/PILOT_STUDY.md), [docs/STUDY_MODE.md](docs/STUDY_MODE.md) | A small study to run next, and the app's mode for it. Nobody has taken part yet |
| [docs/DEMO.md](docs/DEMO.md) | A five-minute demo, step by step |
| [docs/FINAL_REPORT.md](docs/FINAL_REPORT.md) | One page: what was planned, done and not done |
| [audit/FINDINGS.md](audit/FINDINGS.md) | What the final audit found, and what was done about it |

## Credit and licence

Built on [healthcare-handoff-project](https://github.com/Daniishhhhh/healthcare-handoff-project) by Danish Sidiq (Daniishhhhh), who wrote the original backend and web app. Their commits are kept unchanged in the history.

The original README says MIT, but that repository has no licence file. Until its author adds one, do not assume you may reuse this code.
