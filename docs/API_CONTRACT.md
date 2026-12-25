# API contract

Shared by the backend and web lanes. Change it here first, then in code.

## Serving
- `python main.py` serves everything on one port (default 8000): the API under `/api`, the built web app at `/`.
- Inside the code the API app (`app.main:app`) has no `/api` prefix, so tests call `/handoffs`. `main.py` mounts it at `/api`.
- The web client always calls `/api/...`. In development Vite proxies `/api` to port 8000 and strips the prefix.

## Conventions
- Every answer of the API, refusals and errors included, has `Cache-Control: no-store`. The files of the web app keep their own caching.
- Times: stored as naive UTC. Requests may send any ISO 8601 offset; the server converts to UTC. A value with no offset is read as UTC. **Every datetime in a response ends in `Z`.** The web app converts `datetime-local` values with `new Date(v).toISOString()`.
- Errors: `{"error": CODE, "message": text, "details"?: object}`.
  401 = not signed in, invalid token, or inactive user. 403 = signed in but not allowed. 404 = not found. 409 = state or version conflict. 422 = invalid body. 413 `REQUEST_TOO_LARGE` = a body over 1,000,000 bytes (`MAX_BODY_BYTES`).
- A field the call does not take is 422, on patients, handoffs (also their action bodies), tasks and checks. Spaces around a text are dropped, and do not make it new content. A text made only of combining marks has no visible character.
- Abuse limits, counted per server process: after 10 failed logins for one account from one address, or 50 from one address, within 5 minutes, and after 20 signups from one address within an hour, the answer is 429 `TOO_MANY_ATTEMPTS` with `Retry-After`. The address is the one the connection comes from: `X-Forwarded-For` is not believed, so behind a proxy everybody shares one address.
- `/docs`, `/redoc` and `/openapi.json` exist only in development (`DEBUG=True` or a SQLite database).
- Lists: `{"total": int, "limit": int, "offset": int, "items": [...]}`; query `limit` (1-100, default 50), `offset` (0 to 2^63-1).
- Concurrency: handoffs and items carry an integer `version`. Every write is compare-and-swap. Mutating bodies accept optional `expected_version`; if it is stale the answer is 409 `VERSION_CONFLICT` with `details.current_version` (null while a check hides the handoff). Any change to an item also bumps its parent handoff's version. An accept with `override: true` during the caller's own check pays no attention to `expected_version`: refusing it would say how many tasks and edits the hidden handoff has had.

## Auth and users
| Call | Who | Notes |
|---|---|---|
| `POST /auth/signup` `{email, password, role, display_name?}` | anyone | password >= 12 chars with 1 uppercase, 1 digit, 1 special, and at most 72 bytes in UTF-8. Emails are stored in lower case and matched ignoring case. `role` may be `intern` or `nurse` only (default `intern`). `doctor` or `admin` gives 403 `ROLE_NOT_SELF_ASSIGNABLE`. `display_name`: 1 to 100 characters with a letter, without `@`, brackets or invisible characters, and without Latin letters mixed with those of another alphabet, else 422; left out, it is the part of the email before the @, which must then follow the same rule. |
| `POST /auth/login` `{email, password}` | anyone | `{access_token, token_type, expires_in, user: {id, email, display_name, role, is_active, created_at}}`. The web app uses `user` from here and never decodes the token. |
| `GET /auth/me` | signed in | the same `user` object |
| `GET /users?q=&limit=&offset=` | signed in | list of `{id, email, name, role}` for active users, for the assignee picker, by name. `q` looks in names and emails |
| `PATCH /users/{id}` `{role?, is_active?}` | admin | returns the `user` object; audited; the last active admin cannot be demoted or deactivated (409 `LAST_ADMIN`) |

A login password over 72 bytes is refused like a wrong one (401), and over 1024 characters is 422. `q` is at most 255 characters. An admin who is demoted or deactivated while their `PATCH` is running gets 403.

### Demo sign-in
Only when the app was started as `python main.py --demo` and listens on `127.0.0.1`, `::1` or `localhost`. Otherwise, and in `app.main:app`, these addresses do not exist. No environment variable or setting turns them on.
| Call | Answer |
|---|---|
| `GET /demo/people` | `{"items": [{email, name, role}]}`: the demo accounts of `app/seed.py` that exist and are active |
| `POST /demo/sign-in` `{email}` | the same body as `POST /auth/login`, without a password |

Both answer 404 `NOT_FOUND`, like an unknown address, to a client that is not on this computer, to a request that a proxy passed on (it has a `Forwarded`, `X-Forwarded-For`, `X-Forwarded-Host` or `X-Real-IP` header) and to a `Host` header other than `localhost`, `127.0.0.1` or `[::1]` (with or without a port). `sign-in` answers that same 404 for any address that is not an active demo account, whether or not an account has it; case is ignored. Every sign-in is written to the server log with the email.

