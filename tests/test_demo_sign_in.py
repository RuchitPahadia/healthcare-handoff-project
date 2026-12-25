"""The sign-in without a password exists only in the demo, and only for this computer."""

import logging

import pytest
import uvicorn
from fastapi.testclient import TestClient
from starlette.routing import Mount

import main
from app import seed
from app.db.database import get_db
from app.main import app
from app.models.user import User
from tests import helpers
from tests.helpers import every_route

DOCTOR = "demo.doctor1@example.com"


@pytest.fixture
def seeded(db_engine):
    assert seed.main(["demo"], engine=db_engine) == 0


def started(monkeypatch, *argv):
    """The server that `python main.py <argv>` would run."""
    served = []
    monkeypatch.chdir(main.ROOT)
    for step in ("run_migrations", "seed_demo"):
        monkeypatch.setattr(main, step, lambda: None)
    monkeypatch.setattr(main, "build_web", lambda *a, **k: True)
    monkeypatch.setattr(uvicorn, "run", lambda server, **k: served.append(server))
    main.main([*argv, "--no-web"])
    return served[0]


def test_the_server_does_not_believe_an_address_that_a_client_names(monkeypatch):
    """Uvicorn takes X-Forwarded-For from this computer unless told not to. Then every guess
    at a password could name a new address, and the limit of failed logins would be gone."""
    given = {}
    monkeypatch.chdir(main.ROOT)
    monkeypatch.setattr(main, "run_migrations", lambda: None)
    monkeypatch.setattr(uvicorn, "run", lambda server, **settings: given.update(settings))
    main.main(["--no-web"])
    assert given["proxy_headers"] is False


def api_of(server):
    return next(r.app for r in server.routes if isinstance(r, Mount))


def client_of(server, db_session, address="127.0.0.1", base="http://localhost:8000"):
    def database():
        yield db_session

    api_of(server).dependency_overrides[get_db] = database
    return TestClient(server, base_url=base, client=(address, 50000))


@pytest.fixture
def demo(monkeypatch, db_session, seeded):
    server = started(monkeypatch, "--demo")
    yield client_of(server, db_session)
    api_of(server).dependency_overrides.clear()


def people(client, **kwargs):
    return client.get("/api/demo/people", **kwargs)


def sign_in(client, email=DOCTOR, **kwargs):
    return client.post("/api/demo/sign-in", json={"email": email}, **kwargs)


def unknown(client, method="GET"):
    response = client.request(method, "/api/no-such-address")
    assert response.status_code == 404
    return 404, response.json()


def answer(response):
    return response.status_code, response.json()


def test_the_people_and_their_sign_in(demo, caplog):
    listed = people(demo).json()["items"]
    assert listed[1] == {"email": DOCTOR, "name": "Meera Iyer", "role": "doctor"}
    assert [p["email"] for p in listed] == [email for _, email, _, _ in seed.DEMO_ACCOUNTS]

    with caplog.at_level(logging.WARNING, logger="app.auth.demo"):
        response = sign_in(demo, DOCTOR.upper())

    body = response.json()
    assert response.status_code == 200
    assert set(body) == {"access_token", "token_type", "expires_in", "user"}
    assert body["user"]["email"] == DOCTOR
    assert response.headers["cache-control"] == "no-store"
    assert [r.getMessage() for r in caplog.records if r.name == "app.auth.demo"] == [
        f"Demo sign-in without a password: {DOCTOR}"]
    me = demo.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json() == body["user"]


@pytest.mark.parametrize("argv", [
    (), ("--demo", "--host", "0.0.0.0"), ("--demo", "--host", "192.168.1.5"),
    ("--demo", "--host", "::")])
def test_not_added_without_demo_on_a_loopback_address(monkeypatch, db_session, seeded, argv):
    server = started(monkeypatch, *argv)
    assert api_of(server) is app  # the shared app, with no override left on it afterwards
    try:
        client = client_of(server, db_session)
        assert answer(people(client)) == unknown(client)
        assert answer(sign_in(client)) == unknown(client, "POST")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("host", ["::1", "localhost"])
