# Known open issues

Found by the reviews and confirmed, but not fixed. None of them matters for a demo with made-up data on one laptop. All of them would before anything wider. What the idea itself cannot do is in the README under Limitations.

## Security
- **Anyone can register**, as an intern or nurse, and any signed-in account can list the names, emails and roles of all active users (`GET /users`, used to pick a receiver). A real deployment needs approval of new accounts or an allowed email domain.
- **A name written wholly in another alphabet can still look like a Latin one**, such as one made only of Cyrillic letters. Mixing alphabets is refused; this is not.
- **The login limit is kept in memory**, per process. It counts 50 failures per network address in 5 minutes, so people behind one shared address can lock each other out for a few minutes.
- **Behind a proxy everybody shares one address,** because the app does not believe `X-Forwarded-For`. The limit of 50 failures and of 20 new accounts per address then counts for all of them together. The demo sign-in and study mode refuse a request that names another client or another host in such a header. A proxy that adds no header at all cannot be told from this computer.
- **The web app sends no `Content-Security-Policy`** and does not forbid being shown inside another page. React writes what people typed as text, and a test in the browser found no way around that; these headers would be a second line of defence. `/api/docs` loads a script from a public server.
- **A nurse can find out that a record number is in use in another ward:** creating a patient with it is refused as a duplicate. The number is unique in the whole hospital on purpose.
- **The API's own documentation pages are public** whenever the app runs on SQLite, which is the default.
- **A patient name typed into a search is kept in the address**, so that the Back button works, and therefore in the browser's history. The plan for the web app asks for this. On shared computers it would have to go.
- **The server's own log leaves search words out, but a proxy in front of it would not.** It would have to be told to log addresses without what follows the `?`.
- **The demo sign-in needs no password.** It exists only after `python main.py --demo` on this computer, but whoever sits at it can sign in as any demo person, the demo admin included. On a real database it would also offer an account that someone made with one of the demo addresses.