The role and active flag are read from the database on every request, never trusted from the token.

`python main.py` upgrades the database with Alembic before it starts. A database that has the application's tables but no Alembic revision is refused with a message and left unchanged. With `--demo`, demo accounts that already exist are kept and the server starts.

After `alembic upgrade head`, `python -m app.seed admin --email X` creates the first admin (password from `SEED_ADMIN_PASSWORD` or a hidden prompt), and `python -m app.seed demo [--force]` creates synthetic demo data and prints its random passwords once (`--force` is needed for a database that is not SQLite).

Receivers and task assignees (create and update): an unknown id is 404 `USER_NOT_FOUND`. An inactive receiver, or one who is the sender, is 422 `INVALID_RECEIVER`; an inactive task assignee is 422 `INVALID_ASSIGNEE`. A task may be assigned to the sender.

### Names
Every email in a handoff or task has a name beside it: `created_by_name`, `assigned_to_name`, `responsible_name`, `owner_name`, `returned.by_name`, `escalation.by_name`. These, `name` in `GET /users` and the people in a receiver check come from one function (`app/services/people.py`), so the page and the check use the same words. Show them unchanged. If two accounts have names that read the same, active or not, both get their role added, as in "Meera Iyer (nurse)", and their address if the role is the same too. `display_name` is what the person typed and does not tell namesakes apart.

## Patients
A duplicate MRN is 409 `MRN_ALREADY_EXISTS`. Spaces around an MRN or a name are dropped, and neither may be without a visible character (422).

Patient: `{id, mrn, name, date_of_birth, created_by, created_at, updated_at}`; `date_of_birth` may be null.

| Call | Who |
|---|---|
| `GET /patients?q=` | list, scoped; see Searching, filtering and order |
| `POST /patients` `{mrn, name, date_of_birth?}` | doctor, admin; nurse and intern with a ward, see Wards |
| `GET /patients/{id}` | scoped, else 403 |

Scope: admin sees all. Others see patients they created, or that appear in a handoff they sent, received or have a task in.

## Handoffs
| Call | Who |
|---|---|
| `GET /handoffs?status=&role=&sort=&q=&patient_id=` | list, scoped: sender, receiver, task owner, admin; see Searching, filtering and order |
| `POST /handoffs` | doctor, admin; nurse and intern for a patient of their ward, see Wards; must have access to the patient; the receiver must be an active user and not the sender |
| `GET /handoffs/{id}` | sender, receiver, admin |
| `PATCH /handoffs/{id}` | sender, DRAFT only, partial body: a field left out is kept, null clears `pending_tests`, `medication_changes` or `additional_notes` and is 422 for the other fields; `patient_id` cannot be changed |
| `POST /handoffs/{id}/submit` | sender; DRAFT to PENDING_REVIEW; runs the readiness gate (409 `HANDOFF_NOT_READY`, `details.failures`) |
| `POST /handoffs/{id}/readiness-check` | sender, receiver, admin |
| `POST /handoffs/{id}/accept` | receiver only; PENDING_REVIEW only |
| `POST /handoffs/{id}/escalate` `{reason}` | sender, receiver, admin; never from COMPLETED (409) |
| `POST /handoffs/{id}/resolve-escalation` `{action_taken}` | sender, receiver, admin; ESCALATED to PENDING_REVIEW |
| `POST /handoffs/{id}/complete` | sender, receiver, admin; ACCEPTED only; 409 `OPEN_ITEMS` with `details.item_ids` while any item is not COMPLETED |

Status changes: DRAFT to PENDING_REVIEW (submit), PENDING_REVIEW to ACCEPTED (accept), ACCEPTED to COMPLETED (complete), PENDING_REVIEW or ACCEPTED to ESCALATED (escalate), ESCALATED to PENDING_REVIEW (resolve). COMPLETED is final. Anything else is 409 `INVALID_STATE_TRANSITION`. Escalating a handoff that is already ESCALATED, or a draft, is 409 `INVALID_STATE_TRANSITION`. Returning to PENDING_REVIEW or DRAFT clears `accepted_at`.

Resolve always returns to PENDING_REVIEW, where the receiver must accept again.

Nothing escalates by itself: no scheduler runs, so an overdue task or deadline changes no status.

The readiness gate also fails when the receiver's account is not active. `is_ready` is false in DRAFT (return sets it back); afterwards it is updated on submit and every item change, not on accept or resolve. It does not change by itself when a deadline passes or an account is deactivated, so use readiness-check for the current answer.

Replacing the receiver of a draft offers every open task to the new one. Nobody owns a task by that, and no REASSIGN is recorded. `reason` and `action_taken` are trimmed and must then be 1-255 characters.

submit, accept, resolve-escalation, complete and PATCH return the handoff; escalate returns `{escalation_event, handoff_status}`.

