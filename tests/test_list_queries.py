"""What the server sorts, filters and searches in GET /handoffs and GET /patients,
and the fields that save the web app a second request."""

import json
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import event

from app.models.audit_log import AuditActionEnum, AuditLog
from app.models.handoff import Handoff
from app.models.patient import Patient
from tests import helpers
from tests.helpers import World

WORKLIST = Path(__file__).resolve().parents[1] / "web" / "src" / "utils" / "worklist.ts"
SOON = datetime(2027, 1, 1, 8, 0)
PATIENTS = {  # key: (name, MRN)
    "asha": ("Asha Rao", "MRN-100"),
    "ravi": ("Ravi Kumar", "MRN-200"),
    "percent": ("Fifty % Sign", "PC_1"),
    "plain": ("Fifty Plain Sign", "PCX1"),
    "accent": ("Élodie Ørsted", "MRN-300"),
}


class Ward:
    def __init__(self, client, db):
        self.client, self.db = client, db
        self.ids, self.heads = {}, {}
        for name, role in (("sender", "doctor"), ("receiver", "doctor"), ("other", "doctor"),
                           ("admin", "admin")):
            self.ids[name], self.heads[name] = helpers.user(client, f"{name}@example.com", role)
        self.count = 0
        for key, (name, mrn) in PATIENTS.items():
            db.add(Patient(id=key, name=name, mrn=mrn, created_by=self.ids["sender"]))
        db.commit()

    def add(self, patient="asha", status="PENDING_REVIEW", severity=None, due=None,
            sender="sender", receiver="receiver", key=None) -> str:
        self.count += 1
        key = key or f"h{self.count:03d}"
        self.db.add(Handoff(
            id=key, patient_id=patient, created_by=self.ids[sender],
            assigned_to=self.ids[receiver], status=status, priority="MEDIUM",
            diagnosis_summary="Synthetic.", illness_severity=severity,
            follow_up_deadline=due, created_at=datetime(2026, 1, 1) + timedelta(self.count)))
        self.db.commit()
        return key

    def get(self, url, who="sender") -> dict:
        response = self.client.get(url, headers=self.heads[who])
        assert response.status_code == 200, response.text
        return response.json()

    def ids_of(self, url, who="sender") -> list:
        return [entry["id"] for entry in self.get(url, who)["items"]]


@pytest.fixture
def ward(client, db_session):
    return Ward(client, db_session)


def test_status_can_be_repeated(ward):
    for status in ("DRAFT", "PENDING_REVIEW", "ACCEPTED", "COMPLETED", "ESCALATED"):
        ward.add(status=status, key=status)

    assert ward.ids_of("/handoffs?status=PENDING_REVIEW") == ["PENDING_REVIEW"]
    assert set(ward.ids_of("/handoffs?status=PENDING_REVIEW&status=ESCALATED")) == {
        "PENDING_REVIEW", "ESCALATED"}
    assert ward.get("/handoffs?status=DRAFT&status=DRAFT")["total"] == 1


def test_role_keeps_what_i_receive_or_what_i_sent(ward):
    out = ward.add()
    back = ward.add(sender="receiver", receiver="sender")

    assert ward.ids_of("/handoffs?role=sender") == [out]
    assert ward.ids_of("/handoffs?role=receiver") == [back]
    assert ward.ids_of("/handoffs?role=receiver", "receiver") == [out]
    # an admin may see everything, and received none of it
    assert ward.ids_of("/handoffs?role=receiver", "admin") == []


@pytest.mark.parametrize("query", [
    "role=admin", "role=", "sort=sickest", "status=LOST", "status=DRAFT&status=LOST",
    "q=" + "x" * 201])
def test_what_is_refused(ward, query):
    response = ward.client.get(f"/handoffs?{query}", headers=ward.heads["sender"])

    assert response.status_code == 422, response.text


