"""Ordering writes that arrive from more than one device, or late from an offline queue.

Each write may carry ``recorded_at``: when the person made the change on their device. The newest recorded write
wins, whatever order the writes reach the server in. Device clocks can be wrong, so a time in the future is
treated as now (a phone set a day ahead cannot lock out every later edit), and a write without a time counts as
made now.
"""

from __future__ import annotations

from datetime import UTC, datetime


def as_utc(t: datetime) -> datetime:
    """SQLite hands back naive datetimes; everything stored is UTC."""
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


def recorded(t: datetime | None) -> datetime:
    now = datetime.now(UTC)
    return now if t is None else min(as_utc(t), now)


def is_stale(incoming: datetime, stored: datetime | None) -> bool:
    return stored is not None and incoming < as_utc(stored)
