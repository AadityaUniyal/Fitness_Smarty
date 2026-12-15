from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.her.service import eligibility, nutrient_summary
from app.models import User
from app.routers.dates import client_today
from app.schemas import HerNutrientsOut, HerStatusOut

router = APIRouter(prefix="/api/her", tags=["her"])


@router.get("/status", response_model=HerStatusOut)
def status(today: date = Depends(client_today), user: User = Depends(get_current_user)):
    """Whether this user can open the women's section, and why not if she can't."""
    ok, reason = eligibility(user, today)
    return HerStatusOut(eligible=ok, reason=reason)


@router.get("/nutrients", response_model=HerNutrientsOut)
def nutrients(
    days: int = Query(7, ge=1, le=90),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ok, reason = eligibility(user, today)
    if not ok:
        raise HTTPException(403, reason)
    return nutrient_summary(db, user, today, days)
