"""Every script gets its own new file database under this folder. Import this first."""
import logging, os, sys, tempfile, sqlite3
O = "WORK/second/database"
SECRET = "0" * 32  # a throwaway key stood here

def new_db(tag):
    return tempfile.mktemp(prefix=tag + "_", suffix=".db", dir=O + "/tmp").replace("\\", "/")

PATH = os.environ.get("RV_DB") or new_db("main")
os.environ.update(DATABASE_URL="sqlite:///" + PATH, SECRET_KEY=SECRET, BCRYPT_ROUNDS="4", DEBUG="False")
from app.config import settings          # before anything of tests/ can change the environment
settings.database_url = "sqlite:///" + PATH
from alembic import command
from alembic.config import Config
cfg = Config(); cfg.set_main_option("script_location", "WORKTREE/migrations")

def migrate(to, down=False, path=None):
    settings.database_url = "sqlite:///" + (path or PATH)
    (command.downgrade if down else command.upgrade)(cfg, to)

def q(sql, *a, path=None):
    db = sqlite3.connect(path or PATH)
    try:
        r = db.execute(sql, a).fetchall(); db.commit(); return r
    finally:
        db.close()

def clauses(sql):
    """Alembic's batch mode writes the constraints of a rebuilt table in no fixed order."""
    text = " ".join((sql or "").split())
    if not text.startswith("CREATE TABLE"): return text
    head, body = text.split("(", 1); body = body.rsplit(")", 1)[0]
    parts, depth, cur = [], 0, ""
    for ch in body:
        depth += ch == "("; depth -= ch == ")"
        if ch == "," and not depth: parts.append(cur.strip()); cur = ""
        else: cur += ch
    return head.replace('"', "").strip() + " | " + " ; ".join(sorted(parts + [cur.strip()]))

def dump(path=None):
    """Schema and every row."""
    db = sqlite3.connect(path or PATH)
    try:
        schema = sorted((t, n, clauses(s)) for t, n, s in db.execute("SELECT type,name,sql FROM sqlite_master"))
        rows = {n: sorted(map(repr, db.execute(f'SELECT * FROM "{n}"'))) for t, n, _ in schema if t == "table"}
        return schema, rows
    finally:
        db.close()

def app_parts():
    from app.db.database import SessionLocal
    from app.main import app
    from fastapi.testclient import TestClient
    logging.disable(logging.CRITICAL)
    from app.db.database import get_db
    def per_request():
        s = SessionLocal()
        try: yield s
        finally: s.close()
    app.dependency_overrides[get_db] = per_request
    client = TestClient(app, raise_server_exceptions=False)
    return client, SessionLocal
