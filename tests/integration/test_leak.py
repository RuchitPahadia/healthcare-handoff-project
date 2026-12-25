"""While the receiver's check is open, no response shows them anything of the handoff, or of
another handoff of the same patient.

Every route of the app is called as that receiver, in calls that succeed and calls that
fail, once as a doctor and once as an admin. A route without a recipe here fails the test.
What a response may show is the current question (prompt and options) and, after a wrong
answer, the source line of the missed fact.
"""

import json

import pytest
from fastapi.routing import APIRoute
from starlette.routing import Route

from app.main import app
from app.models.handoff import Handoff
from app.models.receiver_check import CheckStatusEnum, ReceiverCheck, ReceiverCheckQuestion
from app.models.shift_session import ShiftSession
from app.models.user import RoleEnum, User
from app.services.people import labels
from tests import helpers
from tests.check_api.conftest import right_body, right_texts, wrong_body
from tests.integration.common import Ward, ok

# every piece of free text in the handoff is made of words that occur nowhere else
FACTS = [
    {"kind": "MEDICATION", "payload": {
        "drug": "Zebramycin", "action": "START", "dose": "437 mg", "route": "Gibbonwise",
        "frequency": "every 11 hours", "reason": "Quokka fever"}},
    {"kind": "ALLERGY", "payload": {
        "substance": "Narwhalite", "reaction": "Lemur welts", "severity": "SEVERE"}},
    {"kind": "CONTINGENCY", "payload": {
        "condition": "Ocelot alarm sounds", "action": "Summon the pangolin team"}},
]
TEXT = {
    "diagnosis_summary": "Axolotl pneumonia. Monitor closely overnight.",
    "pending_tests": "Wombat culture awaited",
    "medication_changes": "Zebramycin begun by the meerkat clinic",
    "additional_notes": "Family of the tapir ward will visit",
}
TASKS = ("Chase the Wombat culture", "Telephone the Ibex household")
DESCRIPTION = "Speak to the marmoset desk"
ACK_REASON = "Checked with the dugong registrar"
NOTE = "Which civet number?"
# to the sender: one answered, one not
ASKED, ANSWER, WAITING = "Is the gerbil count right?", "Yes, see the marmot chart", "Which ferret?"

# another handoff of the same patient, in words that the checked one does not have
SIBLING_FACTS = [
    {"kind": "MEDICATION", "payload": {
        "drug": "Xerumab", "action": "START", "dose": "619 mg", "route": "Yapokwise",
        "frequency": "every 13 hours", "reason": "Zorilla fever"}},
    {"kind": "CONTINGENCY", "payload": {
        "condition": "Numbat alarm sounds", "action": "Summon the okapi team"}},
]
SIBLING_TEXT = {
    "diagnosis_summary": "Kinkajou colitis. Monitor closely overnight.",
    "additional_notes": "Friends of the binturong ward will visit",
}
SIBLING_TASK = {"title": "Chase the Aardvark culture", "item_type": "LAB_TEST",
                "description": "Speak to the echidna desk"}

MARKERS = (
    "zebramycin", "437 mg", "gibbonwise", "every 11 hours", "quokka", "narwhalite", "lemur",
    "ocelot", "pangolin", "axolotl", "wombat", "meerkat", "tapir", "ibex", "marmoset",
    "dugong", "civet",
    "xerumab", "619 mg", "yapokwise", "every 13 hours", "zorilla", "numbat", "okapi",
    "kinkajou", "binturong", "aardvark", "echidna",
    "gerbil", "marmot", "ferret", "capybara",
)
# Content that is also a word of the API, so the schema documentation names it too
ENUM_VALUES = ("watcher", "has_allergies", "severe")
DOCUMENTATION = ("/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect")


def routes() -> set:
    found = set()
    for route in helpers.every_route(app.routes):
        assert isinstance(route, Route), f"a new kind of route, scan it too: {route!r}"
        # HEAD comes free with every GET of the documentation pages
        found |= {(method, route.path) for method in route.methods - {"HEAD"}}
    return found