Handoff: `id, patient_id, patient_name, patient_mrn, created_by, created_by_email, assigned_to, assigned_to_email, status, priority, is_ready, diagnosis_summary, pending_tests, medication_changes, follow_up_deadline, additional_notes, version, created_at, updated_at, sent_at, accepted_at, completed_at`.
`sent_at` is the time of the latest submit (from the audit log), null while the status is DRAFT.
`status`: DRAFT, PENDING_REVIEW, ACCEPTED, COMPLETED, ESCALATED. `priority`: LOW, MEDIUM, HIGH, CRITICAL.

## Items (tasks)
| Call | Who |
|---|---|
| `GET /handoffs/{id}/items` | sender, receiver, admin: `{handoff_id, item_count, items: [...]}`; a task owner who is none of these gets only their own tasks, and `item_count` counts those |
| `POST /handoffs/{id}/items` | sender, receiver, admin; only in DRAFT and ACCEPTED (else 409) |
| `GET /handoffs/{id}/items/{item_id}` | sender, receiver, admin, the item's assignee |
| `PATCH /handoffs/{id}/items/{item_id}` `{status?, description?, due_date?, expected_version?}` | same as above, but only sender, receiver and admin may send `description` or `due_date`; never when COMPLETED (409) |

Lists are newest first. A task owner who is not the sender or receiver sees the handoff in the list but cannot open it with `GET /handoffs/{id}`.

An entry of `GET /handoffs` has every field of the handoff except its content: no `facts`, `allergy_status`, `medication_changes`, `pending_tests`, `additional_notes` or `acknowledged_warnings`. Those come from `GET /handoffs/{id}` and from the calls under it that return the handoff. The readiness check and a question about a line can also name a fact. For somebody who only owns a task there, `returned`, `escalation` and `override` are null too, because their reasons can hold clinical text.

Item: `id, handoff_id, title, description, item_type, assigned_to, assigned_to_email, due_date, status, version, created_at, updated_at, completed_at`.
An item moves freely between the three statuses while its handoff is not COMPLETED; reopening clears `completed_at`, and a later completion sets a new time. Sending COMPLETED to an already completed item keeps the original time. An unknown status is 422.

`PATCH` needs at least one of `status`, `description` and `due_date`; a field left out is kept, null is 422, and `due_date` must be in the future. This is how a task that blocks the readiness gate is corrected.

`item_type`: LAB_TEST, MEDICATION, FOLLOW_UP, MONITORING, CONSULTATION, OTHER. `status`: OPEN, IN_PROGRESS, COMPLETED.

---

# Phase 4 (replaces the above where they differ)

## Handoff: new fields
`illness_severity` (STABLE, WATCHER, UNSTABLE or null), `allergy_status` (UNKNOWN, NONE_KNOWN, HAS_ALLERGIES), `facts: [{id, kind, payload}]`, `responsible_id`, `responsible_email`, `content_version`, `acknowledged_warnings: [{code, field, reason, user_id, at}]`,
`check: {open_check_id | null, passed: bool, failed_count, void_count, attempts_left}` (about the current content),
`override: {reason, at, skipped: [...]} | null` (the last override; it stays after later accepts and returns),
`returned: {reason, at, by_email} | null` (the latest return, only while DRAFT),
`escalation: {reason, action_taken, at, by_email} | null` (the latest escalation, only while ESCALATED; `action_taken` is the text recorded with the escalation itself, not the one of resolving it, and is null when a person escalated in the app; `by_email` is null when the system escalated).
- `check.passed` is true after a passed check on the current content, also once the accept has used it up, for as long as the handoff stays accepted (`accepted_at` set), except when the present accept is an override that skipped the check. Resolving an escalation clears `accepted_at`: `passed` is then false and a new check is needed.
- `returned` and `escalation`, like every other field, are not in the reduced entry of a receiver with an open check.
- `POST /handoffs` and `PATCH /handoffs/{id}` (sender, DRAFT) accept `illness_severity`, `allergy_status` and `facts: [{kind, payload}]`. Sending `facts` replaces the whole list.
- Access: sender, receiver, `responsible_id`, admin.

Payloads: MEDICATION `{drug, action: START|STOP|INCREASE|DECREASE|HOLD, dose?, route?, frequency?, reason?}`; ALLERGY `{substance, reaction?, severity?: MILD|MODERATE|SEVERE}`; CONTINGENCY `{condition, action}`.

## Gate
Finding: `{code, level: BLOCK|WARN, field, message, fix}`. `field` looks like `summary`, `facts[<fact id>].dose` or `items[<item id>].due_date`.
- `POST /handoffs/{id}/readiness-check` -> `{handoff_id, is_ready, blocks: [Finding], warnings: [Finding], checked_at}`. `is_ready` means no blocks.
- `POST /handoffs/{id}/submit` `{acknowledgements: [{code, field, reason}], expected_version?}`. 409 `HANDOFF_NOT_READY` with `details.blocks`; 409 `WARNINGS_NOT_ACKNOWLEDGED` with `details.warnings`. A reason has at least 5 characters.

