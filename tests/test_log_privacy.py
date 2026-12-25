"""Search words and the text of a crash can hold patient names: no log may show them."""

import logging
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from app.log_privacy import keep_queries_out_of_logs

ROOT = Path(__file__).resolve().parents[1]
SERVERS = {  # how it is started: (arguments after the interpreter, the path to ask for)
    "main.py": (["main.py", "--no-web"], "/api/handoffs"),
    "uvicorn": (["-m", "uvicorn", "app.main:app"], "/handoffs"),
}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def stop(process: subprocess.Popen) -> None:
    """On Windows the .venv python is a launcher with the server as its child: end both."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        process.kill()
    process.wait(timeout=10)


def ask(process: subprocess.Popen, url: str) -> int:
    """The status of the answer, once the server is up."""
    deadline = time.monotonic() + 30
    while True:
        assert process.poll() is None, "the server stopped"
        try:
            return urllib.request.urlopen(url, timeout=5).status
        except urllib.error.HTTPError as answered:
            return answered.code
        except OSError:
            assert time.monotonic() < deadline, "the server did not answer"
            time.sleep(0.1)


@pytest.mark.parametrize("server", SERVERS)
def test_a_real_server_never_logs_the_search_words(tmp_path, server):
    arguments, path = SERVERS[server]
    port = free_port()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'log.db').as_posix()}",
           # or what was printed is lost when the process is ended
           "PYTHONUNBUFFERED": "1"}
    with open(tmp_path / "output.txt", "w+b") as output:
        process = subprocess.Popen(
            [sys.executable, *arguments, "--port", str(port)],
            cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            status = ask(process, f"http://127.0.0.1:{port}{path}?q=Zebraword&role=sender")
        finally:
            stop(process)
        output.seek(0)
        printed = output.read().decode("utf-8", "replace")

    assert status == 401
    assert f'"GET {path} HTTP/1.1" 401' in printed, printed
    assert "Zebraword" not in printed, printed


CRASHING = """
from app.main import app

@app.get("/crash")
def crash(q: str):
    try:
        raise KeyError(q)
    except KeyError as exc:
        raise ValueError(f"no patient called {q}") from exc
"""


def test_a_crash_is_logged_with_its_place_but_without_its_text(tmp_path):
    """By a real server: the app logs a crash, and so does uvicorn."""
    (tmp_path / "crashing.py").write_text(CRASHING, encoding="utf-8")
    port = free_port()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'log.db').as_posix()}",
           "PYTHONUNBUFFERED": "1", "PYTHONPATH": str(ROOT)}
    with open(tmp_path / "output.txt", "w+b") as output:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "crashing:app", "--app-dir", str(tmp_path),
             "--port", str(port)], cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            status = ask(process, f"http://127.0.0.1:{port}/crash?q=Zebraword")
        finally:
            stop(process)
        output.seek(0)
        printed = output.read().decode("utf-8", "replace")

    assert status == 500
    assert "Zebraword" not in printed, printed
    # enough to find the fault: the kinds of error, the file and the line
    assert "ValueError" in printed and "KeyError" in printed, printed
    assert "crashing.py" in printed and "in crash" in printed, printed


@pytest.mark.parametrize("name,message,args,shown", [
    ("uvicorn.access", '%s - "%s %s HTTP/%s" %d',
     ("127.0.0.1:5", "GET", "/handoffs?q=Zebraword", "1.1", 200), "GET /handoffs HTTP/1.1"),
    ("uvicorn.access", "%s", ("http://host/patients?q=Zebraword",), "http://host/patients"),
    # the line for a websocket request goes to the other logger
    ("uvicorn.error", '%s - "WebSocket %s" 403',
     ("127.0.0.1:5", "/x?q=Zebraword"), '"WebSocket /x"'),
])
def test_the_address_is_cut_at_the_question_mark(name, message, args, shown):
    keep_queries_out_of_logs()
    logger = logging.getLogger(name)
    record = logger.makeRecord(name, logging.INFO, __file__, 1, message, args, None)

    assert logger.filter(record)
    assert shown in record.getMessage()
    assert "Zebraword" not in record.getMessage()
