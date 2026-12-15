"""Eligibility and nutrient summaries for the women's section."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.her.reference import ADULT_WOMEN, SOURCE
from app.models import LogEntry, User
from app.nutrition.catalog import get_catalog

# Birth year alone can't tell a 17-year-old from an 18-year-old, so the gate needs a 19-year gap in calendar
# years: everyone let in is at least 18 on the day they open it.
MIN_YEAR_GAP = 19


def eligibility(user: User, today: date) -> tuple[bool, str | None]:
    if not user.onboarded:
        return False, "Finish setting up your profile first."
    if user.sex != "female":
        return False, "Sakhi is a space for women. Your profile says male."
    if today.year - user.birth_year < MIN_YEAR_GAP:
        return False, f"Sakhi is for adults: born in {today.year - MIN_YEAR_GAP} or earlier."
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