## Handoff actions
| Call | Who, when |
|---|---|
| `POST /handoffs/{id}/return` `{reason}` | sender or receiver; PENDING_REVIEW to DRAFT |
| `POST /handoffs/{id}/accept` `{expected_version?, override?: bool, reason?}` | receiver. Normal: PENDING_REVIEW, all tasks decided, passed check. 409 `CHECK_REQUIRED` or `UNDECIDED_TASKS` (`details.item_ids`). Override: PENDING_REVIEW or ESCALATED, `reason` at least 10 visible characters |
| `POST /handoffs/{id}/escalate` `{reason}` | sender, receiver, responsible, admin; PENDING_REVIEW or ACCEPTED only |
| `POST /handoffs/{id}/reassign` `{to, reason}` | admin; moves responsibility and that person's open tasks |
| `GET /handoffs/{id}/history` | sender, receiver, responsible, admin; 423 while the caller's own check is open; see History |

## History
`GET /handoffs/{id}/history` -> `{"items": [{at, event, by_name, to_name, seconds}]}`, oldest first, from the audit log. An unknown id is 404.
`event`: CREATED, SENT, QUESTION_ASKED, QUESTION_ANSWERED, RETURNED, CHECK_FAILED, CHECK_PASSED, ACCEPTED, ACCEPTED_BY_OVERRIDE, ESCALATED, ESCALATION_RESOLVED, REASSIGNED, COMPLETED. Nothing else is listed: no edits, no tasks, no check starts and no voided checks. Entries written at the same moment come in the order of this list.
`by_name` is null if the system did it or nobody is recorded. `to_name` is the new responsible person for REASSIGNED and null otherwise. `seconds` is the time of a finished check, see Time per check; null for every other entry. No reason, note, question or value of any record is in the answer.

## Tasks
Item: `assigned_to` and `assigned_to_email` are replaced by `owner_id, owner_email, proposed_to, transfer_state (NONE|PROPOSED|ACCEPTED|DECLINED|QUERIED), pending_decision (ACCEPT|DECLINE|QUERY|null), transfer_note, reply_note`. `POST .../items` no longer takes an assignee: the creator owns the task, and in a draft it is proposed to the receiver. The receiver cannot add tasks to a draft (403): a replaced receiver must not keep access through a task of their own.
| Call | Who, when |
|---|---|
| `POST /handoffs/{id}/items/{item_id}/decision` `{decision: ACCEPT|DECLINE|QUERY, note?}` | the person it is proposed to. In PENDING_REVIEW it is recorded and can be changed until accepting; after acceptance it takes effect at once, and a second decision by the same person on that task is 409 `INVALID_STATE_TRANSITION`. DECLINE and QUERY need a note |
| `POST .../reply` `{note}` | the owner, on a QUERIED task; proposes it again |
| `POST .../propose` | the owner, after acceptance; proposes it to the other party |
| `POST .../reassign` `{to, reason}` | admin |
| `PATCH .../items/{item_id}` `{status}` | the owner or an admin; from ACCEPTED on |
| `PATCH .../items/{item_id}` `{title?, description?, item_type?, due_date?}` | the sender, DRAFT only; corrects a task and bumps `content_version` |
| `GET /me/tasks` | open tasks I own, or that are proposed to me, and questions to me (see Ask the sender): `{owned: [...], proposed: [...], questions: [...]}`, the tasks each with `handoff_id` and `patient_name` |

## Receiver check
| Call | Answer |
|---|---|
| `POST /handoffs/{id}/checks` `{timezone?}` | receiver, PENDING_REVIEW. Starts a check or returns the open or passed one: **Check**. The body is optional; see Times in a check. 409 `CHECK_ATTEMPTS_USED` after 3 failures on this content |
| `GET /checks/{check_id}` | **Check** |
| `POST /checks/{check_id}/answers` `{question_id, ...}`, see Exact answers | `{correct: bool, source_line: string or null, check: Check}`; `source_line` only when wrong |
| `POST /checks/{check_id}/reopen` | **Check** with status VOID, or FAILED (uses up an attempt) if a first answer in it was already wrong or the receiver has already had 2 VOID reopens on this content |
| `GET /me/missed-facts` | `{total_checks, by_kind: [{kind, field, asked, missed}], time: {checks, median_seconds}}` for handoffs I sent; `by_kind` counts first answers only; `time`: see Time per check |

**Check**: `{id, handoff_id, status: OPEN|PASSED|FAILED|VOID|CONSUMED, asked, budget, question: {id, prompt, is_follow_up, answer_type, options: [{id, text}], units, timezone} | null, attempts_left}`; see Exact answers. `attempts_left` is null while the check is OPEN, and afterwards how many more may fail on this content: the page of a finished check must not load the handoff to say it. In a choice "I am not sure" is always the last option.

