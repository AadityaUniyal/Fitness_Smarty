"""Daily activity/recovery metrics (steps, sleep, water) and cardio sessions.

Note: the adaptive coach already estimates expenditure from weight trend and logged food,
so activity data is never added to calorie targets (that would double-count burn).
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.idempotency import find_by_client_id, resolve_client_id
from app.models import CardioSession, DailyMetric, User
from app.routers.dates import client_today
from app.schemas import CardioSessionIn, CardioSessionOut, DailyMetricIn, DailyMetricOut

router = APIRouter(prefix="/api/activity", tags=["activity"])


@router.put("/day", response_model=DailyMetricOut)
def upsert_day(
    body: DailyMetricIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(DailyMetric, (user.id, body.day))
    if row is None:
        row = DailyMetric(
            user_id=user.id,
            day=body.day,
            steps=body.steps,
            sleep_min=body.sleep_min,
            water_ml=body.water_ml,
        )
        db.add(row)
    else:
        for field in ("steps", "sleep_min", "water_ml"):
            val = getattr(body, field)
            if val is not None:
                setattr(row, field, val)
    db.commit()
    db.refresh(row)
    return row


@router.get("")
def get_activity(
    days: int = Query(14, ge=1, le=90),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    since = today - timedelta(days=days - 1)
    metrics = db.scalars(
        select(DailyMetric)
        .where(DailyMetric.user_id == user.id, DailyMetric.day >= since, DailyMetric.day <= today)
        .order_by(DailyMetric.day.desc())
    ).all()
    cardio = db.scalars(
        select(CardioSession)
        .where(CardioSession.user_id == user.id, CardioSession.day >= since, CardioSession.day <= today)
        .order_by(CardioSession.day.desc(), CardioSession.id.desc())
    ).all()
    week_start = today - timedelta(days=today.weekday())
    weekly_cardio_minutes = sum(c.minutes for c in cardio if c.day >= week_start)
    return {
        "days": [DailyMetricOut.model_validate(m).model_dump(mode="json") for m in metrics],
        "cardio": [CardioSessionOut.model_validate(c).model_dump(mode="json") for c in cardio],
        "weekly_cardio_minutes": weekly_cardio_minutes,
    }


@router.post("/cardio", response_model=CardioSessionOut, status_code=status.HTTP_201_CREATED)
def add_cardio(
    body: CardioSessionIn,
    response: Response,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", max_length=36),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cid = resolve_client_id(body.client_id, idempotency_key)
    existing = find_by_client_id(db, CardioSession, user.id, cid)
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return existing
    row = CardioSession(
        user_id=user.id,
        day=body.day,
        kind=body.kind,
        minutes=body.minutes,
        distance_km=body.distance_km,
        rpe=body.rpe,
        client_id=cid,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/cardio/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cardio(
    session_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(CardioSession, session_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Cardio session not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
