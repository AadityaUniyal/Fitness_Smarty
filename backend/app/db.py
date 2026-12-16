"""Database engine and session handling (SQLite locally, Postgres in production)."""

import os
from collections.abc import Iterator

from sqlalchemy import MetaData, create_engine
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


def _make_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        # A Lambda instance serves one request at a time, and many instances may run at once: keep each one's
        # share of Neon's connection limit small. Frozen instances can hold dead connections, hence the recycle.
        return create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=2, pool_recycle=300)
    return create_engine(url, pool_pre_ping=True)


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