An escalation ends an open check (VOID). An accept with an override ends it as FAILED, which uses up an attempt. The receiver is never asked about tasks they added themselves after an earlier accept, nor who owns a task they already hold.

### Times in a check
`timezone` is an IANA name such as `Asia/Kolkata`; the default is `UTC` and an unknown name is 422. Every time and date in that check's prompts, options and source lines is in that zone. A time is written `25 Dec 2026, 10:41 UTC+05:30` (`UTC` alone when the offset is zero), with the offset in force at that instant; a date is written `25 Dec 2026`, and a question about a date names the zone. The web app writes every time in exactly this form, in the browser's zone, and sends that zone, so that someone who read the page can recognise the answer word for word. A check that is already open or passed is returned as it was built, in its own zone.

While a check is OPEN, that user gets 423 `CHECK_IN_PROGRESS` with `details: {check_id}` from `GET /handoffs/{id}`, its items and readiness check, and the same for every other handoff of that patient; see One lock for a patient. In lists and `/me/tasks` the entry holds only `id, patient_name, status, locked: true, check_id`. `GET /handoffs` gives these in `locked`, never in `items`. In `/me/tasks` they stand first in `proposed`, the same ones as in `locked`, whether or not the caller has a task there; `owned` leaves their tasks out. No other response or error detail may show content of that handoff.

## Searching, filtering and order

`GET /handoffs` takes, besides `limit` and `offset`:

| Parameter | Meaning |
|---|---|
| `status` | may be given more than once (`status=PENDING_REVIEW&status=ESCALATED`): any of them |
| `role` | `receiver`: assigned to the caller. `sender`: created by the caller. Anything else is 422 |
| `sort` | `newest` (default): by `created_at`, then id, both descending. `urgent`: completed ones last; then UNSTABLE, WATCHER, STABLE, not set; then the nearest `follow_up_deadline`, missing ones last; then id. The order of `sickestFirst` in `web/src/utils/worklist.ts` |
| `q` | at most 200 characters: part of the patient's name or MRN, ignoring case; `%` and `_` mean themselves. Spaces around it are ignored, blank means no search |
| `patient_id` | that patient's handoffs |

The answer is `{total, limit, offset, items, locked}`. `locked` holds the reduced entry of **every** handoff the caller may see and has an open check on, ordered by id, the same on every page and for every combination of parameters. Those handoffs are taken out before anything is filtered, ordered, paged or counted: they are never in `items` or `total`.

`GET /patients` takes `q` with the same meaning.

The clients send a repeated parameter as `status=A&status=B`, not `status[]=A`, which the server ignores.

## Tasks in lists
Every task has `proposed_to_name` (see Names). Entries of `GET /me/tasks` also have `handoff_status`, `handoff_assigned_to` and `may_open`: true if the caller is its sender, receiver, responsible person or an admin, so that `GET /handoffs/{id}` opens it.

## Logs
Search words are patient names. The server's own log lines show addresses without their query string. A proxy in front of it has to do the same.

## Users
`PATCH /users/{id}` deactivating someone who owns open tasks or is responsible for an unfinished handoff: 409 `OWNS_OPEN_WORK`.

---

# Exact answers (added 25 December 2026; the lines above already point here)

## Exact answers
`question.answer_type` says what the receiver enters. The body of `POST /checks/{check_id}/answers` holds `question_id` and exactly one of these forms:

| `answer_type` | Body | Also in the question |
|---|---|---|
| `CHOICE` | `{option_id}` | `options`, "I am not sure" last |
| `NAME` | `{text}`: 1 to 200 characters | nothing |
| `DOSE` | `{amount, unit}`: `amount` is text such as "0.5"; `unit` is one of `units` | `units`: `mg, mcg, g, units, ml, mmol, puffs, tablets`, always all of them in this order |
| `TIME` | `{local_time}`: `2026-12-25T10:41`, without an offset | `timezone`: the zone of the check, in which `local_time` is read |
| `PERSON` | `{user_id}` | nothing: the page searches `GET /users`, which lists every active account and is the same for everybody |
| any but `CHOICE` | `{not_sure: true}` | counts as wrong |

- `options` and `units` are empty lists and `timezone` is null where the table does not name them.
- 422 and nothing is recorded: no form or more than one, a form that is not the one of the question (`WRONG_ANSWER_FORM`), an `amount` that is not one positive number (`UNREADABLE_AMOUNT`), a unit or time that cannot be read, an unknown option or an account that is not active (`UNKNOWN_OPTION`). These refusals never depend on the right answer and never repeat what was entered.
- What counts as right is in `docs/EVALUATION.md`, Amendments 2, 3 and 6, and in `app/domain/answers.py`. The answer is `{correct, source_line, check}` as before. It never says that an answer was nearly right, and no response, error or audit row holds the right answer or what was entered. The database keeps both, as it kept the option chosen.
- "Name another ..." asks for a second medicine, allergy or test of the same kind. It accepts any true one that was not already named or shown in this check.
- A check that was open or passed before this version keeps its questions, which are all `CHOICE`.

