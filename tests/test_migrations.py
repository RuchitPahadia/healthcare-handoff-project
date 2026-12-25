"""Tests for the Alembic setup."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.config import settings
from app.db.base import Base
from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent


def alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    return config


def test_alembic_ini_holds_no_database_url():
    text = (ROOT / "alembic.ini").read_text()
    # booleans, so a failure does not print whatever credential is in the file
    has_url = "sqlalchemy.url" in text or "://" in text
    assert not has_url


def test_migrations_use_the_url_from_app_settings(tmp_path, monkeypatch):
    database = tmp_path / "from_settings.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{database.as_posix()}")

    command.current(alembic_config())

    assert database.exists()


@pytest.fixture
def empty_database(tmp_path, monkeypatch):
    """An empty file database that both Alembic and the test can reach."""
    url = f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    engine = create_engine(url, poolclass=NullPool)
    yield engine
    engine.dispose()


def schema_differences(engine) -> list:
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_server_default": True})
        return compare_metadata(context, Base.metadata)


def test_upgrade_head_matches_the_models(empty_database):
    command.upgrade(alembic_config(), "head")

    assert schema_differences(empty_database) == []
    columns = {c["name"] for c in inspect(empty_database).get_columns("handoff_items")}
    assert "version" in columns


def test_downgrade_to_base_and_back(empty_database):
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "base")
    assert inspect(empty_database).get_table_names() == ["alembic_version"]

    command.upgrade(alembic_config(), "head")
    assert schema_differences(empty_database) == []


def test_command_line_upgrade_uses_database_url(tmp_path):
    database = tmp_path / "cli.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{database.as_posix()}"}

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT, env=env, check=True, capture_output=True,
    )

    engine = create_engine(env["DATABASE_URL"], poolclass=NullPool)
    assert "handoffs" in inspect(engine).get_table_names()
    engine.dispose()


def test_creating_the_app_does_not_touch_the_schema(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("the schema belongs to Alembic, not to create_app")

    monkeypatch.setattr(Base.metadata, "create_all", fail)
    create_app()


def test_an_upgrade_that_was_cut_off_is_finished_by_the_next(tmp_path, monkeypatch):
    """What a killed process leaves is the file and its journal. Both are copied before every
    statement of an upgrade from 0001, and every tenth copy is upgraded again."""
    whole, copies = tmp_path / "whole.db", []

    def use(path):
        monkeypatch.setattr(settings, "database_url", f"sqlite:///{path.as_posix()}")

    def copy(*_):
        to = tmp_path / f"copy{len(copies)}.db"
        shutil.copy(whole, to)
        journal = Path(f"{whole}-journal")
        if journal.exists():
            shutil.copy(journal, f"{to}-journal")
        copies.append(to)

    use(whole)
    command.upgrade(alembic_config(), "0001")
    event.listen(Engine, "before_cursor_execute", copy)
    try:
        command.upgrade(alembic_config(), "head")
    finally:
        event.remove(Engine, "before_cursor_execute", copy)

    assert len(copies) > 100
    for path in copies[5::10]:
        use(path)
        command.upgrade(alembic_config(), "head")
        engine = create_engine(settings.database_url, poolclass=NullPool)
        assert schema_differences(engine) == []


def test_two_starts_at_once_both_find_an_upgraded_database(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'two.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    command.upgrade(alembic_config(), "0001")

    starts = [subprocess.Popen(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT,
        env={**os.environ, "DATABASE_URL": url}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True) for _ in range(2)]
    said = [start.communicate(timeout=120)[0] for start in starts]

    assert [start.returncode for start in starts] == [0, 0], said
    assert schema_differences(create_engine(url, poolclass=NullPool)) == []