class Scene:
    """A submitted handoff with an open check, its receiver being `role`.

    With `part`, the patient has a second handoff, in which the receiver has that part.
    """

    def __init__(self, client, db, role: str, part: str = ""):
        self.client, self.db = client, db
        self.ward = ward = Ward(client, db)
        if role == "admin":
            db.get(User, ward.ids["receiver"]).role = RoleEnum.ADMIN
            db.commit()
            ward.heads["receiver"] = helpers.login(client, "receiver@example.com")
        self.url = ward.create(tasks=(), facts=FACTS, **TEXT)
        self.handoff_id = self.url.rsplit("/", 1)[1]
        for title, kind, extra in ((TASKS[0], "LAB_TEST", {"due_date": helpers.future(2)}),
                                   (TASKS[1], "FOLLOW_UP", {})):
            ok(ward.call("sender", "POST", f"{self.url}/items", {
                "title": title, "item_type": kind, "description": DESCRIPTION, **extra}), 201)
        warnings = ok(ward.call("sender", "POST", f"{self.url}/readiness-check"))["warnings"]
        ok(ward.call("sender", "POST", f"{self.url}/submit", {"acknowledgements": [
            {"code": w["code"], "field": w["field"], "reason": ACK_REASON} for w in warnings]}))
        ward.decide(self.url, TASKS[0], "QUERY", NOTE)
        items = ward.items(self.url)
        self.item_id = items[TASKS[0]]["id"]
        # one task is the receiver's own, so that /me/tasks has both kinds to hide
        ok(ward.call("admin", "POST", f"{self.url}/items/{items[TASKS[1]]['id']}/reassign",
                     {"to": ward.ids["receiver"], "reason": "Cover"}))
        if part:
            self.other, self.other_item = self.second_handoff(part)
        fact = ward.handoff(self.url)["facts"][0]["id"]
        first = self.ask(self.url, "receiver", {"text": ASKED, "fact_id": fact})
        ok(ward.call("sender", "POST", f"{self.url}/questions/{first}/answer", {"text": ANSWER}))
        self.question_id = self.ask(self.url, "receiver", {"text": WAITING})
        self.shift, self.own_shift = self.shifts()
        self.check = ward.start_check(self.url)

    def ask(self, url: str, who: str, body: dict) -> str:
        return ok(self.ward.call(who, "POST", f"{url}/questions", body), 201)["id"]

    def shifts(self):
        """The handoff is part of a shift handover. The receiver has sent another, still empty."""
        ward, urls = self.ward, []
        self.ward_id = ok(ward.call("admin", "POST", "/wards", {"name": "Ward 4"}), 201)["id"]
        for who in ("sender", "receiver", "colleague"):
            ok(ward.call("admin", "PATCH", f"/users/{ward.ids[who]}", {"ward_id": self.ward_id}))
        ok(ward.call("admin", "PATCH", f"/patients/{ward.patient_id}", {"ward_id": self.ward_id}))
        for key, sender, receiver in (("s1", "sender", "receiver"), ("s2", "receiver", "colleague")):
            self.db.add(ShiftSession(id=key, ward_id=self.ward_id, sender_id=ward.ids[sender],
                                     receiver_id=ward.ids[receiver]))
            urls.append(f"/shift-sessions/{key}")
        self.db.flush()
        self.db.query(Handoff).filter(Handoff.id == self.handoff_id).update({"session_id": "s1"})
        self.db.commit()
        return urls

    def second_handoff(self, part: str):
        """(url, task id). `part` is receiver, sender, owner (of a task) or none."""
        ward = self.ward
        sender = "receiver" if part == "sender" else "sender"
        receiver = "receiver" if part == "receiver" else "colleague"
        body = helpers.handoff_body(
            ward.patient_id, ward.ids[receiver], facts=SIBLING_FACTS, **SIBLING_TEXT)
        url = f"/handoffs/{ok(ward.call(sender, 'POST', '/handoffs', body), 201)['id']}"
        task = {**SIBLING_TASK, "due_date": helpers.future(3)}
        item_id = ok(ward.call(sender, "POST", f"{url}/items", task), 201)["id"]
        ok(helpers.submit(self.client, url, ward.heads[sender]))
        self.other_question = self.ask(url, receiver, {"text": "What about the capybara?"})
        if part == "owner":
            ok(ward.call("admin", "POST", f"{url}/items/{item_id}/reassign",
                         {"to": ward.ids["receiver"], "reason": "Cover"}))
        return url, item_id

    # ---------------------------------------------------------------- looking

    def secrets(self) -> set:
        """The markers and the right answer to every question of every check so far."""
        self.db.expire_all()
        people = {name.casefold() for name in labels(self.db).values()}
        answers = {text.casefold() for q in self.db.query(ReceiverCheckQuestion)
                   for text in right_texts(q)}
        # who owns a task is asked by name, and the account list shows those anyway
        return set(MARKERS) | set(ENUM_VALUES) | (answers - people)

    def scan(self, response) -> None:
        seen = response.text
        # only the check's own calls may show a question or a source line
        path = response.request.url.path
        own = path.startswith("/checks/") or path.endswith("/checks")
        if response.headers.get("content-type", "").startswith("application/json"):
            body = response.json()
            if own and isinstance(body, dict):
                check = body.get("check", body)
                if isinstance(check, dict) and check.get("question"):
                    check["question"] = None
                body.pop("source_line", None)
            seen = json.dumps(body, ensure_ascii=False)
        # the name of this field of a shift handover holds "start", a right answer; its value stays
        seen = seen.replace('"started_at":', "")
        seen = (seen + json.dumps(dict(response.headers))).casefold()
        secrets = self.secrets()
        if response.request.url.path in DOCUMENTATION:
            secrets = set(MARKERS)  # the same page for everyone, whatever is stored
        found = [s for s in secrets if s in seen]
        assert not found, (response.request.method, str(response.request.url), found, seen[:600])

    def status(self) -> str:
        self.db.expire_all()
        return self.db.get(ReceiverCheck, self.check["id"]).status.value

    def call(self, method: str, url: str, body=None, headers=None):
        return self.client.request(
            method, url, json=body, headers=headers or self.ward.heads["receiver"])


