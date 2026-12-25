"""Database engine and session handling (SQLite locally, Postgres in production)."""

from collections.abc import Iterator

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# Named constraints, so migrations can refer to them on every database (SQLite leaves them unnamed otherwise).
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _sqlite_foreign_keys(dbapi_connection, _record) -> None:
    """SQLite ignores foreign keys unless asked, so ON DELETE CASCADE worked only on Postgres: deleting an account
    locally or in tests left its rows in tables the ORM has no relationship to. Migrations switch it off while they
    rebuild tables (app.migrate)."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _make_engine(url: str):
    # hide_parameters: a database error's message (and so a crash traceback in the logs) shows the SQL but not the
    # values bound to it, which can be an email, a password hash or what someone ate.
    if url.startswith("sqlite"):
        sqlite = create_engine(url, connect_args={"check_same_thread": False}, hide_parameters=True)
        event.listen(sqlite, "connect", _sqlite_foreign_keys)
        return sqlite
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