def test_a_long_search_is_refused_for_patients_too(ward):
    assert ward.client.get("/patients?q=" + "x" * 201,
                           headers=ward.heads["sender"]).status_code == 422
    assert ward.get("/patients?q=" + "x" * 200)["total"] == 0


@pytest.mark.parametrize("q,found", [
    ("Asha", ["asha"]), ("  aSHA r ", ["asha"]), ("mrn-2", ["ravi"]),
    ("MRN-", ["accent", "asha", "ravi"]), ("%", ["percent"]), ("_", ["percent"]),
    ("y % s", ["percent"]), ("fifty", ["percent", "plain"]), ("élodie", ["accent"]),
    ("øRSTED", ["accent"]), ("nobody", []), ("\\", []),
    ("", sorted(PATIENTS)), ("   ", sorted(PATIENTS)),
])
def test_search_by_name_or_mrn(ward, q, found):
    for key in PATIENTS:
        ward.add(patient=key, key=key)

    for url in ("/handoffs", "/patients"):
        page = ward.client.get(url, params={"q": q}, headers=ward.heads["sender"]).json()
        assert sorted(entry["id"] for entry in page["items"]) == found, url
        assert page["total"] == len(found), url


def test_parameters_combine(ward):
    wanted = ward.add(patient="ravi")
    ward.add(patient="ravi", status="DRAFT")
    ward.add(patient="asha")
    ward.add(patient="ravi", sender="receiver", receiver="sender")

    url = ("/handoffs?q=ravi&role=sender&status=PENDING_REVIEW&status=ESCALATED"
           "&sort=urgent&patient_id=ravi&limit=1")
    page = ward.get(url)

    assert ([e["id"] for e in page["items"]], page["total"], page["limit"]) == ([wanted], 1, 1)
    assert ward.ids_of(url + "&offset=1") == []
    assert ward.ids_of("/handoffs?q=ravi&patient_id=asha") == []


def mixed(ward):
    """Every severity and state, with ties and missing deadlines. Ids out of date order."""
    deadlines = (SOON, SOON, SOON + timedelta(minutes=5), None)
    for status_at, status in enumerate(("PENDING_REVIEW", "COMPLETED", "ESCALATED")):
        for severity_at, severity in enumerate((None, "STABLE", "UNSTABLE", "WATCHER")):
            for due_at, due in enumerate(deadlines):
                number = status_at * 16 + severity_at * 4 + due_at
                ward.add(status=status, severity=severity, due=due,
                         key=f"k{(number * 29) % 48:02d}")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_urgent_is_the_order_of_sickest_first(ward):
    mixed(ward)
    urgent = ward.ids_of("/handoffs?sort=urgent&limit=100")
    entries = ward.get("/handoffs?limit=100")["items"]

    # the web app's own comparison; equal entries keep the order they come in, here by id
    script = (
        f"import {{ sickestFirst }} from {json.dumps(WORKLIST.as_uri())}\n"
        "let text = ''\n"
        "for await (const chunk of process.stdin) text += chunk\n"
        "console.log(JSON.stringify(JSON.parse(text).sort(sickestFirst).map((h) => h.id)))\n")
    result = subprocess.run(
        ["node", "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e",
         script],
        input=json.dumps(sorted(entries, key=lambda h: h["id"])),
        capture_output=True, text=True, timeout=60, check=True)

    assert len(urgent) == 48
    assert urgent == json.loads(result.stdout)


@pytest.mark.parametrize("sort", ["newest", "urgent"])
def test_pages_have_no_gaps_and_no_repeats(ward, sort):
    mixed(ward)
    whole = ward.ids_of(f"/handoffs?sort={sort}&limit=100")

    seen = []
    for offset in range(0, 48, 5):
        page = ward.get(f"/handoffs?sort={sort}&limit=5&offset={offset}")
        assert (page["total"], page["offset"]) == (48, offset)
        seen += [entry["id"] for entry in page["items"]]

    assert seen == whole
    assert len(set(seen)) == 48