def recipes(s: Scene) -> dict:
    """{(method, route path): [(url, body), ...]}. Calls here must leave the check open."""
    h, i, me = s.url, f"{s.url}/items/{s.item_id}", s.ward.ids["receiver"]
    other = s.ward.ids["colleague"]
    check = f"/checks/{s.check['id']}"
    question = s.check["question"]
    mine = helpers.handoff_body(s.ward.patient_id, other)
    stale = {"expected_version": 999}
    picked = {"receiver_id": other, "patient_ids": [s.ward.patient_id]}

    def plain(url, *bodies):
        return [(url, body) for body in bodies or (None,)]

    return {
        ("GET", "/openapi.json"): plain("/openapi.json"),
        ("GET", "/docs"): plain("/docs"),
        ("GET", "/docs/oauth2-redirect"): plain("/docs/oauth2-redirect"),
        ("GET", "/redoc"): plain("/redoc"),
        ("POST", "/auth/signup"): plain(
            "/auth/signup", {"email": "new@example.com", "password": "LongEnough1!x"},
            {"email": "sender@example.com", "password": "LongEnough1!x"}, {}),
        ("POST", "/auth/login"): plain(
            "/auth/login", {"email": "receiver@example.com", "password": helpers.PASSWORD},
            {"email": "receiver@example.com", "password": "wrong"}),
        ("GET", "/auth/me"): plain("/auth/me"),
        ("GET", "/auth/health"): plain("/auth/health"),
        ("GET", "/users"): plain("/users") + plain("/users?limit=0")
        + plain(f"/users?ward={s.ward_id}") + plain("/users?ward=nowhere"),
        ("PATCH", "/users/{user_id}"): [
            (f"/users/{me}", {"is_active": False}),
            (f"/users/{s.ward.ids['sender']}", {"is_active": False}),
            (f"/users/{me}", {"nonsense": 1}),
            ("/users/nobody", {"role": "nurse"})],
        ("POST", "/patients"): plain(
            "/patients", helpers.patient_body("MRN-L2"), helpers.patient_body("MRN-I1"), {}),
        ("GET", "/patients"): plain("/patients") + plain("/patients?q=MRN")
        + plain("/patients?q=nothing&offset=1") + plain("/patients?q=" + "x" * 201),
        ("GET", "/patients/{patient_id}"): plain(f"/patients/{s.ward.patient_id}")
        + plain("/patients/nobody"),
        ("PATCH", "/patients/{patient_id}"): plain(
            f"/patients/{s.ward.patient_id}", {"ward_id": s.ward_id}, {"ward_id": "nowhere"}, {}),
        ("GET", "/wards"): plain("/wards"),
        ("POST", "/wards"): plain("/wards", {"name": "Ward 5"}, {"name": "ward 4"}, {}),
        ("GET", "/shift-sessions/candidates"): plain("/shift-sessions/candidates")
        + plain("/shift-sessions/candidates?q=Synthetic&limit=1")
        + plain("/shift-sessions/candidates?q=Axolotl"),
        ("POST", "/shift-sessions"): plain("/shift-sessions", picked, {
            **picked, "receiver_id": me}, {**picked, "patient_ids": ["nobody"]}, {}),
        ("GET", "/shift-sessions"): plain("/shift-sessions") + plain("/shift-sessions?open=true"),
        ("GET", "/shift-sessions/{session_id}"): plain(s.shift) + plain(s.own_shift)
        + plain("/shift-sessions/nothing"),
        ("POST", "/shift-sessions/{session_id}/patients"): [
            (f"{url}/patients", {"patient_ids": [s.ward.patient_id]}) for url in (s.shift, s.own_shift)],
        ("POST", "/shift-sessions/{session_id}/take-out"): [
            (f"{url}/take-out", {"handoff_id": s.handoff_id}) for url in (s.shift, s.own_shift)],
        ("POST", "/shift-sessions/{session_id}/end"): plain(f"{s.shift}/end", {}, stale)
        + plain(f"{s.own_shift}/end", stale, {}),
        ("POST", "/handoffs"): plain("/handoffs", mine, {**mine, "assigned_to": me}, {}),
        ("GET", "/handoffs"): plain("/handoffs") + plain("/handoffs?status=PENDING_REVIEW")
        + plain(f"/handoffs?patient_id={s.ward.patient_id}") + plain("/handoffs?status=no")
        + plain("/handoffs?status=PENDING_REVIEW&status=ESCALATED&role=receiver&sort=urgent")
        + plain("/handoffs?role=sender&sort=newest") + plain("/handoffs?q=Synthetic&limit=1")
        + plain("/handoffs?q=MRN-I1&sort=urgent&offset=1") + plain("/handoffs?q=%25")
        # a search for the hidden words themselves finds nothing and repeats nothing
        + plain("/handoffs?q=Axolotl") + plain("/handoffs?role=nobody")
        + plain("/handoffs?sort=no") + plain("/handoffs?q=" + "x" * 201),
        ("GET", "/handoffs/{handoff_id}"): plain(h) + plain("/handoffs/nothing"),
        ("GET", "/handoffs/{handoff_id}/history"): plain(f"{h}/history")
        + plain("/handoffs/nothing/history"),
        ("PATCH", "/handoffs/{handoff_id}"): plain(
            h, {}, {"priority": "LOW"}, {**stale, "priority": "LOW"}, {"facts": None}),
        ("POST", "/handoffs/{handoff_id}/readiness-check"): plain(f"{h}/readiness-check"),
        ("POST", "/handoffs/{handoff_id}/submit"): plain(f"{h}/submit", {}, stale),
        ("POST", "/handoffs/{handoff_id}/accept"): plain(
            # an override that is in order goes through, whatever version it names: see
            # test_an_override_during_a_check_does_not_tell_the_version
            f"{h}/accept", {}, stale, {"override": True, "reason": "short"},
            {**stale, "override": True, "reason": "short"}),
        ("POST", "/handoffs/{handoff_id}/return"): plain(
            f"{h}/return", {"reason": "Wrong dose"}, {**stale, "reason": "Wrong dose"}, {}),
        ("POST", "/handoffs/{handoff_id}/reassign"): plain(
            f"{h}/reassign", {"to": other, "reason": "Cover"}, {"to": "nobody", "reason": "x"}),
        ("POST", "/handoffs/{handoff_id}/resolve-escalation"): plain(
            f"{h}/resolve-escalation", {"action_taken": "Seen"}, {}),
        ("POST", "/handoffs/{handoff_id}/escalate"): plain(
            f"{h}/escalate", {"reason": "Worse"}, {}),
        ("POST", "/handoffs/{handoff_id}/complete"): plain(f"{h}/complete", None, stale),
        ("POST", "/handoffs/{handoff_id}/items"): plain(
            f"{h}/items", helpers.item_body(), {}),
        ("GET", "/handoffs/{handoff_id}/items"): plain(f"{h}/items"),
        ("GET", "/handoffs/{handoff_id}/items/{item_id}"): plain(i)
        + plain(f"{h}/items/nothing"),
        ("PATCH", "/handoffs/{handoff_id}/items/{item_id}"): plain(
            i, {"status": "COMPLETED"}, {"title": "Mine"}, {**stale, "status": "OPEN"}, {}),
        ("POST", "/handoffs/{handoff_id}/items/{item_id}/decision"): plain(
            f"{i}/decision", {"decision": "ACCEPT"}, {"decision": "DECLINE"},
            {**stale, "decision": "ACCEPT"}),
        ("POST", "/handoffs/{handoff_id}/items/{item_id}/reply"): plain(
            f"{i}/reply", {"note": "Yes"}, {}),
        ("POST", "/handoffs/{handoff_id}/items/{item_id}/propose"): plain(f"{i}/propose"),
        ("POST", "/handoffs/{handoff_id}/items/{item_id}/reassign"): plain(
            f"{i}/reassign", {"to": other, "reason": "Cover"}),
        ("POST", "/handoffs/{handoff_id}/questions"): plain(
            f"{h}/questions", {"text": "Why?"}, {"text": "Why?", "fact_id": "nothing"}, {}),
        ("GET", "/handoffs/{handoff_id}/questions"): plain(f"{h}/questions")
        + plain("/handoffs/nothing/questions"),
        ("POST", "/handoffs/{handoff_id}/questions/{question_id}/answer"): plain(
            f"{h}/questions/{s.question_id}/answer", {"text": "Yes"},
            {"text": "Yes", "changes_content": True}, {}),
        ("GET", "/me/tasks"): plain("/me/tasks"),
        ("GET", "/me/missed-facts"): plain("/me/missed-facts"),
        ("POST", "/handoffs/{handoff_id}/checks"): plain(f"{h}/checks")
        + plain("/handoffs/nothing/checks"),
        ("GET", "/checks/{check_id}"): plain(check) + plain("/checks/nothing"),
        # the calls that cannot move the check on; answering is tried afterwards
        ("POST", "/checks/{check_id}/answers"): plain(
            f"{check}/answers", {"question_id": "stale", "option_id": "x"},
            {"question_id": question["id"], "option_id": "not-an-option"},
            # every form, unreadable or in two forms at once: none can be recorded
            {"question_id": question["id"], "option_id": "x", "text": "Zzz"},
            {"question_id": question["id"], "amount": "many", "unit": "mg"},
            {"question_id": question["id"], "local_time": "soon"},
            {"question_id": question["id"], "user_id": "nobody"}, {}),
        ("POST", "/checks/{check_id}/reopen"): plain("/checks/nothing/reopen"),
    }


