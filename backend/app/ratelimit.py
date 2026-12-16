"""Token-bucket rate limiting for the endpoints worth abusing (sign-in, sign-up, demo accounts).

Each (rule, client IP) pair has a bucket holding up to `capacity` tokens that refills at a steady
rate; a request spends one token or is refused with 429. This allows short bursts while capping the
sustained rate, and costs O(1) time and memory per client.

Limits are per process: with several server instances each keeps its own buckets. That is enough
for a single small instance; a shared store (Redis) would be the next step at scale.

The client IP comes from `client_ip`, never from the leftmost X-Forwarded-For entry: proxies append to
that header, so its first entry is whatever the client sent, and changing it on every request used to
skip the limit entirely.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable

from fastapi import HTTPException, Request

from app.config import get_settings

MAX_TRACKED_CLIENTS = 10_000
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
    def __init__(self, capacity: int, per_seconds: float, clock: Callable[[], float] = time.monotonic):
        self.capacity = float(capacity)
        self.refill_per_second = capacity / per_seconds
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}  # key -> (tokens, last update time)
        self._lock = threading.Lock()

    def take(self, key: str) -> float:
        """Spend a token for `key`. Returns 0 if allowed, else the seconds until a token is available."""
        now = self._clock()
        with self._lock:
            tokens, last = self._buckets.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.refill_per_second)
            if tokens >= 1:
                self._buckets[key] = (tokens - 1, now)
                if len(self._buckets) > MAX_TRACKED_CLIENTS:
                    self._forget_idle(now)
                return 0.0
            self._buckets[key] = (tokens, now)
            return (1 - tokens) / self.refill_per_second

    def _forget_idle(self, now: float) -> None:
        # A bucket that would have refilled completely carries no information; drop it.
        full_after = self.capacity / self.refill_per_second
        self._buckets = {k: v for k, v in self._buckets.items() if now - v[1] < full_after}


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
