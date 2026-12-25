# Five-minute demo

For the examiners. All people and patients are invented. `web/e2e/demo.spec.ts` clicks through these steps on fresh demo data, so the script and the app stay the same. The five minutes are a plan: the clicks take under half a minute by machine, and nobody has timed them with the talking.

## Before they come in

1. Start the app on a **new** database, or the steps below have been used up already. In PowerShell, from the project folder:

   ```powershell
   $env:DATABASE_URL = "sqlite:///$($env:TEMP -replace '\\','/')/demo-$(Get-Date -Format HHmmss).db"
   $env:SECRET_KEY = .venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
   .venv\Scripts\python main.py --demo
   ```

   Close any other copy of the app first, or add `--port 8010`. The first start after a change builds the web app and takes longer.
2. Open http://127.0.0.1:8000 in a normal window and choose **Meera Iyer, Doctor**. She sends.
3. Open the same address in a private window (Ctrl+Shift+N) and choose **Rohan Kapadia, Doctor**. He receives. One browser window holds one person, so it has to be a private one.
4. Put the windows side by side, and keep the answers at the end of this page at hand.

## The demo

| Time | Who | Do | Say |
|---|---|---|---|
| 0:00 | Meera | Show **Needs you now**. | In many handoffs the message is sent and nobody can tell whether it arrived. Here a handoff moves it only when the receiver has passed a short check, or has used an override that is logged. An administrator can also move it, with a reason, and that is logged too. |
| 0:20 | Meera | **Edit draft** for Synthetic Patient One. Point at "Nothing stops sending". Choose **Send for review**. | Fixed rules look for gaps before sending. There is no AI in the app. Meera is still responsible. |
| 0:50 | Rohan | Reload the page. Two handoffs wait. | He sees who, how ill and by when. The rest says "Open the handoff to read it", because our own tests showed that the check could be passed from the lists. |
| 1:10 | Rohan | **Read handoff** for Synthetic Patient Two. Give them ten seconds to read it. **Start the check**. | The handoff is now hidden, in the lists and in other tabs too. |
| 1:40 | Rohan | Miss the first question: **I am not sure**, or any wrong option. | He sees the line he missed, in the words of the sender. |
| 2:00 | Rohan | **Continue**, and answer until it says **Check not passed**. | Every first answer has to be right. He has two attempts left. |
| 2:30 | Rohan | **Read the handoff again**, then **Start the check** and answer from the list below until **Check passed**. | These are other questions than before where the handoff has enough facts. Names and doses are typed. A small spelling mistake passes, another medicine does not. |
| 3:20 | Rohan | **Go to the handoff to accept**. Choose **Accept** on both tasks, then **Accept handoff**. Point at the bar on top. | Now it moves: "Handed over" for Meera, "Responsible now" for Rohan. The history shows both checks. |
| 3:50 | Rohan | **Home**, **Read handoff** for Synthetic Patient One, **Emergency override**. Type a reason of at least 10 characters, such as "The patient is on the way to theatre". **Override and accept**. | Care must never wait for a quiz. The override works at any time, and it is recorded and shown to the sender. |
| 4:20 | Meera | **Missed facts**. | Meera sees what kind of fact was missed. She does not see who missed it. |
| 4:40 | | Stop. | It is a prototype on invented data. The check shows that somebody could recall selected facts, not that they understood them, and it can still be gamed. The README has the numbers, the poor ones as well. |

## Every answer for Synthetic Patient Two

The questions are drawn at random, so any of these can come. A time has to be entered as the handoff shows it: note the date and time of "Repeat full blood count" and of the follow-up deadline while reading.

| Question | Answer |
|---|---|
| Which medication is to be started? | Metronidazole |
| Which medication is to be stopped? | Ibuprofen |
| What dose of Metronidazole is written? | 500, mg |
| By which route is Metronidazole to be given? | IV |
| How often is Metronidazole to be given? | 8 hourly |
| What is the planned change for Metronidazole? / for Ibuprofen? | Start / Stop |
| What is this patient recorded as allergic to? | Penicillin |
| What reaction / what severity is recorded for the Penicillin allergy? | Rash / Not recorded |
| In the contingency plan, what should be done if "Temperature above 38.5 C"? | Take blood cultures and call the registrar |
| Which situation is written for "Take blood cultures and call the registrar"? | Temperature above 38.5 C |
| Which test is still pending? | Repeat full blood count |
| When is it due? | As the handoff shows it, two days after the app was started |
| Who owns it? | Meera Iyer |
| How ill is the patient? Which priority? | Watcher. High |
| What is the allergy status? How many allergies? | Allergies recorded. 1 |
| When is the follow-up deadline? | As the handoff shows it, three days after the app was started |

## If something goes wrong

- **The check failed by accident:** start it again. There are three attempts, and the override always works.
- **"Synthetic Patient One" is not in Rohan's list:** reload the page.
- **Meera is signed in in both windows:** the second window is not a private one.
- **Everything has been used up:** stop the app with Ctrl+C and start it with the three lines above. They make a new database.

## Questions that will come

- **Does it make patients safer?** Not tested. No patient, nurse or doctor has used it.
- **Can the check be passed without reading?** Yes, and often. We had aimed for under 1% of single checks for an attacker who never opens the handoff. In our simulation the best one passes 12 to 18% of first checks, and an attacker who uses all attempts nearly always gets through. It was 54 to 68% while the lists showed the summary before a handoff was opened, so they no longer do. See "What does the receiver check do?" in the README.
- **Is it allowed in a hospital in India?** We do not claim that. `docs/DPDP_MAPPING.md` lists what is missing.
