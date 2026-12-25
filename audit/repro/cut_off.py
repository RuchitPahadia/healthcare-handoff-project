"""An upgrade that is cut off, or that two starts run at once: does the next start repair it?

What a killed process leaves is the database file with its journal, so both are copied before
every statement of an upgrade. Then each copy is upgraded again, as the next start would.
usage: cut_off [every nth statement, default 9]
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.config import settings
from audit.repro.common import verdict

folder, every = Path(tempfile.mkdtemp()), int(sys.argv[1]) if len(sys.argv) > 1 else 9
config = Config()  # not alembic.ini, which would replace the logging of this process
config.set_main_option("script_location", "migrations")
START = ("import sys, main\nfrom app.config import settings\nsettings.database_url = sys.argv[1]\n"
         "import os\nos.environ['DATABASE_URL'] = sys.argv[1]\nmain.run_migrations()")


def upgrade(path: Path, to: str) -> str:
    settings.database_url = f"sqlite:///{path.as_posix()}"
    try:
        command.upgrade(config, to)
        return ""
    except Exception as error:
        return str(getattr(error, "orig", error)).splitlines()[0]


states, taking = [], None


@event.listens_for(Engine, "before_cursor_execute")
def copy(connection, cursor, statement, *rest):
    if taking:
        path, revision = taking
        name = folder / f"{revision}_{len(states)}.db"
        shutil.copy(path, name)
        journal = Path(f"{path}-journal")
        if journal.exists():
            shutil.copy(journal, f"{name}-journal")
        states.append((revision, name, " ".join(statement.split())[:60]))


steps = ["base", "0001", "0002", "0003", "0004", "0005", "0006", "0007"]
path = folder / "clean.db"
for before, after in zip(steps, steps[1:]):
    taking = (path, before)
    error = upgrade(path, after)
    assert not error, error
taking = None

broken = {step: [0, 0, ""] for step in steps[:-1]}
for revision, name, statement in states[::every]:
    error = upgrade(name, "head")
    broken[revision][0] += bool(error)
    broken[revision][1] += 1
    broken[revision][2] = broken[revision][2] or (error and f"cut off before '{statement}': {error}")
for revision, (bad, tried, example) in broken.items():
    print(f"upgrade from {revision}: {bad} of {tried} states can never be upgraded. {example}")

twice = 0
for trial in range(6):
    path = folder / f"two{trial}.db"
    upgrade(path, "0001")
    url = f"sqlite:///{path.as_posix()}"
    both = [subprocess.Popen([sys.executable, "-W", "ignore", "-c", START, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(2)]
    codes = [p.wait() for p in both]
    error = upgrade(path, "head")
    twice += bool(error)
    print(f"two starts at once, exit codes {codes}, next start: {error or 'fine'}")
shutil.rmtree(folder, ignore_errors=True)
verdict(bool(sum(b for b, _, _ in broken.values()) + twice))
