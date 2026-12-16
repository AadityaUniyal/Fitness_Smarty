"""Token-bucket rate limiting for the endpoints worth abusing (sign-in, sign-up, demo accounts).

Each (rule, client IP) pair has a bucket holding up to `capacity` tokens that refills at a steady
rate; a request spends one token or is refused with 429. This allows short bursts while capping the
sustained rate, and costs O(1) time and memory per client.

Buckets live in the database (table rate_limit_buckets), so every server instance shares them. That costs
three small queries on the few endpoints that are limited, and nothing anywhere else.

The client IP comes from `client_ip`, never from the leftmost X-Forwarded-For entry: proxies append to
that header, so its first entry is whatever the client sent, and changing it on every request used to
skip the limit entirely.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable

from fastapi import HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models import RateLimitBucket

logger = logging.getLogger("smarty")
_warned_missing_header = False


def client_ip(request: Request) -> str:
    """The caller's address as set by infrastructure the client can't write to (see Settings.client_ip_source)."""
    global _warned_missing_header
    mode = get_settings().client_ip_mode
    if mode == "cf-connecting-ip":
        ip = request.headers.get("cf-connecting-ip", "").strip()
        if ip:
            return ip
        if not _warned_missing_header:
            _warned_missing_header = True
            logger.warning("CF-Connecting-IP missing: rate limits fall back to the connection address")
    elif mode == "xff-last":
        hosts = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
        if hosts:
            return hosts[-1]
    return request.client.host if request.client else "unknown"


class TokenBucket:
    """Up to `capacity` requests per `per_seconds` for each key, kept in the database.

    Every server instance reads and writes the same row, locked for the update, so running several instances
    doesn't multiply the allowance, and a restart doesn't reset it. The clock is wall time because it is
    compared across machines.
    """

    def __init__(self, capacity: int, per_seconds: float, clock: Callable[[], float] = time.time):
        self.capacity = float(capacity)
        self.refill_per_second = capacity / per_seconds
        self._clock = clock

    def take(self, key: str) -> float:
        """Spend a token for `key`. Returns 0 if allowed, else the seconds until a token is available."""
        now = self._clock()
        with SessionLocal() as db, db.begin():
            insert = postgres_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
            db.execute(
                insert(RateLimitBucket)
                .values(key=key, tokens=self.capacity, updated=now)
                .on_conflict_do_nothing(index_elements=["key"])
            )
            bucket = db.execute(
                select(RateLimitBucket).where(RateLimitBucket.key == key).with_for_update()
            ).scalar_one()
            tokens = min(self.capacity, bucket.tokens + max(0.0, now - bucket.updated) * self.refill_per_second)
            bucket.updated = now
            if tokens >= 1:
                bucket.tokens = tokens - 1
                return 0.0
            bucket.tokens = tokens
            return (1 - tokens) / self.refill_per_second


def remove_idle_buckets(db: Session, idle_seconds: float = 86_400) -> None:
    """Forget clients not seen for a day: their buckets are full again anyway. Runs at server start."""
    db.execute(delete(RateLimitBucket).where(RateLimitBucket.updated < time.time() - idle_seconds))
    db.commit()


def rate_limit(name: str, capacity: int, per_seconds: float) -> Callable[[Request], None]:
    """FastAPI dependency allowing `capacity` requests per `per_seconds` per client IP for this rule."""
    bucket = TokenBucket(capacity, per_seconds)

    def dependency(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        wait = bucket.take(f"{name}:{client_ip(request)}")
        if wait > 0:
            raise HTTPException(
                429,
                "Too many attempts. Please wait a moment and try again.",
                headers={"Retry-After": str(math.ceil(wait))},
            )

    return dependency
