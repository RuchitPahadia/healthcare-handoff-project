"""Alembic environment: the database URL comes from the application settings."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, event, pool

import app.models  # noqa: F401  (registers every table for autogenerate)
from app.config import settings
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Emit SQL to the script output without connecting."""
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        # SQLite cannot ALTER most things; batch mode rebuilds the table instead
        render_as_batch=settings.database_url.startswith("sqlite"),
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def one_transaction(engine) -> None:
    """Python's SQLite driver ends the transaction before every CREATE and ALTER, so an upgrade
    that was cut off stayed half done and could never be finished. Here SQLite is told itself
    where to begin. IMMEDIATE takes the lock first: a second start waits, then finds it done."""
    @event.listens_for(engine, "connect")
    def leave_transactions_alone(connection, _):
        connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def begin(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def run_migrations_online() -> None:
    """Connect and run migrations: all of them, or on an error none."""
    sqlite = settings.database_url.startswith("sqlite")
    connectable = create_engine(settings.database_url, poolclass=pool.NullPool,
                                connect_args={"timeout": 120} if sqlite else {})
    if sqlite:
        one_transaction(connectable)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=sqlite,
            transactional_ddl=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