## One lock for a patient
While a user has an OPEN check, **every handoff of that patient** is locked for that user, whatever part they have in it: sender, receiver, task owner or admin. Below, "locked" means this.
- 423 `CHECK_IN_PROGRESS` with `details: {check_id}` from every call that names a locked handoff, reading or writing, and from `POST /handoffs` for that patient. `check_id` is the check on that handoff if there is one, else the open check on the patient. Exceptions: the calls of the check itself, and accept with `override: true`. Somebody who may not open the handoff at all gets 403, locked or not.
- `locked` in `GET /handoffs` and `proposed` in `GET /me/tasks` hold one reduced entry for each locked handoff, with that `check_id`. Several entries may share one check. Questions to the sender (below) about a locked handoff are left out.
- Starting a check while another one is open for the same patient: 423 with the `check_id` of the open one.
- Accept with an override on a locked handoff works. It ends the check on that handoff only. If the handoff is still locked afterwards by a check on another one, the answer is the reduced entry instead of the handoff.
- `GET /patients` stays as it is: it holds no handoff content.

## Ask the sender
| Call | Who, when |
|---|---|
| `POST /handoffs/{id}/questions` `{text, fact_id?}` | the receiver or the responsible person, unless they are the sender; any status but DRAFT (409 `INVALID_STATE_TRANSITION`). `text`: 1 to 500 characters. `fact_id`: a fact of this handoff, else 422 `UNKNOWN_FACT`. 201 with the **Question** |
| `GET /handoffs/{id}/questions` | sender, receiver, responsible, admin: `{items: [Question]}`, those without an answer first (oldest first), then the answered ones (newest answer first) |
| `POST /handoffs/{id}/questions/{question_id}/answer` `{text, changes_content?: bool}` | the sender, once: 409 `ALREADY_ANSWERED` afterwards. `text`: 1 to 500 characters. With `changes_content: true` a PENDING_REVIEW handoff also goes back to DRAFT in the same step, as with `return`, so that the sender corrects it and submits again; in DRAFT nothing more happens; in any other status it is 409 `INVALID_STATE_TRANSITION` and nothing is saved. Returns the **Question** |

**Question**: `{id, fact_id, about, text, asked_by_name, asked_at, answer, answered_by_name, answered_at}`. `about` is the line of the fact as it read when the question was asked (the wording of `source_line`), or null. It stays when the fact is changed later; `fact_id` may then name nothing.
- Asking and answering change no status, version or `content_version` (except the return above), and never hold up a decision, a check or an accept.
- Questions about a task use the task's own `QUERY`.
- `questions` in `GET /me/tasks`: the unanswered questions on handoffs I sent, oldest first: `{id, handoff_id, patient_name, about, text, asked_by_name, asked_at}`.
- All of it is content: 423 while locked. Audit rows: `QUESTION_ASK` and `QUESTION_ANSWER`, entity `HANDOFF_QUESTION`, with the text in `new_values`. The history shows only that it happened, when and by whom.

## Time per check
The seconds of a check run from the `asked_at` of its first question to the `answered_at` of its last, as whole seconds. Only checks answered to the end have one: not VOID ones, nor those ended by reopening, by an override or by an escalation. Reading a line shown after a miss is part of it.
- History: `seconds` on CHECK_PASSED and CHECK_FAILED, null if the check was not answered to the end.
- `GET /me/missed-facts`: `time.checks` is how many such checks there are on handoffs I sent, `time.median_seconds` their median, rounded, or null if there are none. No handoff or person is named.

## Lists before a handoff is opened
Added 25 December 2026 (`docs/EVALUATION.md`, Amendment 5). The receiver of a handoff has **opened** it once an answer of the API gave them the whole handoff as it is now: `GET /handoffs/{id}`, or an accept, return, resolve, complete or reassign that returns it. New content (`content_version`) or another receiver starts again from "not opened". The calls under the handoff that return only a part of it (`items`, `questions`, `readiness-check`), and the line shown after a missed question, do not count.

Until then, in every list (`GET /handoffs`, a Session page, `GET /me/tasks`):
- An entry has `opened: false`, and `diagnosis_summary`, `priority`, `override`, `version`, `content_version`, and the `reason` and `action_taken` of `returned` and `escalation` are null. (Every task and every edit adds one to the versions, so they would count the tasks.) Everything else is as before: patient, people, severity, deadline, status, times and the state of the check. For everybody else, and afterwards, `opened` is true.
- `proposed` in `GET /me/tasks` leaves the tasks of that handoff out. They are on the handoff's page.
- `owned` gives a task of that handoff as `{id, handoff_id, patient_name, handoff_status, unopened: true}` and nothing more. These come before the others, ordered by id. (The locked entries are in `proposed`.)

