"""Throwaway demo accounts pre-filled with simulated history.

A portfolio visitor can't log 4 weeks of food before the adaptive coach has anything to say, so
the demo account gets 8 weeks from the coach simulator (app.coach.simulate.demo_history). The
simulator only produces daily calorie totals; here each day's total is spread across a typical
Indian day of meals from the real food catalog, scaled to match. Everything shown in the demo is
labelled as simulated in the UI.
"""

from __future__ import annotations

import secrets
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.auth import hash_password
from app.coach import demo_history
from app.models import LogEntry, User, WeightEntry
from app.nutrition.catalog import FoodRecord, get_catalog
from app.services.coach_service import target_for_week, week_start

DEMO_WEEKS = 8
DEMO_TTL = timedelta(hours=24)

# (meal, [(food name as a user would type it, servings)]) — one template per day, rotating.
DAY_TEMPLATES = [
    [
        ("breakfast", [("poha", 1), ("chai", 1)]),
        ("lunch", [("roti", 2), ("dal", 1), ("aloo gobi", 1), ("rice", 0.5)]),
        ("snack", [("banana", 1)]),
        ("dinner", [("roti", 2), ("palak paneer", 1), ("raita", 0.5)]),
    ],
    [
        ("breakfast", [("aloo paratha", 2), ("dahi", 0.5), ("chai", 1)]),
        ("lunch", [("rajma", 1.5), ("rice", 1)]),
        ("snack", [("chai", 1), ("marie biscuit", 3)]),
        ("dinner", [("roti", 2), ("bhindi", 1), ("dal", 1)]),
    ],
    [
        ("breakfast", [("idli", 3), ("sambar", 1)]),
        ("lunch", [("veg pulao", 1), ("raita", 1)]),
        ("snack", [("almonds", 1)]),
        ("dinner", [("roti", 2), ("chole", 1), ("salad", 0.5)]),
    ],
    [
        ("breakfast", [("boiled egg", 2), ("brown bread", 2), ("milk", 1)]),
        ("lunch", [("roti", 3), ("matar paneer", 1)]),
        ("snack", [("apple", 1)]),
        ("dinner", [("khichdi", 1), ("dahi", 0.5)]),
    ],
]


def remove_expired_demo_users(db: Session) -> None:
    """Delete demo accounts older than DEMO_TTL. Runs when a demo starts and when the server starts."""
    cutoff = datetime.now(UTC) - DEMO_TTL
    for user in db.query(User).filter(User.is_demo.is_(True)).all():
        created = user.created_at if user.created_at.tzinfo else user.created_at.replace(tzinfo=UTC)
        if created < cutoff:
            db.delete(user)
    db.commit()


def _template_foods() -> dict[str, FoodRecord]:
    """Resolve each template food name once; fuzzy matching every item of every day took seconds."""
    catalog = get_catalog()
    names = {name for template in DAY_TEMPLATES for _, items in template for name, _ in items}
    return {name: catalog.match(name, limit=1)[0].food for name in names}


def _day_entries(
    user_id: int, day: date, kcal_total: float | None, template, foods: dict[str, FoodRecord]
) -> list[LogEntry]:
    """Log the template's foods, scaled to kcal_total (or at standard servings when None)."""
    planned = []
    for meal, items in template:
        for name, servings in items:
            food = foods[name]
            planned.append((meal, food, servings * (food.serving_g or 100.0)))
    template_kcal = sum(food.kcal_100g * grams / 100 for _, food, grams in planned)
    scale = 1.0 if kcal_total is None else min(1.8, max(0.5, kcal_total / template_kcal))
    entries = []
    for meal, food, grams in planned:
        g = round(grams * scale)
        n = food.nutrients_for(g)
        entries.append(
            LogEntry(
                user_id=user_id,
                eaten_on=day,
                meal=meal,
                food_code=food.code,
                name=food.name,
                portion_text=f"{g} g",
                grams=g,
                kcal=n["kcal"],
                protein_g=n["protein_g"],
                carbs_g=n["carbs_g"],
                fat_g=n["fat_g"],
            )
        )
    return entries


def create_demo_user(db: Session, today: date) -> User:
    remove_expired_demo_users(db)
    history = demo_history(seed=7, weeks=DEMO_WEEKS, start=today - timedelta(days=DEMO_WEEKS * 7))
    profile, goal = history["profile"], history["goal"]
    user = User(
        email=f"demo-{secrets.token_hex(6)}@demo.invalid",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        name="Demo user",
        is_demo=True,
        sex=profile.sex,
        birth_year=today.year - profile.age,
        height_cm=profile.height_cm,
        activity=profile.activity,
        goal_kind=goal.kind,
        goal_rate_kg_per_week=goal.rate_kg_per_week,
    )
    db.add(user)
    db.flush()
    db.add_all(
        WeightEntry(user_id=user.id, measured_on=d, weight_kg=round(w, 1)) for d, w in history["weights"].items()
    )
    foods = _template_foods()
    for i, (day, kcal) in enumerate(sorted(history["intakes"].items())):
        db.add_all(_day_entries(user.id, day, kcal, DAY_TEMPLATES[i % len(DAY_TEMPLATES)], foods))
    # Today's breakfast, so the Today screen isn't empty; the rest of the day is left for the visitor.
    db.add_all(_day_entries(user.id, today, None, DAY_TEMPLATES[0][:1], foods))
    db.commit()

    # Replay the weekly check-ins so the history chart shows how the coach adapted.
    monday = week_start(min(history["weights"]) + timedelta(days=7))
    while monday <= week_start(today):
        target_for_week(db, user, monday)
        monday += timedelta(days=7)
    return user
