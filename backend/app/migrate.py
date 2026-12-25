"""Bring the database schema up to date at start-up with Alembic migrations."""

from __future__ import annotations

import logging

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.config import BACKEND_DIR
from app.db import engine

logger = logging.getLogger("smarty")
BASELINE = "0001"
# Any fixed number, shared by every server instance: several server instances starting at once must not run
# the same migration twice. The lock is held until the migration transaction ends.
MIGRATION_LOCK = 734_627_001


def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


def upgrade_database() -> None:
    config = alembic_config()
    with engine.connect() as connection:
        # SQLite migrations rebuild tables (copy, drop, rename); with foreign keys on, dropping a parent table would
        # cascade-delete the child rows. The pragma only changes outside a transaction, hence the commits.
        sqlite = connection.dialect.name == "sqlite"
        if sqlite:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        try:
            with connection.begin():
                _upgrade(config, connection)
        finally:
            if sqlite:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()


def _upgrade(config: Config, connection) -> None:
    if connection.dialect.name == "postgresql":
        connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK})
    config.attributes["connection"] = connection
    tables = set(inspect(connection).get_table_names())
    if "users" in tables and "alembic_version" not in tables:
        # Created by create_all before migrations existed: that schema is exactly the baseline.
        logger.info("Existing database without migration history; marking it as revision %s", BASELINE)
        command.stamp(config, BASELINE)
    command.upgrade(config, "head")
