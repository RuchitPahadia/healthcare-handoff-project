## Guess and restart at every miss (exploratory)

A receiver who never reads the handoff, simulated: not a finding about people. Stable patient, so 2 questions. 500 synthetic handoffs per row. Each cell is the share that had passed by the time that many checks were started, with its 95% Wilson interval. "old" rules: a restart never counts. "present" rules: a restart after a wrong answer is a failed check, at most 3.

**This is one attack, not the best one, and these figures are no upper bound.** It gives up at the first miss, so it sees few source lines, and it never uses the 2 restarts that the present rules do not count. `docs/PLAN.md` section 4 records an attack on the present check that passes far more often.

| rules | strategy | n | within 3 checks | within 10 checks | within 20 checks | within 40 checks | within 60 checks | within 100 checks | failed checks on record, mean |
|---|---|---|---|---|---|---|---|---|---|
| old | guess, typed questions left unanswered | 3 | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 2.97 |
| present | guess, typed questions left unanswered | 3 | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 3.00 |
| old | guess, then use the source lines shown | 3 | 0.254 [0.218, 0.294] (127/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 0.00 |
| present | guess, then use the source lines shown | 3 | 0.254 [0.218, 0.294] (127/500) | 0.254 [0.218, 0.294] (127/500) | 0.254 [0.218, 0.294] (127/500) | 0.254 [0.218, 0.294] (127/500) | 0.254 [0.218, 0.294] (127/500) | 0.254 [0.218, 0.294] (127/500) | 2.68 |
| old | guess, typed questions left unanswered | 6 | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.00 |
| present | guess, typed questions left unanswered | 6 | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 3.00 |
| old | guess, then use the source lines shown | 6 | 0.340 [0.300, 0.383] (170/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 0.34 |
| present | guess, then use the source lines shown | 6 | 0.340 [0.300, 0.383] (170/500) | 0.340 [0.300, 0.383] (170/500) | 0.340 [0.300, 0.383] (170/500) | 0.340 [0.300, 0.383] (170/500) | 0.340 [0.300, 0.383] (170/500) | 0.340 [0.300, 0.383] (170/500) | 2.66 |
| old | guess, typed questions left unanswered | 10 | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.00 |
| present | guess, typed questions left unanswered | 10 | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 3.00 |
| old | guess, then use the source lines shown | 10 | 0.000 [0.000, 0.008] (0/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 0.00 |
| present | guess, then use the source lines shown | 10 | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 0.000 [0.000, 0.008] (0/500) | 3.00 |

docs/DECISIONS.md quotes 97.6% for the old rules. How many checks that simulation allowed, and what it remembered, was not recorded, and under the old rules the share tends to 1 as more checks are allowed. The nearest cell here is 100.0% (guess, then use the source lines shown, n = 3, within 10 checks). This is not a reproduction of the quoted figure.