## Receiver check
- **Time zones.** The page uses the browser's time zone data and the check uses the server's. In a few zones the two can differ if the browser's data is old, so someone who did read could be marked wrong on a time.
- **A right name with two wrong letters is refused.** One is allowed, in names of 6 letters or more. On our hand-written list 36 of 185 right answers are refused, 32 of them for a second wrong letter (`experiments/results/marking_audit.md`).
- **A slip that lies between two medicines counts for the written one.** "Prednisolne" is one letter from prednisolone and one from prednisone. It is refused only if what was typed is itself another known name.
- **OPEN, HIGH (F-103): another medicine can pass as a spelling slip.** In names of 6 letters or more one wrong letter is allowed, and another medicine is told apart from a slip only if our own list has it. "Clorazepam", a different medicine that is not on it, is right for lorazepam and for clonazepam. Adding names one by one does not end this. Two ways would: allow no wrong letter in medicines and allergens, which refuses most honest slips, or check against an official list of medicines. Both change a rule of the protocol, so the owner has to decide.
- **Some wrong or right names are marked the wrong way.** Accepted, and should not be: "24 hour ECG" for "Repeat 12-lead ECG". Refused, and should not be: "vit K" for "phytomenadione (vitamin K)", "NaCl 0.9%", "venous gas", "urine MC&S", "international normalised ratio" for "INR" and "iodinated contrast media" for "iodinated contrast". The marking rules were corrected five times already (amendments 2, 3, 6 and 7, and an addition to the last), and these came up as single cases, so they stay.
- **A strength that the sender wrote without a unit can be read with any unit.** "Heparin 500 units" is right for "Heparin 500 tabs", and "co-amoxiclav 625 ml" for "Co-amoxiclav 625". Two numbers count in any order: "500/30" is right for "Co-codamol 30/500".
- **A name or dose in an odd spelling is not asked by typing.** Examples are "Digoxin 0,125 mg", "Haloperidol .5 mg", "Digoxin0.5 mg", "1/2 normal saline", "Normal saline + 5% dextrose", "Omeprazole (with aspirin cover)", "Amoxicillin (Augmentin)", "Aspirin 75 mg and clopidogrel 300 mg", any bracket with a word that is not in our short list of remarks, and a dose of ".5 mg". The check then asks about something else in the handoff, and a short handoff has one question fewer than it could have, but never fewer than the protocol asks for (`audit/repro/odd_spelling.py`). A receiver who types an odd spelling is told that it is wrong, also if it means the right thing: "digoxin .125 mg" or "digoxin0.125 mg" for "Digoxin 0.125 mg", or a dose of "0,125". So is one who types only one half of "30/500", or a "per" that is not written. The rules read only what has one meaning (decision 131).
- **A slip in a test that is named by the letter A can be refused.** "Influenzsa a swab" is wrong for "Influenza A swab", because the A counts only after a word that is spelled right.
- **A route written with full stops or a rare one is read as part of the name.** "Vancomycin" is refused for "Vancomycin I.V." and "methotrexate" for "Methotrexate intrathecal".
- **What the sender adds to a name has to be typed as well.** "Paracetamol" is refused for "Paracetamol PRN", and "penicillin" for "Penicillin - anaphylaxis". PRN belongs in the frequency and anaphylaxis in the reaction, which have fields of their own. Until the sender uses them, the receiver has to type the name as it stood there. Accepting less would loosen the marking after seeing which answers it refuses. That is a decision for the owner of this project.
- **The list of names one letter apart is ours and not complete.** Two real tests or allergens that differ by one letter count as a slip of each other unless the list names them (`LOOK_ALIKES` in `app/domain/known_names.py`).
- **A time in the hour that a clock change skips is accepted** as the time an hour away, and **a time in the hour that it repeats counts for both readings.** The receiver's browser says which time zone applies, so somebody could pick a zone with a clock change near the deadline. In a simulation on 217 handoffs near such a change, each with one medicine and nothing else, this passed 4 instead of none.
- **An option of a follow-up can name what a later question asks for**, and the next check does not know which options were seen. A follow-up comes only after a miss, so it cannot help to pass the same check.
- **The number of questions shows how ill the patient is**, and so narrows down a guess at the deadline as far as the two go together.
- **The lists of names, brands and classes are our own**, written from general knowledge. No clinician and no official list has checked them. OxyContin and OxyNorm count as one medicine, and so do morphine and morphine MR, although their doses are not interchangeable.
- **Some facts cannot be asked for by typing.** A name of more than three words that matter, or one beside such a name for the same change, is asked about in another way. A dose such as "1 L" or "one tablet at night" is not asked for.
- **Closing a check after its first question can bring that question back** if the handoff has no other medicine or allergy to start with. The receiver can look the answer up in between, twice without using an attempt.
- **If the owner of a pending test is deactivated during a check**, a question about them can only be missed.
- **After accepting, an answer to a question cannot send the handoff back to draft.** The sender and the new responsible person have to settle it themselves.
- **An admin who takes a check can learn who owns a task in the hidden handoff** by trying to deactivate that person's account: the refusal says that they still own something. A wrong guess really deactivates the account, and both are recorded.
- **A pass stays valid when an admin moves the task whose owner was asked about.** Moving a task is not new content.
- **An override that comes in the instant after the pass was used is told `CHECK_REQUIRED`,** although the handoff is accepted already. Loading the page again shows it.
- **A reason for an override can consist of characters that show nothing** (U+1D159, a symbol of musical notation). It is recorded as it is.
- **Somebody who has not opened a handoff can learn its version number** by accepting it with a wrong one, and the number grows with each task and edit. The lists leave it out. It names no fact, and nothing is hidden at that moment.
- **A new priority shows in the lists without opening the handoff again.** The priority is not part of the content that a version is counted for. If the sender changes only that after a return, the receiver who had opened the handoff sees the new one in the list, and the next check may ask for it.
- **The page of an old failed check can say that no attempts are left although there are three.** It counts the attempts on the content that check was about. After the sender has changed the handoff, its own page has the right number. The old page does not say so, because during a check on the same patient that would tell that the handoff was changed.
- **Opening a handoff for the first time can fail with 503** if another program holds the database for more than 5 seconds. "Opened" has to be written down first. Trying again works.
- **The page of a shift handover shows the record number of a patient who was taken out of it, also during a check on that patient.** It holds nothing of the handoff.
- **The missed facts stay readable during a check.** They are counted by kind over every handoff you sent, also one of the checked patient, and name no handoff or person.
- **A check that was closed early, or that a later change voided, has no time** in the history or the median.
- **Another browser or device keeps showing a handoff opened before the check** until it is loaded again. Tabs of the same browser load again by themselves, except a draft that the receiver is writing about the same patient.
- **An escalation or a return by the sender, or an escalation by an admin, closes an open check as void**, even if an answer was already wrong, so that attempt is not counted. Together with such a helper a receiver gets as many attempts as they like. The receiver cannot cause this alone, and the helper could as well tell them the answers.
- **Whoever opens a handoff and does not read it gets its content back in the lists.** Until the receiver has opened it, the lists show them only the patient, the people, the severity and the deadline. After that they show the summary, the priority and the tasks again, also right before a check. Nothing measures how much that gives away. The deadline is shown at all times, and the check may ask for it. **The items, the questions and the history of a handoff have addresses of their own** that do not count as opening: the web app loads them only with the page, but somebody who calls the API can read the tasks there and stay "unopened". It gains them nothing in a list.

