# Redesign of the web app: progress

Follows the steps of `handoff-frontend-plan.md`. `DESIGN.md` in the root of the repository is the design; `reference.html` beside this file is the picture of it.

| Step | State |
|---|---|
| 0. Fix the server first | Done (after steps 1 to 10) |
| 1. Design file, tools and "before" pictures | Done |
| 2. Colours, type, parts and shell | Done |
| 3. Small additions to the server | Done (after steps 1 to 10) |
| 4. Home | Done |
| 5. Handoffs list | Done |
| 6. Handoff page | Done |
| 7. Writing a handoff | Done |
| 8. Receiver check | Done |
| 9. The other pages | Done |
| 10. Check the result | See below |

Step 10, checked on 24 December 2026 in Edge, and again on 25 December after steps 0 and 3:

- [x] Same pages after a change of severity during an open check, and nothing of the handoff in lists, Back, print, title or network (`web/e2e/leak.spec.ts`)
- [x] Every right answer of 20 generated handoffs stands on the handoff page, letter for letter
- [x] The Back button does not bring an old page out of the browser's memory, tested with that memory switched on
- [x] No serious or critical axe finding on any page at 360, 768 and 1366 px, and no sideways scrolling (`web/e2e/pages.spec.ts`). In the dark theme only the contrast was checked, because a theme changes nothing else. The window was made as tall as the page, so what the fixed bar on phones covers was not checked
- [x] Sending a draft, answering the check and overriding it with the keyboard alone (`web/e2e/flow.spec.ts`)
- [x] Main script 131 kB gzipped (limit 150 kB)
- [x] Review by a separate reviewer; its 11 findings were checked, and what was not fixed is in `docs/KNOWN_ISSUES.md`
- [x] Backend suite after steps 0 and 3: 1,959 passed. Web unit tests: 45 passed. Browser tests: 50 passed
- [x] Load test (`python -m experiments.load_test`, limits unchanged, SQLite on one Windows laptop): passed. Home page for 40 people at once: 1.3 s for the slowest. Login and list: 2.7 s for 40 people, 6.7 s for 100. 400 lists at once: 3.5 s. Longest wait for others during 30 logins: 87 ms
- [ ] Screen readers, printing on real paper, browsers other than Edge: **not verified**