def test_newest_is_the_default(ward):
    first, second = ward.add(severity="UNSTABLE"), ward.add()

    assert ward.ids_of("/handoffs") == ward.ids_of("/handoffs?sort=newest") == [second, first]
    assert ward.ids_of("/handoffs?sort=urgent") == [first, second]


@pytest.mark.parametrize("query", [
    "", "q=Asha", "q=MRN-100", "q=a", "role=sender", "role=receiver",
    "status=PENDING_REVIEW&status=DRAFT", "patient_id=asha", "sort=urgent"])
def test_nothing_is_found_that_may_not_be_seen(ward, query):
    ward.add()

    page = ward.get(f"/handoffs?{query}", "other")

    assert (page["total"], page["items"], page["locked"]) == (0, [], [])
    assert ward.get(f"/patients?{query}", "other")["total"] == 0


def count_queries(db_engine, ward, url):
    statements = []

    def record(*args):
        statements.append(args[2])

    event.listen(db_engine, "before_cursor_execute", record)
    try:
        page = ward.get(url)
    finally:
        event.remove(db_engine, "before_cursor_execute", record)
    return len(page["items"]), len(statements)


def test_query_count_does_not_grow_with_sent_searched_and_sorted_rows(db_engine, ward):
    for number in range(6):
        handoff = ward.add(severity="STABLE", due=SOON)
        ward.db.add(AuditLog(
            id=f"a{number}", user_id=ward.ids["sender"], entity_type="HANDOFF",
            entity_id=handoff, action=AuditActionEnum.SUBMIT))
    ward.db.commit()
    url = "/handoffs?q=asha&role=sender&sort=urgent&status=PENDING_REVIEW&status=DRAFT"

    one, few = count_queries(db_engine, ward, url + "&limit=1")
    six, many = count_queries(db_engine, ward, url + "&limit=6")

    assert (one, six) == (1, 6)
    assert few == many
    assert all(entry["sent_at"] for entry in ward.get(url)["items"])


def test_sent_at_is_the_latest_submit(file_client):
    world = World(file_client)
    listed = lambda: file_client.get("/handoffs", headers=world.sender).json()["items"][0]
    assert world.handoff()["sent_at"] is None and listed()["sent_at"] is None

    first = world.submit()["sent_at"]
    assert first and first.endswith("Z") and listed()["sent_at"] == first

    returned = file_client.post(f"{world.url}/return", json={"reason": "Redo"},
                                headers=world.sender).json()
    assert returned["sent_at"] is None

    again = world.submit()["sent_at"]
    assert again > first
    assert listed()["sent_at"] == world.handoff()["sent_at"] == again


def test_tasks_name_who_they_are_offered_to_and_the_state_of_their_handoff(file_client):
    world = World(file_client)
    item = world.add_item()
    assert item["proposed_to_name"] == "receiver"
    world.submit()
    owner_id, owner = helpers.user(file_client, "owner@example.com", "nurse")
    admin = helpers.user(file_client, "admin@example.com", "admin")[1]
    mine = lambda headers, kind: file_client.get("/me/tasks", headers=headers).json()[kind][0]

    # what is offered shows once the receiver has opened the handoff
    assert file_client.get("/me/tasks", headers=world.receiver).json()["proposed"] == []
    assert file_client.get(world.url, headers=world.receiver).status_code == 200
    offered = mine(world.receiver, "proposed")
    assert (offered["handoff_status"], offered["handoff_assigned_to"], offered["may_open"],
            offered["proposed_to_name"]) == (
        "PENDING_REVIEW", world.receiver_id, True, "receiver")
    assert mine(world.sender, "owned")["may_open"] is True

    moved = file_client.post(f"{world.url}/items/{item['id']}/reassign",
                             json={"to": owner_id, "reason": "cover"}, headers=admin)
    assert moved.status_code == 200, moved.text
    only_a_task = mine(owner, "owned")
    assert only_a_task["may_open"] is False
    assert file_client.get(world.url, headers=owner).status_code == 403