@pytest.fixture(params=["doctor", "admin"])
def scene(request, client, db_session):
    return Scene(client, db_session, request.param)


def test_every_route_keeps_the_handoff_hidden(scene):
    table = recipes(scene)
    assert set(table) == routes()

    # the locked routes do answer with the lock, so the calls reach what they aim at
    locked = scene.call("GET", scene.url)
    assert (locked.status_code, locked.json()["details"]) == (
        423, {"check_id": scene.check["id"]})
    assert scene.client.get(scene.url, headers=scene.ward.heads["sender"]).status_code == 200

    for (method, path), calls in table.items():
        for url, body in calls:
            response = scene.call(method, url, body)
            assert response.status_code < 500, (method, url, response.text)
            scene.scan(response)
            assert scene.status() == "OPEN", (method, url, body)
        # and without a token
        url, body = calls[0]
        scene.scan(scene.client.request(method, url, json=body))


@pytest.mark.parametrize("role,part", [
    ("doctor", "receiver"), ("doctor", "sender"), ("doctor", "owner"), ("admin", "none"),
], ids=["receiver", "sender", "task owner", "admin"])
def test_the_other_handoffs_of_the_patient_are_hidden_too(client, db_session, role, part):
    s = Scene(client, db_session, role, part)
    other_id = s.other.rsplit("/", 1)[1]
    sees_it = role == "admin" or part != "none"

    lists = ok(s.call("GET", "/handoffs"))
    assert lists["total"] == 0 and lists["items"] == []
    assert {e["id"] for e in lists["locked"]} == {s.handoff_id} | ({other_id} if sees_it else set())
    assert all(set(e) == {"id", "patient_name", "status", "locked", "check_id"}
               and e["check_id"] == s.check["id"] for e in lists["locked"])
    mine = ok(s.call("GET", "/me/tasks"))
    assert mine["questions"] == []
    assert mine["owned"] == [] and mine["proposed"] == lists["locked"]

    locked = 0
    for (method, path), calls in recipes(s).items():
        for url, body in calls:
            url = url.replace(s.url, s.other).replace(s.item_id, s.other_item).replace(
                s.question_id, s.other_question)
            response = s.call(method, url, body)
            s.scan(response)
            assert s.other_item not in response.text, (method, url, response.text)
            if url.startswith(s.other) and not url.endswith("/checks"):
                assert response.status_code >= 400, (method, url, response.text)
                locked += response.status_code == 423
            assert s.status() == "OPEN", (method, url, body)
    assert locked >= (8 if sees_it else 0)
    refused = s.call("POST", f"{s.other}/checks")
    assert refused.status_code == (423 if part == "receiver" else 403)
    s.scan(refused)

    # a handoff of another patient is not hidden
    patient = ok(s.ward.call("sender", "POST", "/patients", helpers.patient_body("MRN-I2")), 201)
    free = s.ward.create(patient_id=patient["id"])
    s.ward.submit(free)
    assert s.call("GET", free).status_code == 200
    assert ok(s.call("GET", "/handoffs"))["total"] == 1
    s.ask(free, "receiver", {"text": "Which ward?"})
    assert len(ok(s.call("GET", f"{free}/questions"))["items"]) == 1


