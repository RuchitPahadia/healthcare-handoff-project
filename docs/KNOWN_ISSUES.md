# Known open issues

Found by the reviews and confirmed, but not fixed. None of them matters for a demo with made-up data on one laptop. All of them would before anything wider. What the idea itself cannot do is in the README under Limitations.

## Security
- **Anyone can register**, as an intern or nurse, and any signed-in account can list the names, emails and roles of all active users (`GET /users`, used to pick a receiver). A real deployment needs approval of new accounts or an allowed email domain.
- **A name written wholly in another alphabet can still look like a Latin one**, such as one made only of Cyrillic letters. Mixing alphabets is refused; this is not.
- **The login limit is kept in memory**, per process. It counts 50 failures per network address in 5 minutes, so people behind one shared address can lock each other out for a few minutes.
- **The API's own documentation pages are public** whenever the app runs on SQLite, which is the default.
- **A patient name typed into a search is kept in the address**, so that the Back button works, and therefore in the browser's history. The plan for the web app asks for this. On shared computers it would have to go.
- **The server's own log leaves search words out, but a proxy in front of it would not.** It would have to be told to log addresses without what follows the `?`.
- **The demo sign-in needs no password.** It exists only after `python main.py --demo` on this computer, but whoever sits at it can sign in as any demo person, the demo admin included. On a real database it would also offer an account that someone made with one of the demo addresses.

## Receiver check
- **Time zones.** The page uses the browser's time zone data and the check uses the server's. In a few zones the two can differ if the browser's data is old, so someone who did read could be marked wrong on a time.
- **The missed facts stay readable during a check.** They are counted by kind over every handoff you sent, also one of the checked patient, and name no handoff or person.
- **A passed check that a later change voided has no time** in the history or the median.
- **Another browser or device keeps showing a handoff opened before the check** until it is loaded again. Tabs of the same browser load again by themselves, except a draft that the receiver is writing about the same patient.
- **An escalation by the sender closes an open check as void**, even if an answer was already wrong, so that attempt is not counted. The receiver cannot cause this alone.

## Handoffs and tasks
- **The due date of a draft task can be changed but not removed.**
- **Nothing escalates by itself.** The code for overdue handoffs exists but nothing schedules it. If that changes, it must skip tasks it has already escalated.
- **Leaving a draft drops an entry that is not complete**, such as a medication without a drug name. A message says so afterwards; nothing asks before.
- **Someone who only owns a task cannot open its handoff.** They see the task and the patient's name only.
- **Nobody can change a name.** Accounts from before names existed are called by the part of their address before the @.
- **Two events in the same instant** are shown in the history in a fixed order, which may not be the order they happened in. The clock of Windows can be coarse.
- **While a new filter or search loads,** the old rows are dimmed and cannot be used, but the page buttons and the total below them still belong to the old one.
- **The home page shows at most 100 handoffs per section** and says so when there are more.

## Not tested
PostgreSQL (including the upgrade and downgrade of the database, and searching for names with accents), several server processes at once, browsers other than Edge, and screen readers. Load is tested on SQLite with one server process (`python -m experiments.load_test`).
