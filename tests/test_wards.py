"""Wards: who may see and create what. The table is in docs/API_CONTRACT.md."""

import pytest

from app.models.audit_log import AuditLog
from app.models.handoff import Handoff
from app.models.patient import Patient
from app.models.user import User
from tests import helpers
from tests.integration.common import ok, refused


class Hospital:
    """Two wards with a nurse and a patient each, and people and a patient without one."""

    PEOPLE = {"nurse_a": ("nurse", "a"), "nurse_b": ("nurse", "b"), "intern_a": ("intern", "a"),
              "doctor_a": ("doctor", "a"), "nurse": ("nurse", None), "intern": ("intern", None),
              "doctor": ("doctor", None), "admin": ("admin", None)}

    def __init__(self, client, db):
        self.client, self.db = client, db
        self.ids, self.heads = {}, {}
        for name, (role, _) in self.PEOPLE.items():
            self.ids[name], self.heads[name] = helpers.user(client, f"{name}@example.com", role)
        self.wards = {key: ok(self.call("admin", "POST", "/wards", {"name": f"Ward {key}"}), 201)["id"]
                      for key in "ab"}
        for name, (_, ward) in self.PEOPLE.items():
            if ward:
                self.move(name, ward)
        self.patients = {}
        for key in ("a", "b", None):
            self.patients[key] = ok(self.call(
                "admin", "POST", "/patients", helpers.patient_body(f"MRN-{key}")), 201)["id"]
            if key:
                self.move_patient(key, key)

    def call(self, who, method, url, body=None):
        return self.client.request(method, url, json=body, headers=self.heads[who])

    def move(self, name, ward):
        return ok(self.call("admin", "PATCH", f"/users/{self.ids[name]}",
                            {"ward_id": self.wards.get(ward)}))

    def move_patient(self, key, ward):
        return ok(self.call("admin", "PATCH", f"/patients/{self.patients[key]}",
                            {"ward_id": self.wards.get(ward)}))

    def hand_over(self, who, key, to="doctor"):
        return self.call(who, "POST", "/handoffs",
                         helpers.handoff_body(self.patients[key], self.ids[to]))

    def count(self, model):
        return self.db.query(model).count()


@pytest.fixture
def hospital(client, db_session):
    return Hospital(client, db_session)


@pytest.mark.parametrize("who", ["nurse", "intern", "doctor"])
def test_no_ward_never_matches_no_ward(hospital, who):
    """Somebody without a ward, and a patient without one: "== None" would be IS NULL."""
    before = hospital.count(Patient)
    loose = f"/patients/{hospital.patients[None]}"

    assert ok(hospital.call(who, "GET", "/patients"))["items"] == []
    assert ok(hospital.call(who, "GET", "/patients?q=MRN"))["total"] == 0
    refused(hospital.call(who, "GET", loose), 403, "INSUFFICIENT_PERMISSIONS")
    refused(hospital.hand_over(who, None, to="nurse_a"), 403, "INSUFFICIENT_PERMISSIONS")
    if who != "doctor":
        refused(hospital.call(who, "POST", "/patients", helpers.patient_body("MRN-X")),
                403, "INSUFFICIENT_PERMISSIONS")
        assert hospital.count(Patient) == before
    for ward in ("", "None", "null", hospital.wards["a"]):
        refused(hospital.call(who, "GET", f"/users?ward={ward}"), 403, "INSUFFICIENT_PERMISSIONS")
    assert hospital.count(Handoff) == 0


@pytest.mark.parametrize("who", ["nurse_a", "intern_a", "doctor_a"])
def test_a_patient_without_a_ward_belongs_to_nobodys_ward(hospital, who):
    refused(hospital.call(who, "GET", f"/patients/{hospital.patients[None]}"), 403,
            "INSUFFICIENT_PERMISSIONS")
    refused(hospital.hand_over(who, None), 403, "INSUFFICIENT_PERMISSIONS")


