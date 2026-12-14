from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import User, WeightEntry
from app.routers.dates import client_today
from app.routers.log import day_summary
from app.schemas import CoachOut, TargetOut, TodayOut, WeightOut
from app.services.coach_service import coach_summary, current_weight, target_for_week, week_start

router = APIRouter(prefix="/api", tags=["coach"])


def _require_onboarded(user: User) -> None:
    if not user.onboarded:
        raise HTTPException(409, "Finish setting up your profile first")


@router.get("/coach", response_model=CoachOut)
def coach(today: date = Depends(client_today), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_onboarded(user)
    return coach_summary(db, user, today)


@router.get("/today", response_model=TodayOut)
def today_view(
    today: date = Depends(client_today), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Everything the Today screen needs in one request."""
    _require_onboarded(user)
    target = target_for_week(db, user, week_start(today))
    latest = db.scalars(
        select(WeightEntry).where(WeightEntry.user_id == user.id).order_by(WeightEntry.measured_on.desc()).limit(1)
    ).first()
    trend = current_weight(db, user, today)
    return TodayOut(
        date=today,
        target=TargetOut.model_validate(target, from_attributes=True),
        day=day_summary(db, user, today),
        latest_weight=WeightOut.model_validate(latest) if latest else None,
        trend_kg=round(trend, 2) if trend is not None else None,
    )
