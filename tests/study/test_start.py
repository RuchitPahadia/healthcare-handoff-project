"""python main.py --study: on a database of its own, on this computer, and nothing else."""

import os
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

import main
from app.db.database import make_engine
from app.study import place
from tests.test_main_entry import fake_api


@pytest.mark.parametrize("argv, words", [
    (["--conditions", "3"], "needs --study"),
    (["--study", "--conditions", "4"], "invalid choice"),
    (["--study", "--demo"], "--demo"),
    (["--study", "--host", "0.0.0.0"], "this computer only"),
    (["--study", "--host", "192.168.1.5"], "this computer only"),
])
def test_refused_options(argv, words, capsys):
    with pytest.raises(SystemExit):
        main.parse_args(argv)
    assert words in capsys.readouterr().err


def test_the_study_is_off_unless_it_is_asked_for():
    args = main.parse_args([])
    assert (args.study, args.conditions) == (False, None)
    assert main.parse_args(["--study"]).study


def test_every_page_leads_to_the_study(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    server = main.create_server(fake_api(), dist, only_page="/study")
    with TestClient(server) as client:
        for path in ("/", "/login", "/handoffs/1", "/studyx"):
            response = client.get(path, follow_redirects=False)
            assert (response.status_code, response.headers["location"]) == (307, "/study"), path
        for path in ("/study", "/study/check"):
            assert client.get(path, follow_redirects=False).text == "<html>app</html>"


def test_the_database_is_the_studys_own_unless_one_is_named(monkeypatch, tmp_path):
    monkeypatch.setattr(place, "DATA", tmp_path / "study-data")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    place.use_own_database()
    assert os.environ["DATABASE_URL"].endswith("/study-data/study.db")
    assert len(os.environ["SECRET_KEY"]) >= 32

    monkeypatch.setenv("DATABASE_URL", "sqlite:///other.db")
    place.use_own_database()
    assert os.environ["DATABASE_URL"] == "sqlite:///other.db"


# ---------------------------------------------------------------- claiming a database

def engine_of(path):
    return make_engine(f"sqlite:///{path.as_posix()}")


def test_a_database_of_the_app_is_refused_and_not_changed(tmp_path):
    path = tmp_path / "app.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE users (id TEXT)")
    connection.close()
    before = path.read_bytes()
    engine = engine_of(path)

    with pytest.raises(place.StudyRefused, match="not made by study mode"):
        place.claim_database(engine, 2)

    engine.dispose()
    assert path.read_bytes() == before


def test_one_database_holds_one_study(tmp_path, monkeypatch):
    engine = engine_of(tmp_path / "study.db")
    place.claim_database(engine, 2)
    place.claim_database(engine, 2)
    with pytest.raises(place.StudyRefused, match="--conditions 2"):
        place.claim_database(engine, 3)

    changed = tmp_path / "cases.json"
    changed.write_text(place.CASES.read_text(encoding="utf-8").replace("200 mg", "250 mg"),
                       encoding="utf-8")
    monkeypatch.setattr(place, "CASES", changed)
    with pytest.raises(place.StudyRefused, match="have changed"):
        place.claim_database(engine, 2)
    engine.dispose()


def test_it_starts_for_real(tmp_path):
    """The command of the document, in a process of its own, up to a served page."""
    script = (
        "import sys, uvicorn, main\n"
        "from fastapi.testclient import TestClient\n"
        "def look(server, **k):\n"
        "    with TestClient(server, base_url='http://localhost:8000',"
        " client=('127.0.0.1', 5)) as c:\n"
        "        print('NOW', c.get('/api/study/now').text)\n"
        "        print('LOGIN', c.post('/api/auth/login', json={}).status_code)\n"
        "uvicorn.run = look\n"
        "main.main(['--study', '--conditions', '3', '--no-web'])\n")
    environment = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 's.db').as_posix()}"}
    environment.pop("SECRET_KEY", None)
    done = subprocess.run([sys.executable, "-c", script], cwd=main.ROOT, env=environment,
                          capture_output=True, text=True, timeout=120)

    assert done.returncode == 0, done.stderr
    assert '"screen":"START"' in done.stdout and '"conditions":3' in done.stdout
    assert "LOGIN 404" in done.stdout
    with sqlite3.connect(tmp_path / "s.db") as connection:
        tables = {name for (name,) in connection.execute("SELECT name FROM sqlite_master")}
    connection.close()
    assert {"study_info", "study_answers", "handoffs", "alembic_version"} <= tables
