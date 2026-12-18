"""Scheduled jobs, triggered from outside because the free server sleeps (docs/ROADMAP_DESIGN.md, section 6.3).

GitHub Actions calls ``POST /api/jobs/<name>`` with the shared secret in ``X-Job-Token``. Each (job, period) runs to
completion once: a finished period is a no-op, a failed or abandoned one is retried. Nothing here is needed for the
app to be correct: weekly targets and roadmap decisions are also made on the first request of the week.

``GET /api/jobs/funnel`` sits behind the same token: the owner reads the sign-up funnel there (app/events.py).
"""

from __future__ import annotations

import hmac
import logging
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.auth import remove_expired_revoked_tokens
from app.config import get_settings
from app.db import get_db
from app.models import Goal, JobRun, User
from app.ratelimit import remove_idle_buckets
from app.schemas import FunnelOut
from app.services.coach_service import target_for_week, week_start
from app.services.demo_service import remove_expired_demo_users
from app.services.reminders import push_enabled, run_slot

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
logger = logging.getLogger("smarty.jobs")

# Most users are in India, so job periods follow IST; anyone elsewhere still gets their week on first request.
JOB_TZ = ZoneInfo("Asia/Kolkata")
STALE_AFTER = timedelta(minutes=30)
JOBS = ("weekly-replan", "cleanup", "reminders")


def _check_token(x_job_token: str | None = Header(default=None)) -> None:
    expected = get_settings().job_token
    if not expected:
        raise HTTPException(404, "Not found")
    if not x_job_token or not hmac.compare_digest(x_job_token, expected):
        raise HTTPException(401, "Wrong job token")


def job_today() -> date:
    return datetime.now(JOB_TZ).date()


def reminder_slot(hour: int) -> str:
    """The reminder slot an IST hour belongs to: morning before 11, lunch before 16, evening after."""
    return "morning" if hour < 11 else ("lunch" if hour < 16 else "evening")


def _period(job: str, today: date) -> str:
    if job == "weekly-replan":
        return week_start(today).isoformat()
    if job == "reminders":
        return f"{today.isoformat()}-{reminder_slot(datetime.now(JOB_TZ).hour)}"
    return today.isoformat()


def _start(db: Session, job: str, period: str) -> JobRun | None:
    """Claim the (job, period), or None if it is finished or still running elsewhere."""
    run = db.scalar(select(JobRun).where(JobRun.job == job, JobRun.period == period))
    now = datetime.now(UTC)
    if run is None:
        run = JobRun(job=job, period=period, status="running", attempts=1, processed=0)
        db.add(run)
        db.commit()
        return run
    started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=UTC)
    if run.status == "done" or (run.status == "running" and now - started < STALE_AFTER):
        return None
    run.status, run.attempts, run.started_at, run.detail = "running", run.attempts + 1, now, None
    db.commit()
    return run


def weekly_replan(db: Session, today: date) -> tuple[int, int]:
    """Make this week's roadmap decision and target for everyone with an active goal. Returns (done, failed)."""
    start = week_start(today)
    ids = db.scalars(select(Goal.user_id).where(Goal.active.is_(True)).distinct()).all()
    done = failed = 0
    for user_id in ids:
        user = db.get(User, user_id)
        if user is None or not user.onboarded:
            continue
        try:
            target_for_week(db, user, start)
            done += 1
        except Exception:  # one person's bad data must not stop everyone else's week
            db.rollback()
            failed += 1
            logger.exception("weekly-replan failed for a user")
    return done, failed


@router.get("/funnel", response_model=FunnelOut, dependencies=[Depends(_check_token)])
def funnel(
    weeks: int = Query(12, ge=1, le=104, description="How many signup weeks to look back, this one included"),
    today: date | None = Query(None, description="Count as of this IST date instead of today"),
    db: Session = Depends(get_db),
):
    """Sign-up funnel per signup-week cohort, without demo accounts: signed up, setup finished, first log, and the
    week-1 and week-4 returns, each marked not yet due until the cohort reaches the window."""
    return events.funnel(db, today or events.today(), weeks)


@router.post("/{name}", dependencies=[Depends(_check_token)])
def run_job(name: str, db: Session = Depends(get_db)):
    if name not in JOBS:
        raise HTTPException(404, "Unknown job")
    today = job_today()
    period = _period(name, today)
    run = _start(db, name, period)
    if run is None:
        existing = db.scalar(select(JobRun).where(JobRun.job == name, JobRun.period == period))
        return {"job": name, "period": period, "status": existing.status, "skipped": True}
    try:
        if name == "weekly-replan":
            done, failed = weekly_replan(db, today)
            run.processed, run.detail = done, f"{failed} failed" if failed else None
        elif name == "reminders":
            if not push_enabled():
                run.detail = "push not configured"
            else:
                reminded, failed = run_slot(db, today, reminder_slot(datetime.now(JOB_TZ).hour))
                run.processed, run.detail = reminded, f"{failed} failed" if failed else None
        else:
            remove_expired_demo_users(db)
            remove_idle_buckets(db)
            remove_expired_revoked_tokens(db)
        run.status, run.finished_at = "done", datetime.now(UTC)
        db.commit()
    except Exception as exc:
        db.rollback()
        run = db.scalar(select(JobRun).where(JobRun.job == name, JobRun.period == period))
        run.status, run.detail = "failed", type(exc).__name__
        db.commit()
        raise
    return {"job": name, "period": period, "status": run.status, "processed": run.processed, "skipped": False}
