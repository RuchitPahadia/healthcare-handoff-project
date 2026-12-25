# DPDP Rules, 2025: what the app has and what is missing

Checked on 25 December 2026 against the code at commit `9100e1f`, by reading it, and again that evening against the branch `final-audit`, with Rules 3 to 5 and 9 to 16 added. The three gaps marked *Closed* have tests. **The app does not comply with these Rules, and this page does not say it does.** It is not legal advice.

## Source

- **The Rules:** Digital Personal Data Protection Rules, 2025, G.S.R. 846(E), Gazette of India, Extraordinary, Part II, Section 3, Sub-section (i), dated 13 November 2025. [MeitY's copy](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf).
- **A correction:** G.S.R. 892(E), dated 10 December 2025, fixes some wording and does not change the period below. [MeitY's copy](https://www.meity.gov.in/static/uploads/2025/12/3c7ebbae0e5456f493f486e6845df86b.pdf).
- We read Rules 1 and 3 to 16, the Third, Fourth and Seventh Schedules and the correction in the English text. We did not read the Act of 2023, so rows that depend on it say so.
- **Not verified:** whether anything after December 2025 changed these Rules. The ministry's list pages refused our requests.

## When the Rules start

Rule 1 names no date. Rules 1, 2 and 17 to 21 came into force on the day of publication, and Rule 4 follows one year after it. Rules 3, 5 to 16, 22 and 23 "shall come into force eighteen months after the date of publication" (Rule 1(4)).

The ministry's copy carries two dates. The page heading says 13 November 2025. The e-Gazette number (`CG-DL-E-14112025-267650`) and the digital signature say 14 November 2025. Eighteen months give **13 May 2027** from the first and **14 May 2027** from the second. The plan's date, 13 May 2027, is the earlier of the two. Which one is the legal date of publication is not verified, so plan for 13 May.

## Who would have these duties

A hospital that used such an app for real patients would be the Data Fiduciary, the one who must meet these rules (this is not legal advice); this final-year project holds only invented data about invented people, so it has no such duties today.

## The table

"Partly" means that some code serves the rule and something it asks for is absent. A row that names no code says "Missing".

### Rule 6: reasonable security safeguards

| Rule | What it asks, in our words | Code that meets it | What is missing | Status |
|---|---|---|---|---|
| 6(1)(a) | Protect the data itself, for example by encrypting, hiding or masking it, or by putting tokens in its place. | `hash_password` in `app/utils.py` (bcrypt, passwords only). `NoStore` in `app/middleware.py` tells browsers to keep no copy of API answers. `keep_queries_out_of_logs` in `app/log_privacy.py` cuts search words from the server's log. `make_engine` in `app/db/database.py` keeps query values out of database logs and errors. | No encryption at rest: patient name, record number, date of birth and clinical text are plain in the SQLite file (`app/models/patient.py`), and again in the audit rows. No TLS: `main` in `main.py` starts plain HTTP, on 127.0.0.1 unless told otherwise. No masking or tokens. A name typed in a search stays in the browser's history. | Partly |
| 6(1)(b) | Control who can use the computers and systems that hold the data. | `get_current_user` and `require_role` in `app/dependencies.py`. The `require_*` and `visible_*` functions in `app/policy.py`: a nurse or intern sees the patients of their own ward and those they created or meet in a handoff. `ensure_not_locked` in `app/api/check_lock.py`. `login` in `app/auth/routes.py` with `Window` in `app/auth/throttle.py`. `is_strong_password` in `app/auth/passwords.py`. `Settings._load_secret_key` in `app/config.py`. | Anyone can sign up as an intern or nurse. Any signed-in user can list all active staff (`list_users` in `app/api/v1/users.py`). No second factor. No sign-out on the server: a copied token works until it expires (one hour by default). Whoever can read the computer's files can read the database. See also `docs/KNOWN_ISSUES.md`, Security. | Partly |
| 6(1)(c) | Be able to see who accessed the data, through logs, monitoring and review, so that misuse is found, looked into and fixed. | `AuditService.log_action` in `app/services/audit_service.py` records changes, with who and when, in `audit_logs`. `get_history` in `app/api/v1/history.py` shows part of it for one handoff. The web server's access log lists requests. | **Reading** a patient or handoff is not recorded in the audit log. One kind of reading is: the first time a receiver opens each version of a handoff is stored in `handoff_openings` (`app/api/openings.py`), for the lists and not for review. Sign-ins are not recorded there either; a refused one is only a line in the server's log. The access log names no user. There is no screen or route to review the audit log, no monitoring and no alert. | Partly |
| 6(1)(d) | Be able to carry on if data is destroyed, lost or changed, for example with backups. | `unit_of_work` in `app/db/unit_of_work.py` saves a change and its audit row together or not at all. This protects against half-saved changes, not against loss. | **Missing:** backups, a restore procedure and a test of one. | Missing |
| 6(1)(e) | Keep the logs and the data for one year, unless another law says otherwise, to find and look into unauthorised access and to carry on after it. | Nothing in the app deletes audit rows or patients (`AuditLog` in `app/models/audit_log.py`; there is no delete route). | No stated retention period. The server's log goes only to the console (`logging.basicConfig` in `app/main.py`), so it is lost when the window closes. No backup, so one lost file loses every row. The app refuses to change a row of the audit log, but the database does not. | Partly |
| 6(1)(f) | Where someone else processes the data for you, the contract must require safeguards. | Missing (this is a contract, not code). | No processor and no contract today. Any hosting provider would need one. | Missing |
| 6(1)(g) | Technical and organisational measures that make sure the safeguards are really followed. | The tests, for example `tests/test_authorisation_matrix.py`, `tests/test_locked_lists.py`, `tests/test_log_privacy.py`, `tests/test_no_store.py` and `tests/test_secret_and_log_regressions.py`. `docs/KNOWN_ISSUES.md` lists known gaps. | No security policy, no named person, no regular review of access or logs, no incident plan. | Partly |

### Rule 7: a personal data breach

Nothing in the app detects a breach, records one or tells anyone about one. The limit on sign-in attempts (`app/auth/throttle.py`) slows password guessing but writes nothing down. Patients are not users and their records have no contact field (`app/models/patient.py`), so the app could not reach them. Staff are data principals too (the app holds their name, email and password hash).

| Rule | What it asks, in our words | Code that meets it | What is missing | Status |
|---|---|---|---|---|
| 7(1), opening words | Once aware of a breach, tell each affected person without delay, plainly, through their account or another way they registered. | Missing | Finding out, a list of who is affected, and a way to send. | Missing |
| 7(1)(a) | Tell them what happened: its nature, size and time. | Missing | A notice and the records to fill it. | Missing |
| 7(1)(b) | Tell them what it may mean for them. | Missing | As above. | Missing |
| 7(1)(c) | Tell them what is being done to reduce the risk. | Missing | As above. | Missing |
| 7(1)(d) | Tell them what they can do to protect themselves. | Missing | As above. | Missing |
| 7(1)(e) | Give a business contact who can answer their questions. | Missing | A named contact. | Missing |
| 7(2)(a) | Tell the Data Protection Board without delay what happened, where, when and the likely effect. | Missing | A procedure and a person responsible. | Missing |
| 7(2)(b) | Within 72 hours of becoming aware (longer only if the Board agrees to a written request), send: (i) updated detail; (ii) the facts and causes; (iii) steps to reduce the risk; (iv) what is known about who did it; (v) steps against a repeat; (vi) a report on what the affected people were told. | Missing | A procedure, and logs good enough to answer (ii) and (iv): see 6(1)(c). | Missing |

### Rule 8: keeping and erasing data

| Rule | What it asks, in our words | Code that meets it | What is missing | Status |
|---|---|---|---|---|
| 8(1) | The classes of organisation in the Third Schedule must erase a person's data after a set time without contact, unless a law requires keeping it. | Missing | The Schedule lists large e-commerce, online gaming and social media services. As we read it, a hospital is not among them. | Not applicable as listed |
| 8(2) | Those organisations must warn the person at least 48 hours before erasing. | Missing | As for 8(1). | Not applicable as listed |
| 8(3) | Every Data Fiduciary keeps the data, traffic data and processing logs for at least a year from the processing, for the purposes in the Seventh Schedule (State and government requests), then erases them unless a law or the government requires longer. | Nothing in the app deletes patients or audit rows. `HandoffFactRepository.replace` in `app/repositories/fact_repo.py` removes replaced facts, and `update_handoff` in `app/services/handoff_service.py` writes the old and new ones to the audit log. | Erasure after the period: there is no route or job that erases a patient. Server and traffic logs are not kept (see 6(1)(e)). Deleting a patient row alone would not be erasure, because audit rows hold copies (`create_patient` in `app/api/v1/patients.py` stores the whole record). No rule for other laws that require keeping medical records; we did not check them. | Partly |

### Rules 3 to 5 and 9 to 16

| Rule | What it asks, in our words | Code that meets it | What is missing | Status |
|---|---|---|---|---|
| 3 | A notice that can be understood on its own: an itemised list of the data, the purpose, and a link to withdraw consent, use one's rights and complain to the Board. | Missing | A notice to patients and staff. Whether a hospital needs consent for treatment, or may rely on another ground, is a question about the Act, which we did not read. | Missing |
| 4 | Conditions and duties of Consent Managers. | Missing | We read it as not meant for a hospital or this app. | Not applicable as we read it |
| 5 | Standards for the State when it gives a subsidy, benefit or service (Second Schedule). | Missing | It could concern a government hospital. Not checked. | Not verified |
| 9 | Publish who answers questions about the processing, on the website or app and in every reply about rights. | Missing | A named contact and a place for it. The page footer names nobody. | Missing |
| 10, 12 | Verifiable consent of a parent before a child's data is processed. The Fourth Schedule, Part A, takes clinical establishments and healthcare professionals out of section 9(1) and (3) of the Act, as far as health services to the child need it. | Missing | The app keeps a date of birth and does nothing with it. Whether the exemption covers a hospital's use of such an app is a legal question. | Not verified |
| 11 | Check that a guardian of a person with a disability was properly appointed, where consent comes from one. | Missing | There is no consent and no guardian in the app. | Missing |
| 13 | Further duties of a Significant Data Fiduciary: a yearly impact assessment and audit, and a report to the Board. | Missing | Only for those the government names. Whether a hospital is one is not known. | Not verified |
| 14 | Say how a person can use their rights, and answer grievances within a published period of at most 90 days. | Missing | A way to ask for, correct or erase one's data. A patient has no account. Staff cannot change their own name (`docs/KNOWN_ISSUES.md`). | Missing |
| 15 | Transfer abroad only under conditions the government may set. | `main.py` serves on this computer, and the app sends nothing elsewhere. The page `/api/docs` loads a script from a public server, without data of the app. | A decision about hosting. | No transfer today |
| 16 | Research may be exempt if it keeps to the Second Schedule. | Study mode (`app/study/`) stores no name and no date in its export. | We did not check the study against the Second Schedule. It uses invented patients, but its participants are real people. | Not verified |

## Do the logs hold a patient's name?

We read every logger call in `app/`, the logging set-up in `migrations/env.py` and the filter on the access log.

- **Search words:** the search box sends patient names in the address. `keep_queries_out_of_logs` cuts everything after `?` in the web server's two loggers, and `tests/test_log_privacy.py` covers it. A proxy in front of the app would still log them.
- **Logger calls:** none passes a patient's name on purpose. They record a handoff id, a warning about the secret key, start and stop, and the email of a demo **staff** account (`sign_in` in `app/auth/demo.py`).
- **A crash:** closed on 25 December. The text of an error could carry what somebody typed, and both the app and the web server logged it. Now the log shows the kind of error, the file and the line, but not its text (`crash_without_text` in `app/log_privacy.py`). A test starts a real server, makes it crash with an invented name, and looks for the name in what it printed. The test failed before the change.
- **Paths:** they carry record ids, which are random for records made in the app. Demo patients have ids built from their invented record number (`_patient` in `app/seed.py`).

## Gaps that are a few lines of code

1. *Closed:* the kind of a crash and where it happened are logged without the exception's text, in both places that log it.
2. *Closed:* a refused sign-in writes a line with the id of the account, or "no such account", and never what was typed (`login` in `app/auth/routes.py`). Putting sign-ins in the audit log is more work: it needs a new audit action, its own transaction and perhaps a migration.
3. Let `main.py` take a TLS certificate and key and pass them to the web server.
4. *Closed:* the app refuses to change or delete a row of the audit log (`_refuse` in `app/models/audit_log.py`). Somebody with the database file, or a bulk statement in new code, still can.
5. Write the server's log to a file, and say how long it is kept.

Reading records, review of the audit log, encryption at rest, backups with a tested restore, erasure and breach handling are more than a few lines. None is claimed.
