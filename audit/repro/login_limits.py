"""Can the limit of 10 failed logins for one account be avoided? (docs/API_CONTRACT.md, Conventions)

1. The real app (`main.py --no-web`, its own empty database): a client on this computer names
   another address in X-Forwarded-For each time.
2. An address that has used up its own limit makes the app forget the count of another one.
   The app's own limits with a smaller memory (200 accounts, not 10,000), to save time.
"""

import collections
import os
import secrets
import subprocess
import sys
import tempfile
import time

import httpx

PORT = 8141
fault = False
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{folder}/limits.db".replace("\\", "/"), SECRET_KEY=secrets.token_hex(32))
    server = subprocess.Popen([sys.executable, "main.py", "--no-web", "--port", str(PORT)], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=30) as client:
            for _ in range(120):
                try:
                    root = next(p for p in ("/api", "") if client.get(f"{p}/auth/health").status_code == 200 and
                                "json" in client.get(f"{p}/auth/health").headers["content-type"])
                    break
                except (httpx.HTTPError, StopIteration):
                    time.sleep(0.5)
            def tries(count, header):
                return dict(collections.Counter(client.post(
                    f"{root}/auth/login", json={"email": "victim@example.com", "password": "Wrong-Guess-1!"},
                    headers=header(n)).status_code for n in range(count)))
            print("14 wrong passwords:", tries(14, lambda n: {}))
            avoided = tries(40, lambda n: {"X-Forwarded-For": f"203.0.113.{n}"})
            print("40 more, another X-Forwarded-For each time:", avoided)
            fault |= avoided.get(401, 0) > 0
    finally:
        server.terminate()
        server.wait(timeout=20)

from audit.repro.common import app, verdict, ward  # noqa: E402
from app.auth import throttle  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

real, throttle.MAX_KEYS = throttle.MAX_KEYS, 200
with ward():
    def guess(address, email):
        return address.post("/auth/login", json={"email": email, "password": "Wrong-Guess-1!"}).status_code
    a, b = (TestClient(app, client=(ip, 1), raise_server_exceptions=False) for ip in ("192.0.2.1", "192.0.2.2"))
    first = collections.Counter(guess(a, "sender@example.com") for _ in range(12))
    flood = collections.Counter(guess(b, f"nobody{n}@example.com") for n in range(260))
    second = collections.Counter(guess(a, "sender@example.com") for _ in range(12))
    print(f"address A: {dict(first)}; B, 260 made-up accounts: {dict(flood)}; A again: {dict(second)}")
    fault |= second[401] > 0
throttle.MAX_KEYS = real
verdict(fault)
