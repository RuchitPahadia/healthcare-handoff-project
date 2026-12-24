"""Does the server hold up at a shift change? Run it before and after a change.

    python -m experiments.load_test
    python -m experiments.load_test --server-url postgresql://USER:PASSWORD@HOST:5432/postgres

It starts real server processes on a database of its own and checks three things:

1. Shift change: 5, then 40 people open the home page together (four requests each);
   40, then 100 people log in and open their list together; then 400 lists are opened
   together. Everyone must get an answer.
2. While 30 people log in, nobody else may wait longer than half a second.
3. PostgreSQL only: the receiver accepts twice at the moment the sender escalates, 200
   times, on one and on four server processes. No escalation may be lost or refused, and
   each handoff's audit records must follow on from one another and end at its real status.

Without --server-url it uses a temporary SQLite file. With it, it creates the database
handoff_load_test on that server, dropping it first if present.

Run nothing else at the same time: it would distort the waiting times. The simultaneous
requests are forced, so the counts show that a fault exists, not how often it would happen.
"""

import argparse
import asyncio
import json
import os
import secrets
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
DATABASE = "handoff_load_test"
PASSWORD = "Str0ng!Passw0rd"
SECRET_KEY = secrets.token_hex(32)
NO_ANSWER_AFTER = 45
LONGEST_WAIT_MS = 500
# What a page sends at once when it opens
HOME_PAGE = ("/patients?limit=1", "/handoffs?limit=1", "/handoffs?limit=1&status=PENDING_REVIEW",
             "/handoffs?limit=1&status=ESCALATED")
LIST_PAGE = ("/handoffs",)

ADD_USERS = f"""
import uuid
from app.db.database import SessionLocal
from app.models.user import RoleEnum, User
from app.utils import hash_password
with SessionLocal() as db:
    for role in ("doctor", "nurse"):
        db.add(User(id=str(uuid.uuid4()), email=role + "@example.com", role=RoleEnum(role),
                    hashed_password=hash_password({PASSWORD!r}), is_active=True))
    db.commit()
"""


class Server:
    """A fresh database and `workers` server processes on a free port."""

    def __init__(self, admin_url, workers):
        self.workers = workers
        self.folder = None if admin_url else Path(tempfile.mkdtemp(prefix=DATABASE))
        self.admin = make_url(admin_url).set(drivername="postgresql") if admin_url else None
        self.url = (self.admin.set(database=DATABASE) if admin_url
                    else make_url(f"sqlite:///{(self.folder / 'test.db').as_posix()}"))

    def connect(self, url):
        import psycopg

        return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True)

    def __enter__(self):
        if self.admin:
            with self.connect(self.admin) as db:
                db.execute(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)")
                db.execute(f"CREATE DATABASE {DATABASE}")
        env = {**os.environ, "DATABASE_URL": self.url.render_as_string(hide_password=False),
               "SECRET_KEY": SECRET_KEY, "DEBUG": "False", "LOG_LEVEL": "ERROR"}
        for command in (["-m", "alembic", "upgrade", "head"], ["-c", ADD_USERS]):
            done = subprocess.run([sys.executable, *command], cwd=ROOT, env=env,
                                  capture_output=True, text=True)
            if done.returncode:
                raise SystemExit(done.stderr)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.base = f"http://127.0.0.1:{port}"
        self.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port),
             "--workers", str(self.workers), "--log-level", "error", "--no-access-log"],
            cwd=ROOT, env=env)
        for _ in range(150):
            try:
                httpx.get(self.base + "/auth/health", timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            self.__exit__()
            raise SystemExit("The server did not start")
        time.sleep(1 if self.workers == 1 else 4)  # let every process come up
        return self

    def __exit__(self, *_):
        if os.name == "nt":  # terminate() would leave the worker processes running
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:  # a locked-up server ignores a polite stop
            self.process.kill()
            self.process.wait()
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)

    def client(self):
        return httpx.AsyncClient(
            base_url=self.base, timeout=NO_ANSWER_AFTER,
            limits=httpx.Limits(max_connections=None, max_keepalive_connections=0))


async def log_in(client, role):
    response = await client.post("/auth/login", json={"email": role + "@example.com", "password": PASSWORD})
    response.raise_for_status()
    body = response.json()
    return body["user"]["id"], {"Authorization": "Bearer " + body["access_token"]}


async def arrive_together(server, people, page, logging_in=False):
    async with server.client() as client:
        _, headers = await log_in(client, "nurse")

        async def one():
            started = time.perf_counter()
            try:
                own = (await log_in(client, "nurse"))[1] if logging_in else headers
                replies = await asyncio.gather(*(client.get(url, headers=own) for url in page))
                ok = all(reply.status_code == 200 for reply in replies)
            except httpx.HTTPError:
                ok = False
            return ok, time.perf_counter() - started

        results = await asyncio.gather(*(one() for _ in range(people)))
    answered = sum(ok for ok, _ in results)
    action = ("log in and " if logging_in else "") + "open the " + ("home page" if page is HOME_PAGE else "list")
    return {"test": action, "people": people,
            "answered": answered, "slowest_s": round(max(t for _, t in results), 1),
            "pass": answered == people}