This holds for the receiver of the handoff only, an admin included. It does not depend on any filter, order or page, and no order or count uses a hidden field.

# Wards and shift handover (added 25 December 2026; replaces the above where they differ)

## Wards
A ward is `{id, name}`. An account and a patient each have at most one. Nobody has one until an admin gives it, also not after signing up.

| Call | Who | Notes |
|---|---|---|
| `GET /wards` | admin | `{items: [{id, name}]}`, by name |
| `POST /wards` `{name}` | admin | 201. 1 to 100 characters, trimmed. 409 `WARD_ALREADY_EXISTS` for the same name in any case |
| `PATCH /users/{id}` `{..., ward_id?}` | admin | a ward id, or null for none; left out: kept. 404 for an unknown ward. Audited with the old and the new ward |
| `PATCH /patients/{id}` `{ward_id}` | admin | moves the patient to a ward, or to none with null. Audited. Nothing else of a patient can be changed |
| `GET /users?ward=<id>` | that ward's own people, admin | the active accounts of one ward, in the usual shape. 403 for another ward. No list says who belongs to which ward otherwise: the search for a person in a check uses the same call |

- The `user` object of login and `GET /auth/me` gets `ward: {id, name} | null`. A patient gets `ward_id` and `ward_name`.
- A new patient gets the ward of whoever creates it, or none.

### Who may create what
| | Doctor, admin | Nurse, intern |
|---|---|---|
| See a patient | created it, meets it in a handoff, or it is in their ward; an admin all | the same |
| `POST /patients` | always | with a ward, else 403 |
| `POST /handoffs` | for a patient they may see | with a ward, and only for a patient of that ward, else 403 |

A ward gives sight of its patients (name, MRN, date of birth) and of nothing else. Handoffs stay with their sender, receiver, responsible person, task owners and admins. The ward is read from the database on every request, and again once a write holds its lock. **No ward never matches no ward:** somebody without one gets nothing from these rules, and a patient without one belongs to nobody's ward.

## Shift handover
One person hands several patients of their ward to one other person of the same ward. Each patient keeps their own handoff, with its own gate, check and acceptance. **There is no call that sends or accepts more than one.**

**Session**: `{id, ward_id, ward_name, sender_id, sender_name, receiver_id, receiver_name, started_at, ended_at, version, total, done}`. `done` counts the handoffs that are accepted (also completed), accepted with an override, or returned by the receiver. The others are drafts that were never returned, drafts that the sender pulled back, and those waiting or escalated. The last return counts. A returned handoff that is sent again is not done.

**Session page**: a Session with `items: [entry of GET /handoffs]`, `locked: [reduced entry]` and `taken_out: [{handoff_id, patient_name, patient_mrn}]`, of handoffs the reader may still see. `items` is in the order of `sort=urgent`. Locked handoffs are in `locked` only, ordered by id, and take no part in the sorting. `total` and `done` count them by the status that `locked` shows anyway.

| Call | Who | Notes |
|---|---|---|
| `GET /shift-sessions/candidates?q=&limit=&offset=` | with a ward, else 403 | `{total, limit, offset, items: [{id, name, mrn, date_of_birth, held, session_id}]}`: the patients of the caller's ward, those the caller holds first, then by name. `held`: the caller is responsible in the handoff of this patient that was accepted last, or nobody has accepted one and the caller created the patient. `session_id`: the caller's own open session that has the patient, or null |
| `POST /shift-sessions` `{receiver_id, patient_ids}` | with a ward, else 403 | 201 with the Session page. 1 to 60 different patients of that ward (403 otherwise). The receiver is active, in the same ward and not the sender (422 `INVALID_RECEIVER`). Creates the session and one empty draft for each patient in one transaction, or nothing. 409 `ALREADY_IN_SESSION` with `details.patient_ids` for patients in another open session of the sender. 423 if the sender's own check hides one of them |
| `GET /shift-sessions?open=&limit=&offset=` | signed in | `{total, limit, offset, items: [Session]}` that the caller sends or receives, newest first; an admin sees all. `open=true`: those not ended |
| `GET /shift-sessions/{id}` | its sender, its receiver, admin | Session page |
| `POST /shift-sessions/{id}/patients` `{patient_ids, expected_version?}` | its sender, still in that ward | adds patients late, under the same rules. 409 `SESSION_FULL` with `details.limit` and `details.total` if the session would have more than 60. Session page |
| `POST /shift-sessions/{id}/take-out` `{handoff_id, expected_version?}` | its sender | only a draft (409 `INVALID_STATE_TRANSITION`). It stays an ordinary draft, and the sender stays responsible. Session page |
| `POST /shift-sessions/{id}/end` `{expected_version?}` | its sender, its receiver, admin | 409 `SESSION_NOT_FINISHED` with `details.handoff_ids` of those that are not done; 423 if the caller's own check hides one of them. Session page, which says who is responsible for each patient |

