"""Every answer of the API says that it must not be stored; the web files do not."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from starlette.routing import Route

import main
from app.api.v1 import me
from app.auth import routes as auth_routes
from app.config import settings
from app.main import app
from tests import helpers
from tests.helpers import World, every_route

ROUTES = sorted(
    (method, route.path)
    for route in every_route(app.routes) if isinstance(route, Route)
    for method in route.methods)


def stored(response) -> str:
    return response.headers.get("cache-control")


@pytest.mark.parametrize("method,path", ROUTES, ids=[f"{m} {p}" for m, p in ROUTES])
def test_every_route(client, auth_headers, method, path):
    url = path.replace("{", "").replace("}", "")

    for headers in ({}, auth_headers):
        assert stored(client.request(method, url, headers=headers)) == "no-store"


def test_each_refusal(client):
    world = World(client)
    nurse = helpers.user(client, "nurse@example.com", "nurse")[1]
    world.submit()
    helpers.add_check(client, world.handoff_id, "OPEN")

    answers = {
        401: client.get("/handoffs"),
        403: client.get(world.url, headers=nurse),
        404: client.get("/no-such-path"),
        405: client.put("/handoffs"),
        413: client.post("/patients", content=b"x" * (settings.max_body_bytes + 1)),
        422: client.post("/patients", json={}, headers=world.sender),
        423: client.get(world.url, headers=world.receiver),
    }
    for _ in range(settings.login_max_failures + 1):
        answers[429] = client.post(
            "/auth/login", json={"email": "sender@example.com", "password": "wrong"})
    auth_routes.login_failures.clear()

    for status, response in answers.items():
        assert (response.status_code, stored(response)) == (status, "no-store")


@pytest.mark.parametrize("failure,status", [
    (RuntimeError("boom"), 500),
    (OperationalError("x", {}, Exception("database is locked")), 503),
    (OperationalError("x", {}, Exception("disk I/O error")), 500),
])
def test_errors_of_the_server(file_client, monkeypatch, failure, status):
    def broken(*_args, **_kwargs):
        raise failure

    helpers.register(file_client, "sender@example.com")
    headers = helpers.login(file_client, "sender@example.com")
    monkeypatch.setattr(me.CheckService, "missed_facts", broken)

    response = file_client.get("/me/missed-facts", headers=headers)

    assert (response.status_code, stored(response)) == (status, "no-store")


def test_a_cross_origin_preflight_and_the_health_check(client):
    preflight = client.options("/handoffs", headers={
        "Origin": settings.allowed_origins[0], "Access-Control-Request-Method": "GET"})

    assert stored(preflight) == stored(client.get("/auth/health")) == "no-store"


def test_the_server_of_main_marks_the_api_only(client, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html>")
    (dist / "assets" / "app.js").write_text("1")
    server = TestClient(main.create_server(app, dist))

    for path in ("/api", "/api/", "/api/nothing", "/api/auth/health"):
        assert stored(server.get(path)) == "no-store", path
    assert stored(server.put("/api")) == "no-store"
    assert stored(server.get("/")) == stored(server.get("/handoffs")) == "no-cache"
    for path in ("/assets/app.js", "/assets/missing.js"):
        assert stored(server.get(path)) is None, path
    assert stored(server.get("/apiary")) == "no-cache"
