"""Shared idempotency helpers for offline-first endpoints (`client_id` or `Idempotency-Key`)."""

from __future__ import annotations

from typing import TypeVar

from fastapi import Header
from sqlalchemy import select
from sqlalchemy.orm import Session

T = TypeVar("T")


def resolve_client_id(
    body_client_id: str | None,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", max_length=36),
) -> str | None:
    return body_client_id or idempotency_key


def find_by_client_id(db: Session, model: type[T], user_id: int, client_id: str | None) -> T | None:
    if not client_id:
        return None
    return db.scalar(select(model).where(model.user_id == user_id, model.client_id == client_id))
