from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.her.service import eligibility, nutrient_summary
from app.her.suggest import suggestions
from app.models import User
from app.routers.dates import client_today
from app.schemas import HerNutrientsOut, HerStatusOut, HerSuggestionsOut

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


@router.get("/suggestions", response_model=HerSuggestionsOut)
def suggest(
    days: int = Query(7, ge=3, le=30),
    budget: int = Query(250, ge=100, le=500, description="Most calories the suggestions may add per day"),
    veg: bool = Query(True, description="Only vegetarian foods"),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """A few everyday foods that would close this period's iron, calcium and folate gaps within the budget."""
    ok, reason = eligibility(user, today)
    if not ok:
        raise HTTPException(403, reason)
    return suggestions(db, user, today, days, budget, veg)
