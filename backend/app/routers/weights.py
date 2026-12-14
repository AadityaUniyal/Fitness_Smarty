from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import User, WeightEntry
from app.schemas import TrendPoint, WeightIn, WeightOut
from app.services.coach_service import trend_series

router = APIRouter(prefix="/api/weights", tags=["weights"])


@router.put("", response_model=WeightOut)
def upsert_weight(body: WeightIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One weigh-in per day; logging again on the same day replaces it."""
    if body.measured_on > date.today() + timedelta(days=1):
        raise HTTPException(422, "Weigh-in date is in the future")
    entry = db.scalar(
        select(WeightEntry).where(WeightEntry.user_id == user.id, WeightEntry.measured_on == body.measured_on)
    )
    if entry is None:
        entry = WeightEntry(user_id=user.id, measured_on=body.measured_on, weight_kg=body.weight_kg)
        db.add(entry)
    else:
        entry.weight_kg = body.weight_kg
    db.commit()
    return entry


@router.get("", response_model=list[WeightOut])
def list_weights(
    days: int = Query(90, ge=7, le=730), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    since = date.today() - timedelta(days=days)
    return db.scalars(
        select(WeightEntry)
        .where(WeightEntry.user_id == user.id, WeightEntry.measured_on >= since)
        .order_by(WeightEntry.measured_on)
    ).all()


@router.get("/trend", response_model=list[TrendPoint])
def get_trend(
    days: int = Query(90, ge=7, le=730), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    today = date.today()
    return trend_series(db, user, today - timedelta(days=days), today)


@router.delete("/{weight_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_weight(weight_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    entry = db.get(WeightEntry, weight_id)
    if entry is None or entry.user_id != user.id:
        raise HTTPException(404, "Weigh-in not found")
    db.delete(entry)
    db.commit()
