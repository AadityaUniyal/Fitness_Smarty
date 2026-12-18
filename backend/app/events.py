"""Privacy-respecting product events for the sign-up funnel (docs/ROADMAP_DESIGN.md, Phase 5).

Each person has at most one row per event, holding only their user id, the event name and the day: no time of
day, IP address, user agent, device, or anything about what they logged. Demo accounts never record events.

* ``setup_finished``: the profile was saved complete for the first time (``User.onboarded`` turned true), which is
  when the app opens up. Picking a look comes after it and is optional.
* ``first_log``: the first meal entry saved.
* ``week1_return`` and ``week4_return``: any signed-in use on days 7-13 and 28-34 after the signup day.

Returns cost no write on every request: ``get_current_user`` compares ``users.last_seen_on`` with today and calls
``note_visit`` only on a person's first request of the day, which is the only time the windows are checked.

Days are counted in Indian Standard Time, like the scheduled jobs (app/routers/jobs.py), so a person's signup
day, day count and signup week don't depend on the server's clock zone or on the browser.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import ProductEvent, User

logger = logging.getLogger("smarty.events")

EVENT_TZ = ZoneInfo("Asia/Kolkata")
SETUP_FINISHED = "setup_finished"
FIRST_LOG = "first_log"
WEEK1_RETURN = "week1_return"
WEEK4_RETURN = "week4_return"
# Days after the signup day (day 0) on which any signed-in use counts as a return, both ends included.
RETURN_WINDOWS: dict[str, tuple[int, int]] = {WEEK1_RETURN: (7, 13), WEEK4_RETURN: (28, 34)}
EVENTS = (SETUP_FINISHED, FIRST_LOG, WEEK1_RETURN, WEEK4_RETURN)
_INSERTS = {"postgresql": postgresql.insert, "sqlite": sqlite.insert}


def today() -> date:
    return datetime.now(EVENT_TZ).date()


def signup_day(created_at: datetime) -> date:
    """The IST day an account was made. SQLite drops the timezone on read; every stored time is UTC."""
    moment = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
    return moment.astimezone(EVENT_TZ).date()


def return_event(days_since_signup: int) -> str | None:
    for event, (first, last) in RETURN_WINDOWS.items():
        if first <= days_since_signup <= last:
            return event
    return None


def record(db: Session, user: User, event: str, on: date | None = None) -> None:
    """Add the event for this person unless they already have it. Part of the caller's transaction: it is kept
    only when the caller commits. Two requests racing to add the same event leave one row."""
    if user.is_demo:
        return
    if event not in EVENTS:
        raise ValueError(f"Unknown product event {event!r}")
    insert = _INSERTS[db.get_bind().dialect.name]
    statement = insert(ProductEvent.__table__).values(user_id=user.id, event=event, day=on or today())
    db.execute(statement.on_conflict_do_nothing(index_elements=["user_id", "event"]))


def note_visit(db: Session, user: User, on: date) -> None:
    """The person's first signed-in request of the day: remember the day and, inside a return window, record the
    return. Called only when ``last_seen_on`` differs from ``on``, so at most one write per person per day.

    It never fails the request it rides on: a database error is logged and rolled back, and the next request
    tries again (the rollback also undoes ``last_seen_on``)."""
    previous = user.last_seen_on
    try:
        user.last_seen_on = on
        start = signup_day(user.created_at)
        event = return_event((on - start).days)
        # An earlier visit in the same window already recorded it: its day and its event were committed together.
        if event is not None and (previous is None or return_event((previous - start).days) != event):
            record(db, user, event, on)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.warning("Could not record a visit", exc_info=True)


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def funnel(db: Session, as_of: date, weeks: int) -> dict:
    """Counts per signup-week cohort (weeks start on Monday, IST) for the last ``weeks`` weeks up to ``as_of``,
    without demo accounts. Only weeks in which someone signed up are listed.

    A return window has three states for a cohort: ``not_yet_due`` while nobody in it has reached the window's
    first day (``count`` is null, not 0), ``open`` while some have but the window hasn't closed for everyone yet
    (``count`` can still grow), and ``final``. ``reached`` is how many people in the cohort the window has opened
    for, which is the right denominator for an ``open`` count."""
    first_week = _week_start(as_of) - timedelta(weeks=weeks - 1)
    # Stored times are UTC (SQLite keeps them without a zone), so the bounds are compared in UTC.
    since = datetime.combine(first_week, time.min, tzinfo=EVENT_TZ).astimezone(UTC)
    until = datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=EVENT_TZ).astimezone(UTC)
    in_range = (User.is_demo.is_(False), User.created_at >= since, User.created_at < until)

    joined = db.execute(select(User.id, User.created_at).where(*in_range)).all()
    reached: dict[int, set[str]] = defaultdict(set)
    rows = db.execute(
        select(ProductEvent.user_id, ProductEvent.event)
        .join(User, User.id == ProductEvent.user_id)
        .where(*in_range, ProductEvent.day <= as_of)
    )
    for user_id, event in rows:
        reached[user_id].add(event)

    cohorts: dict[date, list[tuple[int, date]]] = defaultdict(list)
    for user_id, created_at in joined:
        day = signup_day(created_at)
        cohorts[_week_start(day)].append((user_id, day))

    out = []
    for week in sorted(cohorts):
        members = cohorts[week]
        row: dict = {"week_start": week.isoformat(), "signed_up": len(members)}
        for event in (SETUP_FINISHED, FIRST_LOG):
            row[event] = sum(event in reached[uid] for uid, _ in members)
        for event, (first, last) in RETURN_WINDOWS.items():
            opened = sum((as_of - day).days >= first for _, day in members)
            if opened == 0:
                row[event] = {"status": "not_yet_due", "count": None, "reached": 0}
                continue
            closed = all((as_of - day).days > last for _, day in members)
            count = sum(event in reached[uid] for uid, _ in members)
            row[event] = {"status": "final" if closed else "open", "count": count, "reached": opened}
        out.append(row)
    return {
        "as_of": as_of.isoformat(),
        "timezone": str(EVENT_TZ),
        "windows": {event: list(days) for event, days in RETURN_WINDOWS.items()},
        "cohorts": out,
    }
