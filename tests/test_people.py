"""Names: what may be one, how namesakes are told apart, and that the page and the check agree."""

from datetime import timezone
from random import Random

import pytest

from app.api.v1 import users as users_api
from app.domain import receiver_check as rc
from app.models.handoff import Handoff
from app.models.user import RoleEnum, User
from app.services.people import clean_name, labels
from app.services.views import handoff_view
from tests import helpers
from tests.integration.common import FACTS, Ward, ok

SIGNUP = {"email": "new@example.com", "password": helpers.PASSWORD}


@pytest.mark.parametrize("typed, kept", [
    ("Meera Iyer", "Meera Iyer"),
    ("  Meera \t Iyer\n", "Meera Iyer"),
    ("मीरा अय्यर", "मीरा अय्यर"),
    ("Joseph D'Souza-Rao Jr.", "Joseph D'Souza-Rao Jr."),
])
def test_a_name_is_one_line_of_plain_text(client, typed, kept):
    response = client.post("/auth/signup", json={**SIGNUP, "display_name": typed})
    assert response.status_code == 201, response.text
    assert response.json()["display_name"] == kept


@pytest.mark.parametrize("typed", [
    "", "   ", "123", "...", "x" * 101,
    "Meera Iyer (doctor)", "Meera Iyer (doctor)", "meera@example.com", "<b>Meera</b>",
    "Meera\u200bIyer", "\u202eMeera", "Mee\x00ra",
    # letters and marks that show as nothing
    "\u3164", "\u1160", "Meera\u3164 Iyer", "Meera Iyer\u115f", "Me\u034fera Iyer", "Meera\ufe0f Iyer",
    # a Cyrillic e, and brackets that are not the usual ones
    "M\u0435era Iyer", "Meera Iyer \u2768doctor\u2769", "Meera Iyer \u3010doctor\u3011",
])
def test_a_name_cannot_imitate_a_label_or_hide_characters(client, typed):
    assert client.post("/auth/signup", json={**SIGNUP, "display_name": typed}).status_code == 422
    with pytest.raises(ValueError):
        clean_name(typed)


def test_without_a_name_the_address_gives_one(client):
    assert client.post("/auth/signup", json=SIGNUP).json()["display_name"] == "new"


@pytest.mark.parametrize("address", ["12345", "meera{doctor}", "meera\u3164", "___"])
def test_an_address_that_would_break_the_rule_needs_a_name(client, address):
    body = {**SIGNUP, "email": f"{address}@example.com"}
    assert client.post("/auth/signup", json=body).status_code == 422
    assert client.post("/auth/signup", json={**body, "display_name": "Meera Iyer"}).status_code == 201


def add(db, email, name, role="doctor", active=True):
    db.add(User(id=email, email=email, display_name=name, hashed_password="x",
                role=RoleEnum(role), is_active=active))
    db.commit()


def test_namesakes_get_their_role_and_then_their_address(db_session):
    add(db_session, "a@example.com", "Meera Iyer")
    add(db_session, "b@example.com", "Rohan Kapadia")
    assert labels(db_session)["a@example.com"] == "Meera Iyer"

    add(db_session, "c@example.com", "meera  iyer", "nurse")
    assert labels(db_session) == {
        "a@example.com": "Meera Iyer (doctor)", "b@example.com": "Rohan Kapadia",
        "c@example.com": "meera  iyer (nurse)"}

    add(db_session, "d@example.com", "Meera Iyer")
    assert labels(db_session) == {
        "a@example.com": "Meera Iyer (a@example.com)", "b@example.com": "Rohan Kapadia",
        "c@example.com": "meera  iyer (nurse)", "d@example.com": "Meera Iyer (d@example.com)"}


def test_a_name_that_reads_like_someones_label_is_told_apart_too(db_session):
    add(db_session, "a@example.com", "Meera Iyer")
    add(db_session, "b@example.com", "Meera Iyer", "nurse")
    add(db_session, "c@example.com", "Meera Iyer Nurse")
    shown = labels(db_session)
    assert shown["b@example.com"] == "Meera Iyer (b@example.com)"
    assert shown["c@example.com"] == "Meera Iyer Nurse (c@example.com)"


