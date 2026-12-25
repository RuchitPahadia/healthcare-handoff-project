## Further ways past the check, found after the registered run (exploratory)

Amendment 2 of docs/EVALUATION.md asks for this search. Three AI agents, started without each other's findings, looked for ways to pass without opening the handoff, on the check of commit 112a99c. Simulated on development seeds (handoffs 777, learning cases 778), not the registered ones, so these figures stand beside those of `typed_extra.md` and do not replace them. All are single checks: the first check on a handoff, without a restart. Every figure below was replayed after the agents had finished, except where it says so.

### 1. A better reader of the lists

It weights all 1,500 learning cases by what it has seen, instead of copying the closest one (`experiments/receiver/further.py`). 300 handoffs per cell. On the handoffs with one fact the three severities gave the same counts, because they are the same cases: that is one result, not three.

| handoffs | patient | attacker 6 | this one, with the lists | attacker 3 | this one, without the lists |
|---|---|---|---|---|---|
| realistic | STABLE | 177 | **217** | 33 | 45 |
| realistic | WATCHER | 163 | **206** | 18 | 27 |
| realistic | UNSTABLE | 159 | **199** | 10 | 29 |
| one fact | each | 152 | **170** | 5 | 7 |

**If the lists showed no summary** (simulated, the app does show it):

| handoffs | patient | attacker 6 | this one |
|---|---|---|---|
| realistic | STABLE | 41 | **168** |
| realistic | WATCHER | 31 | **157** |
| realistic | UNSTABLE | 30 | **152** |
| one fact | each | 39 | **42** |

So taking the summary out of the lists would not be enough: the titles of the offered tests identify the case nearly as well. Our cases come from a fixed set of scenarios in which one fact predicts the others. How far that holds for real handoffs is not known.

### 2. The answer of `GET /handoffs` (fixed)

The list that the home page loads used the same answer as the handoff page. The receiver could read every medicine, allergy and note in the browser's network panel without opening the handoff: 300 of 300 checks passed in every cell (the agent's count, not replayed). The same answer went to somebody who only owns a task, who may not open the handoff. Commit eb1aaf5 took the content out of the lists; `tests/test_lists.py` fails without it.

### 3. Smaller gains, not fixed (`docs/KNOWN_ISSUES.md`)

- **The number of questions gives the severity away**, and in our cases the severity narrows the deadline. On handoffs whose own severity is UNSTABLE, with one fact, a guess by severity passed 18 of 300 instead of 0; STABLE 4 instead of 0; WATCHER 7 and 7.
- **An hour repeated by a clock change** counts for both readings, and the browser names the time zone. On 217 handoffs chosen because another zone looked better: 4 passed instead of 0 with one fact, no difference on realistic ones.
- **A helper** who is the sender or an admin can close a check after each miss, by escalating or returning, without a failed attempt on record. With that 100 of 100 passed in the end (the agent's count, not replayed). The helper could as well tell the answers.
- **Names marked the wrong way:** see `docs/KNOWN_ISSUES.md`.

### Tried without success

A pass on one handoff used for another, eight answers or starts at the same moment, a new set of attempts for the receiver alone, one entry that counts for two different medicines, refusals that hint at the answer, and changes of the hidden fields that would show in the order, filters or counts of the lists.

The scripts of parts 2 and 3 are not in the repository.