## Handoffs and tasks
- **After an admin has moved an accepted handoff to somebody else, an escalation can leave the new person without a way on.** When the escalation ends, the handoff waits for its old receiver again. The person now responsible cannot accept, return or complete it, although it stays with them and in their lists. *Way out:* the sender returns it, makes the new person its receiver and sends it again. Or the old receiver accepts it, and is responsible again until an admin moves it once more. If both accounts are switched off, an admin has to switch one on again. What a reassignment should hand over is a decision for the owner of this project (`app/domain/custody.py`, rules that the published search was made on).
- **Switching off an account can leave a handoff that nobody can move.** The app asks first that the person's open work goes to somebody else. For a draft, or a handoff that still waits, the new responsible person may see it but not edit, send, return or accept it. *Way out:* switch the account on again.
- **A change from IV to oral cannot be sent as STOP and START of the same drug:** the gate reads it as a contradiction and blocks it, and a block cannot be explained away. *Way out:* one entry for the drug with the new route, and the change in its reason. The benchmark does not show this: none of its 600 clean handoffs names a drug twice.
- **A task stays offered to somebody whose account was switched off,** and cannot be offered again until that ends. Its owner can still complete it.
- **When a handoff is returned or gets a new receiver, a decision that was recorded on a task is cleared** without an entry of its own in the audit trail. The return and the new receiver are in it.
- **A search that begins with a NUL character finds everything** the person may see anyway.
- **A database of the first version that was upgraded before 26 December 2026 may name the wrong responsible person** for a handoff that was accepted, escalated and resolved in the first version: the sender, not the receiver. The upgrade is right now, but it does not go over old upgrades again.
- **An upgrade that was cut off before 25 December 2026 stays broken.** Since then the whole upgrade is one step, done or not done. A database that an earlier version left half upgraded ("table ... already exists") has to be replaced by the copy made before.
- **Going back to an older database version loses data:** names, allergy status, severity, and tasks that were offered, refused or queried, which come back as accepted. Who is responsible stays the same. Copy the file before upgrading.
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
- **The consent form does not say that the reason typed for an override is kept.** It is free text and it is in the export. Add a sentence to `study/consent.html`, or tell people, before anybody takes part.
- **Whoever can open the files of this computer can read the study database.** It is not encrypted. It holds no name.
- **Deleting rewrites the database file.** Copies made by a backup or by an earlier export are not reached.

## Not tested
PostgreSQL (including the upgrade and downgrade of the database to and from typed answers and questions, and searching for names with accents), several server processes at once, browsers other than Edge, and screen readers. Load is tested on SQLite with one server process (`python -m experiments.load_test`).
