"""The server must keep answering when many people arrive at once."""

import asyncio
import contextlib
import inspect
import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm.exc import StaleDataError

from app import limits
from app.auth.passwords import MAX_PASSWORD_BYTES
from app.auth import routes as auth_routes
from app.auth.throttle import Window
from app.config import settings
from app.db.database import MAX_OVERFLOW, POOL_SIZE
from app.main import app
from app.models.escalation_event import EscalationEvent
from app.services.escalation_service import EscalationService
from tests import helpers
from tests.helpers import World, every_route


def every_call(dependant):
    yield dependant.call
    for part in dependant.dependencies:
        yield from every_call(part)


def test_no_handler_or_dependency_blocks_the_event_loop():
    """`async def` around database or bcrypt work stops every other request."""
    routes = [route for route in every_route(app.routes) if isinstance(route, APIRoute)]
    assert len(routes) > 15
    blocking = {
        f"{call.__module__}.{call.__name__}"
        for route in routes
        for call in every_call(route.dependant)
        if inspect.iscoroutinefunction(call)
    }
    assert blocking == set()


def test_fewer_requests_inside_than_database_connections():
    assert limits.GENERAL + limits.PASSWORD < POOL_SIZE + MAX_OVERFLOW


def test_no_failed_login_goes_uncounted_when_threads_add_at_once():
    window = Window(limit=5000, seconds=60)
    with ThreadPoolExecutor(8) as threads:
        list(threads.map(window.take, ["one address"] * 2000))
    assert len(window._events["one address"]) == 2000


def test_threads_together_never_take_more_than_the_limit():
    window = Window(limit=100, seconds=60)
    with ThreadPoolExecutor(8) as threads:
        taken = list(threads.map(window.take, ["one address"] * 2000))
    assert sum(taken) == 100
    window.give_back("one address")
    assert window.take("one address") and not window.take("one address")


def test_wrong_passwords_sent_together_do_not_get_past_the_limit(file_client, monkeypatch):
    """All of them are in the middle of the password check before the first one ends."""
    helpers.register(file_client, "nurse@example.com", "nurse")
    wrong = {"email": "nurse@example.com", "password": "Wrong-Passw0rd"}
    for _ in range(settings.login_max_failures - 1):
        assert file_client.post("/auth/login", json=wrong).status_code == 401

    real, together = auth_routes.verify_password, threading.Barrier(limits.PASSWORD)

    def slow(*args):
        with contextlib.suppress(threading.BrokenBarrierError):
            together.wait(timeout=1)
        return real(*args)

    monkeypatch.setattr(auth_routes, "verify_password", slow)
    with ThreadPoolExecutor(limits.PASSWORD) as threads:
        codes = list(threads.map(
            lambda _: file_client.post("/auth/login", json=wrong).status_code,
            range(limits.PASSWORD)))
    assert sorted(codes) == [401] + [429] * (limits.PASSWORD - 1)


def test_right_passwords_are_not_counted(file_client):
    helpers.register(file_client, "nurse@example.com", "nurse")
    for _ in range(settings.login_max_failures_per_address + 1):
        helpers.login(file_client, "nurse@example.com")


def request(path):
    return {"type": "http", "path": path}


async def whole_body():
    return {"type": "http.request", "body": b"", "more_body": False}


async def ignore(message):
    pass


def test_requests_queue_at_the_door():
    """Too many at once wait their turn; none is refused, and logins have their own queue."""
    now = {"general": 0, "password": 0}
    most = dict(now)
    served = []

    async def slow_app(scope, receive, send):
        kind = "password" if scope["path"].endswith("/auth/login") else "general"
        now[kind] += 1
        most[kind] = max(most[kind], now[kind])
        await asyncio.sleep(0.001)
        now[kind] -= 1
        served.append(kind)

    async def burst():
        door = limits.LimitInFlight(slow_app)
        paths = ["/api/handoffs"] * 100 + ["/api/auth/login"] * 30
        await asyncio.gather(*(door(request(path), whole_body, ignore) for path in paths))

    asyncio.run(burst())
    assert most == {"general": limits.GENERAL, "password": limits.PASSWORD}
    assert len(served) == 130


def test_slow_clients_cannot_hold_every_place():
    """Clients that never finish sending, or never read the reply, must not block the rest."""

    async def quick_app(scope, receive, send):
        await receive()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def never(*_):
        await asyncio.Event().wait()

    async def scenario():
        door = limits.LimitInFlight(quick_app)
        stuck = [
            asyncio.create_task(door(request("/api/handoffs"), *client))
            for client in ((never, ignore), (whole_body, never))
            for _ in range(limits.GENERAL + 5)
        ]
        await asyncio.sleep(0)
        replies = []

        async def reply(message):
            replies.append(message)

        await asyncio.wait_for(door(request("/api/handoffs"), whole_body, reply), timeout=2)
        for task in stuck:
            task.cancel()
        await asyncio.gather(*stuck, return_exceptions=True)
        return replies

    assert [message["type"] for message in asyncio.run(scenario())] == [
        "http.response.start",
        "http.response.body",
    ]


def test_a_failure_after_the_reply_was_built_is_not_reported_as_success():
    """Newer FastAPI runs code after `yield` once the reply is sent; a failed save must still show."""

    def get_session():
        yield None
        raise RuntimeError("the commit failed")

    late = FastAPI()
    late.add_middleware(limits.LimitInFlight)

    @late.post("/save")
    def save(_=Depends(get_session)):
        return {"saved": True}

    response = TestClient(late, raise_server_exceptions=False).post("/save")
    assert response.status_code == 500


def lose_the_race(monkeypatch, times):
    """Make the first `times` escalations lose to another write."""
    real, tries = EscalationService.escalate_handoff, []

    def escalate(self, *args, **kwargs):
        tries.append(1)
        if len(tries) <= times:
            raise StaleDataError("another write got in first")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(EscalationService, "escalate_handoff", escalate)
    return tries


def test_an_escalation_that_loses_a_race_is_tried_again(client, db_session, monkeypatch):
    world = World(client)
    world.submit()
    tries = lose_the_race(monkeypatch, times=2)

    response = client.post(f"{world.url}/escalate", json={"reason": "worse"}, headers=world.sender)

    assert response.status_code == 200, response.text
    assert len(tries) == 3
    assert world.handoff()["status"] == "ESCALATED"
    assert db_session.query(EscalationEvent).count() == 1


def test_a_caller_who_names_a_version_is_told_about_the_conflict(client, monkeypatch):
    world = World(client)
    world.submit()
    version = world.handoff()["version"]
    tries = lose_the_race(monkeypatch, times=1)

    response = client.post(
        f"{world.url}/escalate",
        json={"reason": "worse", "expected_version": version},
        headers=world.sender,
    )

    assert response.status_code == 409
    assert response.json()["error"] == "VERSION_CONFLICT"
    assert len(tries) == 1


def test_a_password_longer_than_bcrypt_reads_is_refused_not_a_crash(client):
    fits = "Aa1!" + "x" * (MAX_PASSWORD_BYTES - 4)
    for password, expected in ((fits, 201), (fits + "x", 422)):
        response = client.post(
            "/auth/signup",
            json={"email": f"n{len(password)}@example.com", "password": password, "role": "nurse"},
        )
        assert response.status_code == expected, response.text
    login = client.post("/auth/login", json={"email": f"n{len(fits)}@example.com", "password": fits + "x"})
    assert login.status_code == 401