@pytest.mark.parametrize("who", ["nurse_a", "intern_a", "doctor_a"])
def test_a_ward_shows_its_patients_and_no_other(hospital, who):
    mine = ok(hospital.call(who, "GET", "/patients"))

    assert [p["id"] for p in mine["items"]] == [hospital.patients["a"]]
    assert (mine["items"][0]["ward_id"], mine["items"][0]["ward_name"]) == (
        hospital.wards["a"], "Ward a")
    assert ok(hospital.call(who, "GET", f"/patients/{hospital.patients['a']}"))["mrn"] == "MRN-a"
    refused(hospital.call(who, "GET", f"/patients/{hospital.patients['b']}"), 403,
            "INSUFFICIENT_PERMISSIONS")


def test_a_ward_shows_no_handoff(hospital):
    """Of its patients it shows name, MRN and date of birth, and nothing else."""
    made = ok(hospital.hand_over("doctor_a", "a"), 201)

    assert ok(hospital.call("nurse_a", "GET", "/handoffs"))["total"] == 0
    refused(hospital.call("nurse_a", "GET", f"/handoffs/{made['id']}"), 403,
            "INSUFFICIENT_PERMISSIONS")


@pytest.mark.parametrize("who", ["nurse_a", "intern_a"])
def test_a_nurse_creates_inside_the_ward_only(hospital, who):
    made = ok(hospital.call(who, "POST", "/patients", helpers.patient_body("MRN-N")), 201)
    assert made["ward_id"] == hospital.wards["a"]

    draft = ok(hospital.hand_over(who, "a"), 201)
    assert (draft["created_by"], draft["session_id"]) == (hospital.ids[who], None)
    refused(hospital.hand_over(who, "b"), 403, "INSUFFICIENT_PERMISSIONS")

    # holding a patient of another ward is not enough: an admin can move the patient
    ok(hospital.hand_over("admin", "b", to=who), 201)
    assert ok(hospital.call(who, "GET", f"/patients/{hospital.patients['b']}"))
    refused(hospital.hand_over(who, "b"), 403, "INSUFFICIENT_PERMISSIONS")


def test_a_doctor_creates_as_before(hospital):
    made = ok(hospital.call("doctor", "POST", "/patients", helpers.patient_body("MRN-D")), 201)
    assert (made["ward_id"], made["ward_name"]) == (None, None)
    hospital.patients["mine"] = made["id"]

    ok(hospital.hand_over("doctor", "mine", to="nurse"), 201)
    ok(hospital.hand_over("doctor_a", "a"), 201)
    refused(hospital.hand_over("doctor_a", "b"), 403, "INSUFFICIENT_PERMISSIONS")


def test_moving_takes_effect_on_the_next_request(hospital):
    hospital.move("nurse_a", None)
    refused(hospital.hand_over("nurse_a", "a"), 403, "INSUFFICIENT_PERMISSIONS")
    refused(hospital.call("nurse_a", "GET", f"/patients/{hospital.patients['a']}"), 403,
            "INSUFFICIENT_PERMISSIONS")

    hospital.move("nurse_a", "b")
    ok(hospital.hand_over("nurse_a", "b"), 201)

    hospital.move_patient("b", None)
    refused(hospital.hand_over("nurse_a", "b"), 403, "INSUFFICIENT_PERMISSIONS")


def test_the_people_of_a_ward(hospital):
    url = f"/users?ward={hospital.wards['a']}"
    hospital.db.query(User).filter(User.id == hospital.ids["intern_a"]).update({"is_active": False})
    hospital.db.commit()

    for who in ("nurse_a", "admin"):
        page = ok(hospital.call(who, "GET", url))
        assert [p["name"] for p in page["items"]] == ["doctor_a", "nurse_a"]
        assert page["total"] == 2
        # a colleague's ward would be a hint in a check: no list says it
        assert {key for p in page["items"] for key in p} == {"id", "email", "name", "role"}
    assert ok(hospital.call("nurse_a", "GET", f"{url}&q=DOC"))["total"] == 1
    refused(hospital.call("nurse_b", "GET", url), 403, "INSUFFICIENT_PERMISSIONS")
    refused(hospital.call("doctor", "GET", url), 403, "INSUFFICIENT_PERMISSIONS")