def test_added_on_every_loopback_address(monkeypatch, db_session, seeded, host):
    server = started(monkeypatch, "--demo", "--host", host)

    assert people(client_of(server, db_session)).status_code == 200


def test_the_shared_app_never_has_them(demo):
    paths = [getattr(route, "path", "") for route in every_route(app.routes)]

    assert not [path for path in paths if path.startswith("/demo")]
    # "main:server", as another server would run it, is built on that app
    assert api_of(main.create_server(serve_web=False)) is app
    assert api_of(demo.app) is not app


def test_an_environment_variable_does_not_add_them(monkeypatch, db_session, seeded):
    monkeypatch.setenv("DEMO", "1")
    server = started(monkeypatch)
    try:
        assert people(client_of(server, db_session)).status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_other_accounts_get_the_one_answer(demo, db_session):
    helpers.register(TestClient(api_of(demo.app)), "real@example.com", "admin")
    expected = unknown(demo, "POST")

    for email in ("real@example.com", "nobody@example.com", "not an address", ""):
        assert answer(sign_in(demo, email)) == expected


def test_a_deactivated_demo_account_is_gone(demo, db_session):
    db_session.query(User).filter(User.email == DOCTOR).update({"is_active": False})
    db_session.commit()

    assert answer(sign_in(demo)) == unknown(demo, "POST")
    assert DOCTOR not in [p["email"] for p in people(demo).json()["items"]]


@pytest.mark.parametrize("host", [
    "localhost", "127.0.0.1", "127.0.0.1:8000", "[::1]", "[::1]:8000", "LOCALHOST:5"])
def test_local_host_headers(demo, host):
    assert people(demo, headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", [
    "evil.example", "localhost.evil.example", "127.0.0.1.evil.example", "evil.example:8000",
    "localhost@evil.example", "::1", "localhost:x", ""])
def test_a_foreign_host_header(demo, host):
    headers = {"Host": host}

    assert answer(people(demo, headers=headers)) == unknown(demo)
    assert answer(sign_in(demo, headers=headers)) == unknown(demo, "POST")
    # not even what is wrong with a body
    broken = demo.post("/api/demo/sign-in", content=b"{", headers={
        **headers, "Content-Type": "application/json"})
    assert answer(broken) == unknown(demo, "POST")


@pytest.mark.parametrize("address", ["192.168.1.20", "10.0.0.1", "testclient", ""])
def test_a_client_that_is_not_this_computer(demo, db_session, address):
    remote = TestClient(demo.app, base_url="http://localhost", client=(address, 50000))

    assert answer(people(remote)) == unknown(remote)
    assert answer(sign_in(remote)) == unknown(remote, "POST")


@pytest.mark.parametrize("header", ["X-Forwarded-For", "Forwarded", "X-Real-IP", "X-Forwarded-Host"])
def test_a_request_that_a_proxy_passed_on(demo, header):
    """A proxy or tunnel on this computer connects from this computer, for anybody."""
    passed_on = {header: "203.0.113.5"}
    assert demo.get("/api/demo/people", headers=passed_on).status_code == 404
    answer = demo.post("/api/demo/sign-in", json={"email": DOCTOR}, headers=passed_on)
    assert answer.status_code == 404
    assert demo.get("/api/demo/people").status_code == 200


def test_a_body_with_more_than_the_email_is_refused(demo):
    response = demo.post("/api/demo/sign-in", json={"email": DOCTOR, "role": "admin"})

    assert response.status_code == 422


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/demo/sign-in"), ("POST", "/api/demo/people"), ("DELETE", "/api/demo/people"),
    ("GET", "/api/demo/people/"), ("POST", "/api/demo/sign-in/")])
def test_a_stranger_learns_nothing_from_another_method_or_a_slash(demo, method, path):
    response = demo.request(method, path, headers={"Host": "evil.example"}, follow_redirects=False)

    assert answer(response) == unknown(demo, method)


def test_the_documentation_does_not_list_them(demo):
    assert "/demo" not in demo.get("/api/openapi.json").text