@pytest.mark.parametrize("right", [False, True], ids=["missed", "right"])
def test_answering_shows_only_the_next_question_and_the_missed_line(scene, right):
    check = scene.check
    while check["question"] is not None:
        question = check["question"]
        sent = (right_body if right else wrong_body)(scene.db, question["id"])
        answered = scene.call("POST", f"/checks/{check['id']}/answers", sent)
        response = ok(answered)
        scene.scan(answered)
        check = response["check"]
        assert bool(response["source_line"]) is not right
        scene.scan(scene.call("GET", f"/checks/{check['id']}"))
        # answering the same question again
        scene.scan(scene.call("POST", f"/checks/{check['id']}/answers", sent))
        if check["question"] is not None:
            scene.scan(scene.call("GET", scene.url))
            scene.scan(scene.call("GET", "/handoffs"))
    assert check["status"] == ("PASSED" if right else "FAILED")


def test_reopening_shows_nothing_and_unlocks(scene):
    response = scene.call("POST", f"/checks/{scene.check['id']}/reopen")

    scene.scan(response)
    assert response.json()["status"] == "VOID" and response.json()["question"] is None
    assert scene.call("GET", scene.url).status_code == 200


def test_the_override_ends_the_check_before_it_shows_anything(scene):
    """The one call that returns the content: it ends the check as failed and is audited."""
    accepted = ok(scene.call("POST", f"{scene.url}/accept",
                             {"override": True, "reason": "Patient cannot wait"}))

    assert "CHECK_REQUIRED" in accepted["override"]["skipped"]
    assert scene.status() == CheckStatusEnum.FAILED.value


def test_a_shift_handover_says_that_it_is_locked(scene):
    """So that the recipes above do reach the hidden handoff."""
    lock = {"check_id": scene.check["id"]}
    page = ok(scene.call("GET", scene.shift))
    assert (page["items"], [e["id"] for e in page["locked"]]) == ([], [scene.handoff_id])
    for path, body in ((f"{scene.shift}/end", {}),
                       (f"{scene.own_shift}/patients", {"patient_ids": [scene.ward.patient_id]}),
                       ("/shift-sessions", {"receiver_id": scene.ward.ids["colleague"],
                                            "patient_ids": [scene.ward.patient_id]})):
        response = scene.call("POST", path, body)
        assert (response.status_code, response.json()["details"]) == (423, lock), response.text