def test_wards_are_listed_by_name_and_named_once(hospital):
    made = ok(hospital.call("admin", "POST", "/wards", {"name": "  Élan  "}), 201)
    assert made["name"] == "Élan"

    for name in ("WARD A", " ward  a ", "éLAN", "Ward\u200b A", "\uff37ard A"):
        refused(hospital.call("admin", "POST", "/wards", {"name": name}), 409, "WARD_ALREADY_EXISTS")
    for name in ("", "   ", "x" * 101, "\u200b", None):
        assert hospital.call("admin", "POST", "/wards", {"name": name}).status_code == 422
    listed = ok(hospital.call("admin", "GET", "/wards"))["items"]
    assert [w["name"] for w in listed] == ["Ward a", "Ward b", "Élan"]
    assert set(listed[0]) == {"id", "name"}
    log = hospital.db.query(AuditLog).filter(AuditLog.entity_id == made["id"]).one()
    assert (log.entity_type, log.action.value, log.user_id) == ("WARD", "CREATE", hospital.ids["admin"])


def test_an_account_says_its_own_ward(client, hospital):
    ward = {"id": hospital.wards["a"], "name": "Ward a"}
    login = client.post("/auth/login", json={
        "email": "nurse_a@example.com", "password": helpers.PASSWORD}).json()

    assert login["user"]["ward"] == ward
    assert ok(hospital.call("nurse_a", "GET", "/auth/me")) == login["user"]
    assert ok(hospital.call("nurse", "GET", "/auth/me"))["ward"] is None
    signed_up = client.post("/auth/signup", json={
        "email": "new@example.com", "password": helpers.PASSWORD, "role": "nurse"})
    assert ok(signed_up, 201)["ward"] is None


def test_an_admin_moves_a_person_and_the_record_says_from_where(hospital):
    url = f"/users/{hospital.ids['nurse_a']}"
    a, b = hospital.wards["a"], hospital.wards["b"]
    logs = lambda: hospital.db.query(AuditLog).filter(
        AuditLog.entity_id == hospital.ids["nurse_a"]).order_by(AuditLog.created_at).all()
    before = len(logs())

    assert hospital.move("nurse_a", "b")["ward"] == {"id": b, "name": "Ward b"}
    # left out is kept, null is none
    assert ok(hospital.call("admin", "PATCH", url, {"role": "doctor"}))["ward"]["id"] == b
    assert hospital.move("nurse_a", None)["ward"] is None
    hospital.move("nurse_a", None)  # nothing changes, so nothing is recorded

    moved, role, removed = logs()[before:]
    assert (moved.old_values["ward_id"], moved.new_values["ward_id"]) == (a, b)
    assert "ward_id" not in role.old_values
    assert (removed.old_values["ward_id"], removed.new_values["ward_id"]) == (b, None)
    refused(hospital.call("admin", "PATCH", url, {"ward_id": "nowhere"}), 404, "WARD_NOT_FOUND")
    refused(hospital.call("nurse_b", "PATCH", url, {"ward_id": b}), 403, "INSUFFICIENT_PERMISSIONS")


def test_an_admin_moves_a_patient_and_changes_nothing_else(hospital):
    url = f"/patients/{hospital.patients['a']}"
    a, b = hospital.wards["a"], hospital.wards["b"]

    moved = ok(hospital.call("admin", "PATCH", url, {"ward_id": b}))
    assert (moved["ward_id"], moved["ward_name"], moved["name"]) == (b, "Ward b", "Synthetic Patient")
    log = hospital.db.query(AuditLog).filter(
        AuditLog.entity_id == moved["id"], AuditLog.action == "UPDATE",
    ).order_by(AuditLog.created_at.desc()).first()
    assert (log.old_values, log.new_values) == ({"ward_id": a}, {"ward_id": b})

    assert ok(hospital.call("admin", "PATCH", url, {"ward_id": None}))["ward_name"] is None
    for body in ({}, {"ward_id": b, "name": "Else"}, {"name": "Else"}):
        assert hospital.call("admin", "PATCH", url, body).status_code == 422
    refused(hospital.call("admin", "PATCH", url, {"ward_id": "nowhere"}), 404, "WARD_NOT_FOUND")
    refused(hospital.call("admin", "PATCH", "/patients/nobody", {"ward_id": b}), 404,
            "PATIENT_NOT_FOUND")
    refused(hospital.call("nurse_a", "PATCH", url, {"ward_id": a}), 403, "INSUFFICIENT_PERMISSIONS")
