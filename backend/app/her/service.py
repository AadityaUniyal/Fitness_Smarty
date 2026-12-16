"""Eligibility and nutrient summaries for the women's section."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.age import is_adult, latest_adult_birth_year
from app.her.reference import ADULT_WOMEN, SOURCE
from app.models import LogEntry, User
from app.nutrition.catalog import get_catalog


def eligibility(user: User, today: date) -> tuple[bool, str | None]:
    if not user.onboarded:
        return False, "Finish setting up your profile first."
    if user.sex != "female":
        return False, "Sakhi is a space for women. Your profile says male."
    # Profiles can no longer be saved with a younger birth year, but accounts made before that rule could exist.
    if not is_adult(user.birth_year, today):
        return False, f"Sakhi is for adults: born in {latest_adult_birth_year(today)} or earlier."
    return True, None


def nutrient_summary(db: Session, user: User, today: date, days: int) -> dict:
    """Daily iron, calcium and folate from logged foods over the last ``days`` days (today included).

    Values come from the food table at read time (food code x grams), so meals logged before these nutrients
    were added count too. Custom foods have no micronutrient data; ``coverage`` is the share of logged calories
    whose micronutrients are known, so a low number means the totals understate intake.
    """
    start = today - timedelta(days=days - 1)
    entries = db.scalars(
        select(LogEntry).where(LogEntry.user_id == user.id, LogEntry.eaten_on >= start, LogEntry.eaten_on <= today)
    ).all()
    catalog = get_catalog()
    keys = [r.key for r in ADULT_WOMEN]
    per_day: dict[date, dict[str, float]] = defaultdict(lambda: dict.fromkeys(keys, 0.0))
    kcal_total: dict[date, float] = defaultdict(float)
    kcal_known: dict[date, float] = defaultdict(float)
    for e in entries:
        kcal_total[e.eaten_on] += e.kcal
        food = catalog.get(e.food_code) if e.food_code else None
        if food is None:
            per_day[e.eaten_on]  # a logged day with nothing known still counts as a day
            continue
        micro = food.micronutrients_for(e.grams)
        if all(micro[k] is not None for k in keys):
            kcal_known[e.eaten_on] += e.kcal
        for k in keys:
            if micro[k] is not None:
                per_day[e.eaten_on][k] += micro[k]
    logged_days = sorted(per_day)
    total_kcal = sum(kcal_total.values())
    return {
        "days": days,
        "logged_days": len(logged_days),
        "coverage": round(sum(kcal_known.values()) / total_kcal, 3) if total_kcal else None,
        "source": SOURCE,
        "nutrients": [
            {
                "key": r.key,
                "label": r.label,
                "unit": r.unit,
                "ear": r.ear,
                "rda": r.rda,
                "average": round(sum(per_day[d][r.key] for d in logged_days) / len(logged_days), 1)
                if logged_days
                else None,
                "days_at_ear": sum(per_day[d][r.key] >= r.ear for d in logged_days),
            }
            for r in ADULT_WOMEN
        ],
        "daily": [
            {"date": d, **{k: round(v, 1) for k, v in per_day[d].items()}, "kcal": round(kcal_total[d], 1)}
            for d in logged_days
        ],
    }


MEAL_ORDER = ("breakfast", "lunch", "dinner", "snack")


def meal_patterns(db: Session, user: User, today: date, days: int) -> dict:
    """Meals by day with protein and fibre, for spotting one's own patterns. Sets no targets: the 2023
    international PCOS guideline (Teede et al., Hum Reprod 38:1655, rec. 3.3.1) found no evidence that any one
    diet composition is better than another, so Sakhi describes rather than prescribes.

    Fibre comes from the food table (code x grams); custom foods have none, so ``fibre_coverage`` is the share of
    logged calories whose fibre is known."""
    start = today - timedelta(days=days - 1)
    entries = db.scalars(
        select(LogEntry).where(LogEntry.user_id == user.id, LogEntry.eaten_on >= start, LogEntry.eaten_on <= today)
    ).all()
    catalog = get_catalog()
    meals: dict[tuple[date, str], dict[str, float]] = defaultdict(
        lambda: dict.fromkeys(("kcal", "protein_g", "fibre_g", "carbs_g"), 0.0)
    )
    kcal_total = kcal_known = 0.0
    for e in entries:
        m = meals[(e.eaten_on, e.meal)]
        m["kcal"] += e.kcal
        m["protein_g"] += e.protein_g
        m["carbs_g"] += e.carbs_g
        kcal_total += e.kcal
        food = catalog.get(e.food_code) if e.food_code else None
        if food is not None:
            m["fibre_g"] += food.fibre_100g * e.grams / 100
            kcal_known += e.kcal
    logged_days = sorted({d for d, _ in meals})
    by_day = [
        {
            "date": d,
            "meals": [
                {"meal": meal, **{k: round(v, 1) for k, v in meals[(d, meal)].items()}}
                for meal in MEAL_ORDER
                if (d, meal) in meals
            ],
        }
        for d in logged_days
    ]
    main_meals = [m for day in by_day for m in day["meals"] if m["meal"] != "snack"]
    n = len(logged_days)
    return {
        "days": days,
        "logged_days": n,
        "fibre_coverage": round(kcal_known / kcal_total, 3) if kcal_total else None,
        "days_with": {meal: sum(any(m["meal"] == meal for m in day["meals"]) for day in by_day) for meal in MEAL_ORDER},
        "avg_fibre_g": round(sum(m["fibre_g"] for day in by_day for m in day["meals"]) / n, 1) if n else None,
        "avg_protein_per_main_meal_g": round(sum(m["protein_g"] for m in main_meals) / len(main_meals), 1)
        if main_meals
        else None,
        "by_day": by_day,
    }
