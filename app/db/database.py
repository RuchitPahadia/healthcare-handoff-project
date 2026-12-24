"""SQLAlchemy database configuration and session management."""

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import sessionmaker, Session
from app.config import settings

SQLITE_BUSY_TIMEOUT_SECONDS = 5
POOL_SIZE = 10
MAX_OVERFLOW = 20


def _lower(value):
    return value.lower() if isinstance(value, str) else value


def _prepare_sqlite(dbapi_connection, connection_record) -> None:
    # SQLite's own lower() leaves "É" as it is, and then a search would miss "élodie"
    dbapi_connection.create_function("lower", 1, _lower, deterministic=True)
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def make_engine(url: str, **kwargs) -> Engine:
    """Create an engine.

    SQLite gets enforced foreign keys and waits for a competing writer before
    giving up. A database in memory is one connection, so it has no pool to size.
    """
    kwargs.setdefault("pool_pre_ping", True)
    # bound values are patient data and password hashes: never in logs or errors
    kwargs.setdefault("hide_parameters", True)
    in_memory = make_url(url).database in (None, "", ":memory:")
    if not in_memory and "poolclass" not in kwargs:
        kwargs.setdefault("pool_size", POOL_SIZE)
        kwargs.setdefault("max_overflow", MAX_OVERFLOW)
    if not url.startswith("sqlite"):
        return create_engine(url, **kwargs)

    kwargs["connect_args"] = {"timeout": SQLITE_BUSY_TIMEOUT_SECONDS, **kwargs.get("connect_args", {})}
    sqlite_engine = create_engine(url, **kwargs)
    event.listen(sqlite_engine, "connect", _prepare_sqlite)
    return sqlite_engine


engine = make_engine(settings.database_url, echo=settings.debug)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db() -> Session:
    """Dependency: Get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
