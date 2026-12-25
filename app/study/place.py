"""Where the study keeps its files, and which database it may use.

Nothing at the top imports ``app.config``: the database has to be chosen first.
"""

import hashlib
import json
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "study-data"
DATABASE = DATA / "study.db"  # another file is a try-out
OWN = "study-data/study.db"
CASES = ROOT / "study" / "cases.json"
CONSENT = ROOT / "study" / "consent.html"

NOT_OURS = ("This database was not made by study mode. It was not changed. Study mode keeps its "
            "own, study-data/study.db: unset DATABASE_URL to use it.")


class StudyRefused(Exception):
    """A refusal, with the message to show."""


def database_name(file) -> str:
    """What an export calls the file it was made from. Only one is the study's own, whatever the
    others are called."""
    path = Path(file).resolve()
    if path == DATABASE.resolve():
        return OWN
    return f"another {path.name}" if path.name == DATABASE.name else path.name


def assignment_file(conditions: int, folder: Path = CASES.parent) -> Path:
    return folder / f"assignment-{conditions}.csv"


def use_own_database() -> None:
    """Call before anything of the app is imported. A .env file never wins over this."""
    if "DATABASE_URL" not in os.environ:
        DATA.mkdir(exist_ok=True)
        os.environ["DATABASE_URL"] = f"sqlite:///{DATABASE.as_posix()}"
    # nobody signs in, so no token has to outlive the process
    os.environ.setdefault("SECRET_KEY", secrets.token_urlsafe(48))


def content_hash(conditions: int) -> str:
    """Of the cases and the list, as they are read: line endings do not count."""
    from app.study.assign import read_rows

    content = [json.loads(CASES.read_text(encoding="utf-8")),
               read_rows(assignment_file(conditions))]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def require_same_content(info) -> None:
    """The answers of a study belong to the cases and the list it was started with."""
    if info.content_hash != content_hash(info.conditions):
        raise StudyRefused(
            "The cases or the assignment list have changed since this study was started. "
            "Put them back, or move study-data/study.db away to start a new study.")


def claim_database(engine, conditions: int) -> None:
    """Mark a new database as the study's, or refuse one that is not. Runs before Alembic."""
    from datetime import datetime

    from sqlalchemy import inspect
    from sqlalchemy.orm import Session

    from app.study.models import StudyBase, StudyInfo

    if engine.dialect.name != "sqlite":
        raise StudyRefused("Study mode uses a SQLite file on this computer.")
    tables = set(inspect(engine).get_table_names())
    if tables and "study_info" not in tables:
        raise StudyRefused(NOT_OURS)
    StudyBase.metadata.create_all(engine)
    with Session(engine) as db:
        info = db.get(StudyInfo, 1)
        if info is None:
            db.add(StudyInfo(id=1, conditions=conditions, content_hash=content_hash(conditions),
                             made_at=datetime.utcnow()))
            db.commit()
            return
        if info.conditions != conditions:
            raise StudyRefused(
                f"This study was started with {info.conditions} conditions, and one database "
                f"holds one study. Start with --conditions {info.conditions}.")
        require_same_content(info)