- After the end, adding, taking out and ending again are 409 `SESSION_ENDED`. The handoffs go on as usual.
- **An empty draft** has the summary `""`, no deadline, no facts, no tasks, priority MEDIUM, no severity and the allergy status UNKNOWN. Nothing is copied from an earlier handoff. The gate stops it from being sent like that.
- A handoff entry gets `session_id`, null outside a shift handover. It stays after the end.
- While its session is open, the receiver of such a draft cannot be changed: 409 `HANDOFF_IN_SESSION`. Take it out first.
- Session rows have a version like handoffs. Two changes that read the same version cannot both succeed: 409 `VERSION_CONFLICT`.
- Audit rows: `SESSION_START`, `SESSION_ADD`, `SESSION_TAKE_OUT`, `SESSION_END`, entity `SHIFT_SESSION`, with the ids of the patients and handoffs. Each draft also has its own `CREATE`.
- **Next patient** in the web app is the first one after the open one in the order of `items`, read anew, and from the top again after the last. A severity that is set can move the open patient. For the sender, three groups, in this order: drafts nobody has started (no summary and no severity), then the other drafts still to be sent (never sent, or pulled back by the sender), then those that somebody else returned; inside a group, the first after the open one. For the receiver: one waiting for their review. Never the one that is open.
- After the end, a returned draft can get another receiver. The one before no longer sees it in the session, and it leaves their `total` and `done`. The sender and admins still see it.
- `done` of the person taking a check can be one lower than for the others: a locked entry does not say that it was returned. A patient their check hides is never `held`.
- A session's version changes only with the session itself, not when one of its handoffs is sent or accepted.
- An unknown ward is 404 `WARD_NOT_FOUND`, an unknown session 404 `SHIFTSESSION_NOT_FOUND`, a handoff that is not in the session 404 `HANDOFF_NOT_FOUND`.
- A Session page and a session list take the same number of database queries for 5 patients as for 20.

# Study mode (added 25 December 2026)
These calls exist only after `python main.py --study`. In the normal app each is 404. In study mode everything else of the app is 404, except `GET /users`, which the check needs for a question about a person. Only requests from this computer to a local address are answered. There is no sign-in. [STUDY_MODE.md](STUDY_MODE.md) says what the mode is for.

The server knows the one open session and its present step. A write names the `step` that the page shows. If it is not the present one, or the call does not fit it, the answer is 409 `NOT_THIS_STEP` and nothing changes. Every write but those of the check answers with **Now**.

**Now**: `{conditions, screen, participant, step, steps, practice, condition, number, of, shown, attempts_left, seconds_left, patient_name, questions, stopped, slips}`. What does not belong to the screen is null.

| `screen` | What is filled in |
|---|---|
| START | only `conditions`: no session is open |
| READY, READ, CHECK, ACCEPT | `practice`, `condition` (N, C or R), `number` of `of`. Only READ has `shown: {handoff, items, patient}` and, in C, `attempts_left` |
| BREAK | `seconds_left`, by the server's clock |
| RECALL | `number` of `of`, `patient_name`, `questions`: eight texts |
| RATINGS | nothing more |
| END | `stopped`, `slips: [{patient, question, sent, record}]` of the scored handoffs that were opened. Right answers are in no other response |

| Call | Notes |
|---|---|
| `GET /study/now` | Now |
| `GET /study/consent-form` | the form to print, as HTML |
| `POST /study/start` `{participant, consent: true, timezone, year_of_study?}` | 201. 422 `NUMBER_NOT_ON_LIST`; 409 `NUMBER_USED`, also after a stop or a deletion; 409 `SESSION_RUNNING` |
| `POST /study/open` `{step}` | writes and sends the handoff of the step, and starts its clock |
| `POST /study/accept` `{step, said_back?}` | C: 409 `CHECK_REQUIRED` without a passed check. R: 409 `NOT_SAID_BACK` without `said_back: true` |
| `POST /study/override` `{step, reason}` | C only, also during a check. The reason has 10 to 500 characters |
| `POST /study/check` `{step}` | C only. The answers and refusals of `POST /handoffs/{id}/checks` |
| `GET /study/check`, `POST /study/check/answers`, `POST /study/check/reopen` `{step}` | the open check, with the bodies and answers of `/checks/{id}` |
| `POST /study/end-break` `{step}` | 409 `BREAK_NOT_OVER` with `details.seconds_left` before five minutes have passed |
| `POST /study/recall` `{step, answers}` | exactly eight texts of up to 500 characters; an empty one is allowed |
| `POST /study/ratings` `{step, demanding?, annoying?, would_use?}` | 1 to 7 each, or null |
| `POST /study/stop` `{reason}` | at any time before the end. `NOT_GIVEN`, `PARTICIPANT`, `TIME` or `TECHNICAL`. Closes an open check |
| `POST /study/close` `{}` | leaves the END page |
