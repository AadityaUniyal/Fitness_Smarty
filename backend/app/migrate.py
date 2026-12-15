"""Bring the database schema up to date at start-up with Alembic migrations."""

from __future__ import annotations

import logging

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.config import BACKEND_DIR
from app.db import engine

logger = logging.getLogger("smarty")
BASELINE = "0001"


def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


def upgrade_database() -> None:
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        tables = set(inspect(connection).get_table_names())
        if "users" in tables and "alembic_version" not in tables:
            # Created by create_all before migrations existed: that schema is exactly the baseline.
            logger.info("Existing database without migration history; marking it as revision %s", BASELINE)
            command.stamp(config, BASELINE)
        command.upgrade(config, "head")