def test_what_nobody_can_see_does_not_tell_two_people_apart(db_session):
    """An old account is called by its address, which never had to follow the rule."""
    add(db_session, "a@example.com", "meera")
    add(db_session, "b@example.com", "meera\u3164", "nurse")
    assert labels(db_session)["a@example.com"] == "meera (doctor)"


def test_an_account_made_while_the_list_is_read_does_not_break_it(client, db_session, monkeypatch):
    _, headers = helpers.user(client, "nurse@example.com", "nurse")

    def late(db):
        found = labels(db)
        add(db_session, "late@example.com", "Late Comer")
        return found

    monkeypatch.setattr(users_api, "labels", late)
    names = [u["name"] for u in ok(client.get("/users", headers=headers))["items"]]
    assert names == ["nurse"]


def test_switching_an_account_off_changes_nobodys_name(db_session):
    add(db_session, "a@example.com", "Meera Iyer")
    add(db_session, "b@example.com", "Meera Iyer", "nurse")
    before = labels(db_session)
    db_session.query(User).filter(User.id == "b@example.com").update({"is_active": False})
    assert labels(db_session) == before


def test_the_page_and_the_check_use_the_same_words(client, db_session):
    """One of two namesakes owns the task; the other is nowhere on the handoff."""
    ward = Ward(client, db_session)
    names = {"sender": "Meera Iyer", "receiver": "Rohan Kapadia", "colleague": "Meera Iyer",
             "admin": "Kiran Bhatt"}
    for who, name in names.items():
        db_session.get(User, ward.ids[who]).display_name = name
    db_session.get(User, ward.ids["colleague"]).role = RoleEnum.NURSE
    db_session.commit()
    for n in range(3):
        add(db_session, f"extra{n}@example.com", f"Colleague {'ABC'[n]}")

    url = ward.create(
        tasks=(), facts=FACTS[2:], allergy_status="NONE_KNOWN", illness_severity="STABLE")
    ok(ward.call("sender", "POST", f"{url}/items", helpers.item_body(
        title="Chase the sodium result", item_type="LAB_TEST", due_date=helpers.future(2))), 201)
    ward.submit(url)
    page = ward.handoff(url, "receiver")
    task = ward.items(url, "receiver")["Chase the sodium result"]

    # a check asks for an owner only when little else is left, so the question is made directly
    view = handoff_view(db_session, db_session.get(Handoff, page["id"]))
    fact = next(f for f in rc.askable_facts(view) if f.kind == rc.PENDING_TEST)
    question = rc._build(view, fact, "owner", Random(1), rc._blob(view))

    assert question.prompt.startswith("Who owns the pending test")
    right = question.correct_text
    assert right == task["owner_name"] == page["created_by_name"] == "Meera Iyer (doctor)"
    # the receiver chooses among all accounts, where the names tell the two apart
    listed = {u["id"]: u["name"] for u in ok(ward.call("sender", "GET", "/users"))["items"]}
    assert listed[question.person_id] == right and "Meera Iyer (nurse)" in listed.values()


def test_the_user_list_can_be_searched_by_name_or_address(client, db_session):
    _, headers = helpers.user(client, "nurse@example.com", "nurse")
    add(db_session, "m.iyer@example.com", "Meera Iyer")

    def found(q):
        return [u["name"] for u in ok(client.get("/users", params={"q": q}, headers=headers))["items"]]

    assert found("meera") == found("M.IYER") == ["Meera Iyer"]
    assert found("%") == []


def test_every_answer_that_names_a_person_carries_the_name(client):
    world = helpers.World(client)
    world.add_item()
    world.submit()
    ok(client.post(f"{world.url}/escalate", json={"reason": "Worse"}, headers=world.sender))
    body = world.handoff()
    assert (body["created_by_name"], body["assigned_to_name"], body["responsible_name"]) == (
        "sender", "receiver", "sender")
    assert body["escalation"]["by_name"] == "sender"
    items = ok(client.get(f"{world.url}/items", headers=world.sender))["items"]
    assert items[0]["owner_name"] == "sender"
    assert ok(client.get("/auth/me", headers=world.sender))["display_name"] == "sender"
