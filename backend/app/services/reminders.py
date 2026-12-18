"""Push reminders: which one, if any, each person gets in each of three daily slots, and sending it.

Slots (IST): morning 08:00, lunch 13:00, evening 19:30, triggered by GitHub Actions (.github/workflows/jobs.yml).
Rules, chosen to help rather than nag:

* A reminder is only for a habit the person already has: weigh-in reminders for someone who weighed on 3 or more
  of the last 14 days, meal reminders for someone who logged on 3 or more of the last 7, workout reminders for
  someone with a training plan who trained in the last 14 days. Nobody is pushed into a habit they never chose.
* Only when it is still undone today, at most one per slot and two a day, never for demo accounts, and each kind
  can be switched off in Me.
* Morning: weigh in. Lunch: log food if nothing is logged yet. Evening: today's workout if it is a training day
  and nothing is logged; otherwise log food if nothing is logged yet.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import LogEntry, PushLog, PushSubscription, TrainingProfile, User, WeightEntry, WorkoutSet
from app.training.program import weekdays_for

logger = logging.getLogger("smarty.reminders")

Slot = Literal["morning", "lunch", "evening"]
SLOTS: tuple[Slot, ...] = ("morning", "lunch", "evening")
MAX_PER_DAY = 2


@dataclass(frozen=True)
class Reminder:
    kind: Literal["weigh_in", "meals", "workout"]
    title: str
    body: str
    url: str


def push_enabled() -> bool:
    s = get_settings()
    return bool(s.vapid_public_key and s.vapid_private_key)


def _days_with(db: Session, model, column, user_id: int, since: date, until: date) -> int:
    """Distinct days from ``since`` to ``until`` with at least one row of ``model``."""
    return db.scalar(
        select(func.count(func.distinct(column))).where(model.user_id == user_id, column >= since, column <= until)
    )


def choose(db: Session, user: User, day: date, slot: Slot) -> Reminder | None:
    """The reminder for ``user`` in ``slot`` on ``day``, or None."""
    if user.is_demo or not user.onboarded:
        return None

    def weighed(since: date, until: date) -> int:
        return _days_with(db, WeightEntry, WeightEntry.measured_on, user.id, since, until)

    def logged(since: date, until: date) -> int:
        return _days_with(db, LogEntry, LogEntry.eaten_on, user.id, since, until)

    def trained(since: date, until: date) -> int:
        return _days_with(db, WorkoutSet, WorkoutSet.performed_on, user.id, since, until)

    def meals() -> Reminder | None:
        if (
            user.remind_meals
            and logged(day, day) == 0
            and logged(day - timedelta(days=7), day - timedelta(days=1)) >= 3
        ):
            what = "lunch" if slot == "lunch" else "today's meals"
            return Reminder(
                "meals", "Log your food", f"Nothing logged yet today. Type {what} the way you'd say it.", "/log"
            )
        return None

    if slot == "morning":
        if (
            user.remind_weigh_in
            and weighed(day, day) == 0
            and weighed(day - timedelta(days=14), day - timedelta(days=1)) >= 3
        ):
            return Reminder(
                "weigh_in", "Morning weigh-in", "Step on the scale before breakfast: it keeps your plan accurate.", "/"
            )
        return None
    if slot == "lunch":
        return meals()
    profile = db.get(TrainingProfile, user.id)
    if (
        user.remind_workout
        and profile is not None
        and day.weekday() in weekdays_for(profile.days_per_week, profile.weekdays)
        and trained(day, day) == 0
        and trained(day - timedelta(days=14), day - timedelta(days=1)) >= 1
    ):
        return Reminder(
            "workout", "Today's workout", "Your session is waiting. Open live mode and go set by set.", "/train/live"
        )
    return meals()


def send_to_user(db: Session, user: User, reminder: Reminder) -> int:
    """Send to each of the user's devices; drop subscriptions the push service says are gone. Returns how many
    devices accepted it."""
    from pywebpush import WebPushException, webpush  # imported here: only needed when push is configured

    s = get_settings()
    payload = json.dumps({"title": reminder.title, "body": reminder.body, "url": reminder.url, "tag": reminder.kind})
    sent = 0
    for sub in db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id)).all():
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload,
                vapid_private_key=s.vapid_private_key,
                vapid_claims={"sub": s.vapid_subject or s.public_app_url},
                ttl=4 * 3600,  # a reminder is stale after a few hours
                timeout=10,
            )
            sent += 1
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):  # unsubscribed or expired
                db.delete(sub)
            else:
                logger.warning("push failed with status %s", status)
    db.commit()
    return sent


def run_slot(db: Session, day: date, slot: Slot) -> tuple[int, int]:
    """Send this slot's reminders to everyone with a subscription. Returns (people reminded, failures)."""
    reminded = failed = 0
    user_ids = db.scalars(select(PushSubscription.user_id).distinct()).all()
    for user_id in user_ids:
        user = db.get(User, user_id)
        if user is None:
            continue
        try:
            already = db.scalar(
                select(func.count()).select_from(PushLog).where(PushLog.user_id == user.id, PushLog.day == day)
            )
            if already >= MAX_PER_DAY or db.scalar(
                select(PushLog).where(PushLog.user_id == user.id, PushLog.day == day, PushLog.slot == slot)
            ):
                continue
            reminder = choose(db, user, day, slot)
            if reminder is None:
                continue
            # Record first, so a retried job never sends the same reminder twice.
            log = PushLog(user_id=user.id, day=day, slot=slot, kind=reminder.kind)
            db.add(log)
            db.commit()
            log.sent = send_to_user(db, user, reminder)
            db.commit()
            reminded += 1
        except Exception:
            db.rollback()
            failed += 1
            logger.exception("reminder failed for a user")
    return reminded, failed
