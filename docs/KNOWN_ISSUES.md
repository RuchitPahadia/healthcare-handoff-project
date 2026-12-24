# Known open issues

Found by the reviews and confirmed, but not fixed. None of them matters for a demo with made-up data on one laptop. All of them would before anything wider. What the idea itself cannot do is in the README under Limitations.

## Security
- **Anyone can register**, as an intern or nurse, and any signed-in account can list the emails and roles of all active users (`GET /users`, used to pick a receiver). A real deployment needs approval of new accounts or an allowed email domain.
- **The login limit is kept in memory**, per process. It counts 50 failures per network address in 5 minutes, so people behind one shared address can lock each other out for a few minutes.
- **The API's own documentation pages are public** whenever the app runs on SQLite, which is the default.
- **A patient name typed into a search is kept in the address**, so that the Back button works, and therefore in the browser's history. The plan for the web app asks for this. On shared computers it would have to go.
- **The server does not tell browsers to keep nothing.** Handoff data in API answers has no `Cache-Control: no-store` header yet.

## Receiver check
- **Time zones.** The page uses the browser's time zone data and the check uses the server's. In a few zones the two can differ if the browser's data is old, so someone who did read could be marked wrong on a time.
- **Other handoffs of the same patient stay readable during a check.** If one of them lists the same allergy, for example, it gives that answer away.
- **A second tab opened before the check keeps showing the handoff** until it is loaded again. Tabs do not tell each other that a check has started.
- **An escalation by the sender closes an open check as void**, even if an answer was already wrong, so that attempt is not counted. The receiver cannot cause this alone.

## Handoffs and tasks
- **The due date of a draft task can be changed but not removed.**
- **Nothing escalates by itself.** The code for overdue handoffs exists but nothing schedules it. If that changes, it must skip tasks it has already escalated.
- **Leaving a draft drops an entry that is not complete**, such as a medication without a drug name. A message says so afterwards; nothing asks before.
- **Someone who only owns a task cannot open its handoff.** On the home page the patient's name still leads there and shows an error, because the task list does not say who is involved.

## Waiting for the next change to the server
The web app was redesigned without touching the server. Until the server changes:
- **Several requests at once can block the server** for a while on SQLite, so each page asks for one thing after another. Two people working at the same moment can still meet this.
- **People are shown by email address**, because accounts have no display name.
- **Lists stop at the newest 1,000 handoffs.** The page says so when that happens.
- **The history of a handoff is incomplete.** It shows the latest return and an escalation that is still open. There is no time of sending.

## Not tested
PostgreSQL (including the downgrade of the database), several server processes at once, browsers other than Edge, and screen readers.