async def wait_during_logins(server, logins=30):
    async with server.client() as client:
        _, headers = await log_in(client, "nurse")

        async def probe():
            started = time.perf_counter()
            (await client.get("/handoffs", headers=headers)).raise_for_status()
            return (time.perf_counter() - started) * 1000

        arriving = [asyncio.create_task(log_in(client, "nurse")) for _ in range(logins)]
        await asyncio.sleep(0.05)
        probes = []
        while not all(task.done() for task in arriving):
            probes.append(asyncio.create_task(probe()))
            await asyncio.sleep(0.05)
        # everyone is waited for before a failure is reported
        waits = await asyncio.gather(*probes, *arriving, return_exceptions=True)
        for outcome in waits:
            if isinstance(outcome, BaseException):
                raise outcome
        waits = waits[:len(probes)]
    return {"test": "others during 30 logins", "requests": len(waits),
            "typical_ms": round(statistics.median(waits)), "worst_ms": round(max(waits)),
            "pass": max(waits) <= LONGEST_WAIT_MS}


async def accept_against_escalate(server, handoffs=200):
    async with server.client() as client:
        _, sender = await log_in(client, "doctor")
        receiver_id, receiver = await log_in(client, "nurse")

        async def post(path, headers, body=None):
            response = await client.post(path, headers=headers, json=body)
            return response

        patient = (await post("/patients", sender, {"mrn": "LOAD-1", "name": "Synthetic Patient"})).json()["id"]
        outcomes = {}
        for _ in range(handoffs):
            made = await post("/handoffs", sender, {
                "patient_id": patient, "assigned_to": receiver_id, "priority": "HIGH",
                "diagnosis_summary": "Community acquired pneumonia, improving on day 2.",
                "illness_severity": "STABLE", "allergy_status": "NONE_KNOWN",
                "facts": [{"kind": "CONTINGENCY", "payload": {
                    "condition": "Temperature above 38.5 C", "action": "Call the registrar"}}],
                "follow_up_deadline": "2090-01-01T00:00:00Z"})
            made.raise_for_status()
            url = "/handoffs/" + made.json()["id"]
            warnings = (await post(url + "/readiness-check", sender)).json()["warnings"]
            (await post(url + "/submit", sender, {"acknowledgements": [
                {"code": w["code"], "field": w["field"], "reason": "Load test"} for w in warnings
            ]})).raise_for_status()
            accept = {"override": True, "reason": "Load test: accept without a check"}
            replies = await asyncio.gather(
                post(url + "/accept", receiver, accept), post(url + "/accept", receiver, accept),
                post(url + "/escalate", sender, {"reason": "Patient deteriorating"}))
            outcomes[made.json()["id"]] = [reply.status_code for reply in replies]

    refused = lost = contradicted = 0
    with server.connect(server.url) as db:
        for handoff_id, (_, _, escalated) in outcomes.items():
            moves = db.execute(
                "SELECT old_values->>'status', new_values->>'status' FROM audit_logs WHERE entity_id = %s "
                "AND action <> 'CREATE' AND new_values->>'status' IS NOT NULL ORDER BY created_at",
                (handoff_id,)).fetchall()
            status = db.execute("SELECT status FROM handoffs WHERE id = %s", (handoff_id,)).fetchone()[0]
            refused += escalated != 200
            lost += escalated == 200 and status != "ESCALATED" and all(old != "ESCALATED" for old, _ in moves)
            before = ["DRAFT"] + [new for _, new in moves]
            contradicted += [old for old, _ in moves] != before[:-1] or before[-1] != status
    return {"test": "accept twice against escalate", "processes": server.workers, "handoffs": handoffs,
            "escalations_lost": lost, "escalations_refused": refused, "histories_contradicted": contradicted,
            "pass": not (lost or refused or contradicted)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--server-url", help="a PostgreSQL URL that may create databases")
    server_url = parser.parse_args().server_url
    results = []

    def run(test, *args, workers=1, **kwargs):
        with Server(server_url, workers) as server:
            try:
                result = asyncio.run(test(server, *args, **kwargs))
            except httpx.HTTPError as error:  # the server stopped answering
                result = {"test": test.__name__, "error": type(error).__name__, "pass": False}
        results.append(result)
        print(json.dumps(results[-1]), flush=True)

    for people in (5, 40):
        run(arrive_together, people, HOME_PAGE)
    for people in (40, 100):
        run(arrive_together, people, LIST_PAGE, logging_in=True)
    run(arrive_together, 400, LIST_PAGE)
    run(wait_during_logins)
    if server_url:
        for workers in (1, 4):
            run(accept_against_escalate, workers=workers)

    failed = [result for result in results if not result["pass"]]
    print("PASS" if not failed else f"FAIL: {len(failed)} of {len(results)}")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
