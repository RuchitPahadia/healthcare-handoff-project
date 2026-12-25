## Passing without opening the handoff, before and after the lists hid its content (unopened)

Registered in docs/EVALUATION.md, Amendments 5 and 6. Simulated, not a finding about people. Shares with 95% Wilson intervals. **These are the attacks we know, not an upper bound.** They never open the handoff: somebody who opens it and does not read it has all of it back in the lists.

- 1. Random: a random option, or a random value the learning cases have for the field
- 2. Commonest: the commonest value for the field, the planned change and what is named
- 3. Best so far: also prompts, confirmed answers, defaults and the lines shown after a miss
- 4. Restart: attacker 3 with the 2 free restarts
- 6. List reader: attacker 4 that has read what the lists show before the handoff is opened
- 6b. Attacker 6 with the new lists: severity, deadline and sender
- 7. Stronger list reader, with the old lists: weighs every learning case by all it has seen
- 7b. Attacker 7 with the new lists
- 7c. Attacker 7b, and a learning case counts for less the further its deadline is from the one shown

### Single check (2,000 handoffs a cell)

| handoffs | patient | random | commonest | best | restart | lists | lists_new | post | post_new | post_due | best before | best after | target |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| realistic | STABLE | 0.002 [0.001, 0.004] (3/2000) | 0.035 [0.027, 0.043] (69/2000) | 0.122 [0.108, 0.137] (244/2000) | 0.122 [0.108, 0.137] (244/2000) | 0.573 [0.551, 0.595] (1146/2000) | 0.124 [0.110, 0.139] (248/2000) | 0.682 [0.661, 0.702] (1364/2000) | 0.140 [0.125, 0.155] (279/2000) | 0.175 [0.159, 0.192] (350/2000) | post 68.2% | post_due 17.5% | missed |
| realistic | WATCHER | 0.001 [0.000, 0.003] (1/2000) | 0.023 [0.017, 0.031] (46/2000) | 0.074 [0.063, 0.086] (148/2000) | 0.074 [0.063, 0.086] (148/2000) | 0.535 [0.513, 0.557] (1070/2000) | 0.073 [0.063, 0.086] (147/2000) | 0.632 [0.611, 0.653] (1265/2000) | 0.096 [0.083, 0.109] (191/2000) | 0.127 [0.113, 0.142] (254/2000) | post 63.2% | post_due 12.7% | missed |
| realistic | UNSTABLE | 0.000 [0.000, 0.002] (0/2000) | 0.013 [0.009, 0.020] (27/2000) | 0.043 [0.035, 0.052] (85/2000) | 0.043 [0.035, 0.052] (85/2000) | 0.494 [0.472, 0.516] (988/2000) | 0.042 [0.034, 0.051] (83/2000) | 0.606 [0.584, 0.627] (1212/2000) | 0.086 [0.074, 0.099] (171/2000) | 0.116 [0.102, 0.130] (231/2000) | post 60.6% | post_due 11.6% | missed |
| one fact | STABLE | 0.000 [0.000, 0.002] (0/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.483 [0.462, 0.505] (967/2000) | 0.130 [0.115, 0.145] (259/2000) | 0.542 [0.521, 0.564] (1085/2000) | 0.130 [0.115, 0.145] (259/2000) | 0.119 [0.106, 0.134] (238/2000) | post 54.2% | lists_new 13.0% | missed |
| one fact | WATCHER | 0.000 [0.000, 0.002] (0/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.483 [0.462, 0.505] (967/2000) | 0.130 [0.115, 0.145] (259/2000) | 0.542 [0.521, 0.564] (1085/2000) | 0.130 [0.115, 0.145] (259/2000) | 0.119 [0.106, 0.134] (238/2000) | post 54.2% | lists_new 13.0% | missed |
| one fact | UNSTABLE | 0.000 [0.000, 0.002] (0/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.006 [0.004, 0.011] (13/2000) | 0.483 [0.462, 0.505] (967/2000) | 0.130 [0.115, 0.145] (259/2000) | 0.542 [0.521, 0.564] (1085/2000) | 0.130 [0.115, 0.145] (259/2000) | 0.119 [0.106, 0.134] (238/2000) | post 54.2% | lists_new 13.0% | missed |

### All attempts (500 handoffs a cell; not played for 7, 7b and 7c)

| handoffs | patient | random | commonest | best | restart | lists | lists_new |
|---|---|---|---|---|---|---|---|
| realistic | STABLE | 0.006 [0.002, 0.017] (3/500) | 0.566 [0.522, 0.609] (283/500) | 0.764 [0.725, 0.799] (382/500) | 0.794 [0.756, 0.827] (397/500) | 1.000 [0.992, 1.000] (500/500) | 0.918 [0.891, 0.939] (459/500) |
| realistic | WATCHER | 0.002 [0.000, 0.011] (1/500) | 0.534 [0.490, 0.577] (267/500) | 0.794 [0.756, 0.827] (397/500) | 0.826 [0.790, 0.857] (413/500) | 0.996 [0.986, 0.999] (498/500) | 0.918 [0.891, 0.939] (459/500) |
| realistic | UNSTABLE | 0.000 [0.000, 0.008] (0/500) | 0.478 [0.435, 0.522] (239/500) | 0.778 [0.740, 0.812] (389/500) | 0.766 [0.727, 0.801] (383/500) | 0.990 [0.977, 0.996] (495/500) | 0.954 [0.932, 0.969] (477/500) |
| one fact | STABLE | 0.002 [0.000, 0.011] (1/500) | 0.004 [0.001, 0.014] (2/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) |
| one fact | WATCHER | 0.002 [0.000, 0.011] (1/500) | 0.004 [0.001, 0.014] (2/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) |
| one fact | UNSTABLE | 0.000 [0.000, 0.008] (0/500) | 0.004 [0.001, 0.014] (2/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) | 1.000 [0.992, 1.000] (500/500) |
