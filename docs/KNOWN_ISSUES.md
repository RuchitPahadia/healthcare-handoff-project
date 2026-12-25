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
- **A right name with two wrong letters is refused.** One is allowed, in names of 6 letters or more. On our hand-written list 36 of 185 right answers are refused, 32 of them for a second wrong letter (`experiments/results/marking_final.md`).
- **A slip that lies between two medicines counts for the written one.** "Prednisolne" is one letter from prednisolone and one from prednisone. It is refused only if what was typed is itself another known name.
- **Some wrong or right names are marked the wrong way.** Accepted, and should not be: a class for a drug in brackets that is on none of our lists, "clorazepam", which is on none of our lists, for lorazepam or clonazepam, and "24 hour ECG" for "Repeat 12-lead ECG". Refused, and should not be: "vit K" for "phytomenadione (vitamin K)", "NaCl 0.9%", "venous gas" and "urine MC&S". The marking rules were corrected twice already, and these came up as single cases, so they stay.
- **A time in the hour that a clock change repeats counts for both readings.** The receiver's browser says which time zone applies, so somebody could pick a zone with a clock change near the deadline. In a simulation on 217 handoffs near such a change, each with one medicine and nothing else, this passed 4 instead of none.
- **An option of a follow-up can name what a later question asks for**, and the next check does not know which options were seen. A follow-up comes only after a miss, so it cannot help to pass the same check.
- **The number of questions shows how ill the patient is**, and so narrows down a guess at the deadline as far as the two go together.
- **The lists of names, brands and classes are our own**, written from general knowledge. No clinician and no official list has checked them. OxyContin and OxyNorm count as one medicine, and so do morphine and morphine MR, although their doses are not interchangeable.
- **Some facts cannot be asked for by typing.** A name of more than three words that matter, or one beside such a name for the same change, is asked about in another way. A dose such as "1 L" or "one tablet at night" is not asked for.
- **Closing a check after its first question can bring that question back** if the handoff has no other medicine or allergy to start with. The receiver can look the answer up in between, twice without using an attempt.
- **If the owner of a pending test is deactivated during a check**, a question about them can only be missed.
- **After accepting, an answer to a question cannot send the handoff back to draft.** The sender and the new responsible person have to settle it themselves.
- **An admin who takes a check can learn who owns a task in the hidden handoff** by trying to deactivate that person's account: the refusal says that they still own something. A wrong guess really deactivates the account, and both are recorded.
- **The missed facts stay readable during a check.** They are counted by kind over every handoff you sent, also one of the checked patient, and name no handoff or person.
- **A check that was closed early, or that a later change voided, has no time** in the history or the median.
- **Another browser or device keeps showing a handoff opened before the check** until it is loaded again. Tabs of the same browser load again by themselves, except a draft that the receiver is writing about the same patient.
- **An escalation or a return by the sender, or an escalation by an admin, closes an open check as void**, even if an answer was already wrong, so that attempt is not counted. Together with such a helper a receiver gets as many attempts as they like. The receiver cannot cause this alone, and the helper could as well tell them the answers.
- **Whoever opens a handoff and does not read it gets its content back in the lists.** Until the receiver has opened it, the lists show them only the patient, the people, the severity and the deadline. After that they show the summary, the priority and the tasks again, also right before a check. Nothing measures how much that gives away. The deadline is shown at all times, and the check may ask for it. **The items, the questions and the history of a handoff have addresses of their own** that do not count as opening: the web app loads them only with the page, but somebody who calls the API can read the tasks there and stay "unopened". It gains them nothing in a list.

## Handoffs and tasks
- **The due date of a draft task can be changed but not removed.**
- **Nothing escalates by itself.** The code for overdue handoffs exists but nothing schedules it. If that changes, it must skip tasks it has already escalated.
- **Leaving a draft drops an entry that is not complete**, such as a medication without a drug name. A message says so afterwards; nothing asks before.
- **Someone who only owns a task cannot open its handoff**, but the list shows them its row: severity, patient, summary, deadline, priority and people. The medicines, allergies, notes and reasons are not sent.
- **Nobody can change a name.** Accounts from before names existed are called by the part of their address before the @.
- **Two events in the same instant** are shown in the history in a fixed order, which may not be the order they happened in. The clock of Windows can be coarse.
- **While a new filter or search loads,** the old rows are dimmed and cannot be used, but the page buttons and the total below them still belong to the old one.
- **The home page shows at most 100 handoffs per section** and says so when there are more.

## Wards and shift handover
- **The sender of a shift handover is no secret during a check.** All its handoffs come from one person, so "who owns this task" is easy to answer there. The check does not count that question as one of its two exact ones.
- **Only an admin can put somebody in a ward,** and the page for wards cannot say who is in another one: moving a person takes them out of their old ward without a warning that names it.
- **When an admin reassigns a handoff of a shift handover,** the new person gets the handoff but cannot open the shift handover, because it is between two people.
- **A demo database from before wards has none.** The demo data is only written into an empty database. An admin has to make the ward and put people and patients in it.
- **The time a shift handover "took" is the time between start and end.** Breaks are in it.
- **Taking a draft out while it is open in another tab** makes that tab say that someone else changed it, and what was typed there since is not saved.
- **One patient can be in the shift handovers of two senders at once.** Both can be accepted, and then two people are responsible for one patient, without a warning. Two ordinary handoffs can do the same.
- **"Complete handoff" looks like a second choice whenever the open shift handover has a next patient,** not only right after accepting.
- **A very long name with its MRN breaks into a second line at 1366 px,** beside the tag for an override. The row is then higher than 36 px.
- **The links "Write" and "Open" of two patients with the same name sound alike** in a screen reader. The MRN stands beside the name, but is not part of the link's text.
- **Whether this saves anybody time is not known.** No nurse has used it.

## Study mode
- **Nobody has taken part.** The cases, the time of a session and the wording of the questions have not been tried with a person.
- **The cases were written for this project and no clinician has read them.** They were checked by the gate, by their length and by tests, not for whether a ward would write them like this.
- **Asked facts are few.** The check asks about 2 of 8 key facts in a stable case and 3 or 4 in an unstable one, so one person's share of asked facts moves in steps of 17 to 20 points.
- **Whoever takes part learns during the session that questions follow.** From the second handoff on, people may read differently in every condition. The order is balanced, so this does not favour one condition, but it can make the difference smaller.
- **N and R have no way to return a handoff or to ask the sender,** and in C a participant with no attempts left can only use the override or stop.
- **Answers typed on a page of the recall test are lost if the page is loaded again** before "Save and go on". They are kept nowhere in the browser on purpose.
- **The facilitator knows the condition** and sits beside the participant. Only the two people who score do not know it.
- **Whoever can open the files of this computer can read the study database.** It is not encrypted. It holds no name.
- **Deleting rewrites the database file.** Copies made by a backup or by an earlier export are not reached.

## Not tested
PostgreSQL (including the upgrade and downgrade of the database to and from typed answers and questions, and searching for names with accents), several server processes at once, browsers other than Edge, and screen readers. Load is tested on SQLite with one server process (`python -m experiments.load_test`).
