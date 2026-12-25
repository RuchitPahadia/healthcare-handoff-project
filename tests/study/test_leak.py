"""Nothing of a handoff can be read outside its own step, through any address of the API."""

import json
import logging
import re

import pytest

from app.auth.routes import token_response
from app.domain.receiver_check import contains
from app.main import app
from app.models.handoff_item import HandoffItem
from app.models.receiver_check import ReceiverCheck
from app.models.user import User
from app.study.models import StudyParticipant, StudyStep
from tests.helpers import every_route
from tests.study.conftest import REASON, seat
from tests.study.test_cases import EVERY, texts

OPEN_ADDRESSES = {"/study/now", "/study/check", "/study/consent-form", "/users"}
BODIES = [{}, {"step": 1}, {"participant": 1}]


def content(case) -> list:
    """What only the handoff says. A bare time or a short word would match anywhere."""
    return [t for t in texts(case) if len(t) > 5]


def ids(two) -> dict:
    """Real ids of everything the sessions so far have made."""
    db = two.db
    db.expire_all()
    handoffs = [h for (h,) in db.query(StudyStep.handoff_id).filter(
        StudyStep.handoff_id.is_not(None))]
    return {"handoff_id": handoffs,
            "patient_id": [f"study-{case.id}" for case in EVERY],
            "check_id": [i for (i,) in db.query(ReceiverCheck.id)],
            "item_id": [i for (i,) in db.query(HandoffItem.id)],
            "user_id": [i for (i,) in db.query(User.id)]}


def addresses(two):
    """(method, address) of every route of the app and of the study, with real ids."""
    known = ids(two)
    for route in every_route(two.client.app.routes):
        path = getattr(route, "path", "")
        names = re.findall(r"{(\w+)}", path)
        for pick in range(max([1, *(len(known.get(n, [""])) for n in names)])):
            filled = path
            for name in names:
                values = known.get(name) or ["1"]
                filled = filled.replace(f"{{{name}}}", values[pick % len(values)])
            for method in sorted(getattr(route, "methods", None) or {"GET"}):
                yield method, filled


def assert_nothing_to_read(two, screen: str) -> None:
    """Ask every address as nobody, as the receiver and as each sender."""
    assert two.now()["screen"] == screen
    tokens = [None, *(token_response(two.db, user).access_token for user in two.db.query(User))]
    tried = 0
    for method, path in list(addresses(two)):
        if method not in ("GET", "HEAD"):
            continue  # the writes answer with the same page as /study/now
        for token in tokens:
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            response = two.client.request(method, path, headers=headers)
            tried += 1
            if path not in OPEN_ADDRESSES:
                assert response.status_code == 404, (method, path, response.text)
            if path != "/study/check":  # which may name an answer among its choices
                for case in EVERY:
                    for text in content(case):
                        assert text not in response.text, (method, path, text)
    assert tried > 100
    assert two.now()["shown"] is None


def test_nothing_can_be_read_in_any_step_but_the_reading(two):
    two.start()
    assert_nothing_to_read(two, "READY")
    two.open_check()
    assert_nothing_to_read(two, "CHECK")
    two.answer_check(two.client.get("/study/check").json())
    assert_nothing_to_read(two, "ACCEPT")
    two.ok("accept", step=1)
    two.cases()
    assert_nothing_to_read(two, "BREAK")
    two.wait_out_the_break()
    assert_nothing_to_read(two, "RECALL")
    two.recall()
    assert_nothing_to_read(two, "RATINGS")
    assert two.client.get("/study/check").status_code == 409


def test_the_writes_of_the_app_do_not_exist_either(two):
    two.start()
    two.ok("open", step=1)
    for method, path in list(addresses(two)):
        if method in ("GET", "HEAD") or path.startswith("/study/"):
            continue
        for body in BODIES:
            response = two.client.request(method, path, json=body)
            assert response.status_code == 404, (method, path, response.text)


def test_the_right_answers_stay_on_the_server_until_the_end(two):
    """What was wrong, what was asked and what the record says: only the last page tells."""
    seen = []
    send = two.client.request

    def noted(method, url, **kwargs):
        response = send(method, url, **kwargs)
        seen.append((str(url), response.text))
        return response

    two.client.request = noted
    two.start()
    two.cases()
    two.wait_out_the_break()
    now = two.recall()
    before = len(seen)
    two.ok("ratings", step=now["step"])

    assert before > 30
    for url, text in seen[:before]:
        if url.startswith("/study/check"):
            continue  # its questions are the app's own; a wrong choice may look like a slip
        for case in two.plan.cases.values():
            assert not contains(text, case.slip.record), (url, case.id)
        assert not re.search(r'"(asked|came_up|record|sent|is_slip)":', text), url
        assert '"slips":null' in text or '"slips"' not in text
    assert all(case.slip.record in seen[-1][1] for case in two.plan.cases.values()
               if case.id in {c for c, _ in two.plan.orders[1]})


def test_only_this_computer_gets_in(two):
    from fastapi.testclient import TestClient

    api = two.client.app
    for address, base in (("192.168.1.9", "http://localhost"), ("127.0.0.1", "http://evil.example")):
        other = TestClient(api, base_url=base, client=(address, 50000))
        assert other.get("/study/now").status_code == 404
        assert other.post("/study/start", json={}).status_code == 404
        assert other.get("/users").status_code == 404


def test_what_a_participant_writes_is_in_no_log(two, caplog):
    with caplog.at_level(logging.DEBUG):
        two.start(11, year_of_study=4)
        two.post("start", participant=11, consent=True, timezone="UTC", name="Quagga Name")
        two.ok("open", step=1)
        two.ok("override", step=1, reason="Quagga reason")
        two.cases()
        two.wait_out_the_break()
        step = two.now()["step"]
        two.post("recall", step=step, answers=["Quagga answer"] * 3)
        two.recall(answers=lambda case, condition: ["Quagga answer"] * 8)

    assert "quagga" not in caplog.text.lower()


def test_no_column_could_hold_who_somebody_is(two):
    columns = {c.name for table in (StudyParticipant, StudyStep) for c in table.__table__.columns}

    assert not columns & {"name", "email", "user_id", "address", "phone", "ip", "age", "gender"}


def test_the_normal_app_has_none_of_it(client, db_session):
    from app.db.base import Base

    assert not [r for r in every_route(app.routes) if "study" in getattr(r, "path", "")]
    assert not [name for name in Base.metadata.tables if "study" in name]
    assert client.get("/study/now").status_code == 404
    assert "study" not in json.dumps(app.openapi()).lower()


def test_an_override_reason_is_shown_to_nobody(two):
    two.start()
    two.ok("open", step=1)
    two.ok("override", step=1, reason=REASON)

    assert REASON not in json.dumps(two.now())


def test_two_studies_at_once_do_not_mix():
    """Each start of study mode has an API and a plan of its own."""
    with_two, with_three = seat(2), seat(3)
    assert next(with_two).now()["conditions"] == 2
    assert next(with_three).now()["conditions"] == 3
    with_two.close(), with_three.close()
