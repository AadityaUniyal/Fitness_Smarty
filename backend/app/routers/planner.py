"""Daily meal planner: propose a day of meals for the coach's target, and measure how closely it was followed."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import MealPlan, User
from app.nutrition.catalog import get_catalog
from app.planner.optimise import Targets, meets_target
from app.planner.service import MenuError, adherence, make_plan, swap_in_plan
from app.routers.dates import client_today
from app.schemas import AdherenceOut, MealPlanIn, MealPlanOut, PlanSwapIn

router = APIRouter(prefix="/api/plan", tags=["planner"])


def _require_onboarded(user: User) -> None:
    if user.sex is None or user.goal_kind is None:
        raise HTTPException(409, "Finish onboarding first")


def _check_day(day: date, today: date) -> None:
    if not 0 <= (day - today).days <= 1:
        raise HTTPException(422, "Plans can be made for today or tomorrow")


def plan_out(row: MealPlan) -> dict:
    t = row.targets
    totals = {
        "kcal": round(sum(i["kcal"] for i in row.items)),
        "protein": round(sum(i["protein_g"] for i in row.items), 1),
        "carbs": round(sum(i["carbs_g"] for i in row.items), 1),
        "fat": round(sum(i["fat_g"] for i in row.items), 1),
    }
    ok = meets_target(Targets(t["kcal"], t["protein"], t["carbs"], t["fat"]), totals)
    notes = []
    if totals["protein"] < 0.9 * t["protein"]:
        if row.menu:
            extra = "curd, milk, sprouts or hung curd" if row.veg else "eggs, curd, milk or sprouts"
            notes.append(
                f"Protein comes to {totals['protein']:.0f} g of your {t['protein']:.0f} g target: today's mess food "
                f"can't reach it within your calories. An extra katori of dal, or {extra}, would help."
            )
        else:
            # A vegetarian plan never suggests meat, fish or eggs.
            sources = "Paneer, soya, curd, dal or chana" if row.veg else "Paneer, soya, curd, eggs, chicken or fish"
            notes.append(
                f"Protein comes to {totals['protein']:.0f} g of your {t['protein']:.0f} g target: these foods can't "
                f"reach it within your calories. {sources} dishes you eat often would help."
            )
    if abs(totals["kcal"] - t["kcal"]) > 0.05 * t["kcal"]:
        notes.append(f"This plan is {totals['kcal']:.0f} kcal, more than 5% from your {t['kcal']:.0f} kcal target.")
    if totals["fat"] > 1.15 * t["fat"]:
        notes.append(f"Fat comes to {totals['fat']:.0f} g, above your {t['fat']:.0f} g target.")
    if row.menu:
        addons = list(dict.fromkeys(i["name"] for i in row.items if i.get("addon")))
        if addons:
            notes.append("Beyond the mess, keep or buy: " + ", ".join(addons) + ".")
        catalog = get_catalog()
        served = [catalog.get(c) for codes in row.menu.values() for c in codes]
        flagged = [f.name for f in served if f is not None and f.quality_flags]
        if flagged:
            notes.append("Left out because their nutrient data looks wrong: " + ", ".join(dict.fromkeys(flagged)) + ".")
    else:
        known = sum(1 for i in row.items if i["familiar"])
        notes.append(f"{known} of {len(row.items)} foods are ones you've logged in the last 30 days.")
    return {
        "day": row.day,
        "veg": row.veg,
        "menu": row.menu,
        "method": row.method,
        "targets": t,
        "totals": totals,
        "items": row.items,
        "meets_target": ok,
        "notes": notes,
    }


@router.post("", response_model=MealPlanOut)
def create_plan(
    body: MealPlanIn,
    day: date = Query(..., description="The day to plan: today or tomorrow"),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Make (or remake) the plan for a day. Remaking replaces the earlier plan for that day."""
    _require_onboarded(user)
    _check_day(day, today)
    if body.menu:
        catalog = get_catalog()
        unknown = [c for codes in body.menu.values() for c in codes if catalog.get(c) is None]
        if unknown:
            raise HTTPException(422, f"Unknown food code: {unknown[0]}")
    try:
        row = make_plan(db, user, day, body.veg, body.menu)
    except MenuError as e:
        raise HTTPException(422, str(e)) from e
    if row is None:
        raise HTTPException(422, "No plan fits these foods")
    return plan_out(row)


@router.post("/swap", response_model=MealPlanOut)
def swap_dish(
    body: PlanSwapIn,
    day: date = Query(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Swap one dish: the rest of the day stays, and that meal is re-planned without it."""
    row = db.scalar(select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day == day))
    if row is None:
        raise HTTPException(404, "No plan for this day")
    if not any(i["meal"] == body.meal and i["code"] == body.code for i in row.items):
        raise HTTPException(422, "That dish isn't in this meal")
    swapped = swap_in_plan(db, user, row, body.meal, body.code)
    if swapped is None:
        raise HTTPException(422, "Nothing else fits this meal")
    return plan_out(swapped)


@router.get("", response_model=MealPlanOut)
def get_plan(
    day: date = Query(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.scalar(select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day == day))
    if row is None:
        raise HTTPException(404, "No plan for this day")
    return plan_out(row)


@router.get("/adherence", response_model=AdherenceOut)
def get_adherence(
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """For each planned day before today: the share of planned calories that was logged, food by food."""
    return adherence(db, user, today)
