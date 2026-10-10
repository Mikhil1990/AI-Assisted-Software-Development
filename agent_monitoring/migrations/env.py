"""Alembic environment — no ORM metadata (revisions use Core ops directly, ADR 0019),
so this stays the plain non-autogenerate template. sqlalchemy.url is always set
programmatically by db_sqlite.py/db_postgres.py before this runs; a bare `alembic`
CLI invocation needs -x or an env var populating it in alembic.ini instead."""

import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config

# Only a bare `alembic` run takes alembic.ini's logging. Run in-process by the app or the
# CLI, logging is already set up, and fileConfig would replace the root handlers — on the
# hosted app that removed the App Insights handler, so no log line ever reached AppTraces
# (found 2026-10-10, ADR 0260 §7).
if config.config_file_name is not None and not logging.getLogger().handlers:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = None


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
