"""Throwaway demo accounts pre-filled with simulated history.

A portfolio visitor can't log 4 weeks of food before the adaptive coach has anything to say, so
the demo account gets 8 weeks from the coach simulator (app.coach.simulate.demo_history). The
simulator only produces daily calorie totals; here each day's total is spread across a typical
Indian day of meals from the real food catalog, scaled to match. It also gets a gym plan with 8 weeks
of simulated sets, so the trainer's charts and performance forecasts have something to show. Everything
shown in the demo is labelled as simulated in the UI.
"""

from __future__ import annotations

import math
import random
import secrets
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.coach import demo_history
from app.config import get_settings
from app.models import Goal, LogEntry, TrainingProfile, User, WeightEntry, WorkoutSet
from app.nutrition.catalog import FoodRecord, get_catalog
from app.services.coach_service import target_for_week, week_start
from app.training.program import build_program
from app.training.service import TARGET_REPS
from app.training.strength import autoregulate, load_for, round_to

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
    """Delete demo accounts older than DEMO_TTL. Runs when a demo starts, when the server starts and from the cron job.

    One DELETE, with the database cascading to every table that points at the user. Deleting each user through the
    ORM loaded hundreds of rows per account, and two runs at once (a demo start and the cron job) raced on the same
    rows: "expected to delete 482 row(s); 480 were matched"."""
    cutoff = datetime.now(UTC) - DEMO_TTL
    db.execute(
        delete(User)
        .where(User.is_demo.is_(True), User.created_at < cutoff)
        .execution_options(synchronize_session=False)
    )
    db.commit()


def _template_foods() -> dict[str, FoodRecord]:
    """Resolve each template food name once; fuzzy matching every item of every day took seconds."""
    return _template_foods_from(str(get_settings().foods_path))


@lru_cache(maxsize=4)
def _template_foods_from(foods_path: str) -> dict[str, FoodRecord]:
    """Per process and food file: the matches never change while the server runs."""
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


# Training goal that matches the simulated eating goal, so the trainer's diet link agrees.
TRAINING_FOR_DIET = {"lose": "fat_loss", "maintain": "fitness", "gain": "muscle"}
TRAINING_DAYS = (0, 2, 4)  # Monday, Wednesday, Friday


def _demo_training(db: Session, user: User, today: date, seed: int = 11) -> None:
    """A gym plan and 8 weeks of simulated sets: loads from the app's RIR rule, gradual gains, readiness swings,
    some short-lived fatigue after big sessions and reps-in-reserve reports that are off by about a rep."""
    goal = TRAINING_FOR_DIET.get(user.goal_kind or "", "fitness")
    db.add(
        TrainingProfile(
            user_id=user.id,
            goal=goal,
            experience="intermediate",
            days_per_week=3,
            session_minutes=60,
            equipment="gym",
            avoid=[],
            swaps={},
        )
    )
    program = build_program(goal, "intermediate", 3, 60, "gym")
    rng = random.Random(seed)
    reps = TARGET_REPS[goal]
    strength: dict[str, float] = {}
    last_first: dict[str, tuple[float, int]] = {}
    recent: list[tuple[date, int]] = []  # (day, sets done) for the fatigue swing
    day = today - timedelta(days=DEMO_WEEKS * 7)
    n = 0
    while day < today:
        if day.weekday() in TRAINING_DAYS:
            session = program.sessions[n % len(program.sessions)]
            readiness = rng.gauss(0, 0.025)
            fatigue = sum(0.004 * sets * math.exp(-(day - d).days / 3) for d, sets in recent)
            done = 0
            for p in session.exercises:
                ex = p.exercise
                key = ex.key
                if key not in strength:
                    strength[key] = math.log(rng.uniform(35, 90)) if ex.loaded else rng.uniform(12, 20)
                if ex.loaded:
                    strength[key] += 0.006 * math.exp(-n / 40)
                    cap = strength[key] + readiness - fatigue
                    if key in last_first:
                        weight = autoregulate(*last_first[key], p.rir, ex.increment_kg)
                    else:
                        weight = round_to(load_for(math.exp(strength[key]), reps, p.rir), ex.increment_kg)
                for j in range(p.sets):
                    if ex.loaded:
                        to_failure = math.floor(30 * (math.exp(cap - 0.03 * j) / weight - 1))
                    else:
                        to_failure = round(strength[key] * (1 + readiness - fatigue) * (1 - 0.08 * j))
                    r = min(reps, max(1, to_failure))
                    rir = max(0, min(10, round(to_failure - r + rng.gauss(0, 1))))
                    if j == 0 and ex.loaded:
                        last_first[key] = (weight, rir)
                    db.add(
                        WorkoutSet(
                            user_id=user.id,
                            performed_on=day,
                            exercise_key=key,
                            set_index=j,
                            weight_kg=weight if ex.loaded else None,
                            reps=r,
                            rir=rir,
                        )
                    )
                    done += 1
                if not ex.loaded:
                    strength[key] += 0.1
            recent.append((day, done))
            n += 1
        day += timedelta(days=1)


def create_demo_user(db: Session, today: date) -> User:
    remove_expired_demo_users(db)
    history = demo_history(seed=7, weeks=DEMO_WEEKS, start=today - timedelta(days=DEMO_WEEKS * 7))
    profile, goal = history["profile"], history["goal"]
    user = User(
        email=f"demo-{secrets.token_hex(6)}@demo.invalid",
        # No password, like a Google-only account: sign-in, password change and reset all refuse demo accounts,
        # and hashing a random one that nobody could use cost about a third of the demo's start-up time.
        password_hash=None,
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
    _demo_training(db, user, today)
    # The simulated person was losing weight, so their look is "slim and toned", set when the history starts.
    first_day = min(history["weights"])
    db.add(
        Goal(
            user_id=user.id,
            look="slim",
            start_date=first_day,
            start_weight=history["weights"][first_day],
            body_type="average",
        )
    )
    db.commit()

    # Replay the weekly check-ins so the history chart shows how the coach adapted.
    monday = week_start(min(history["weights"]) + timedelta(days=7))
    while monday <= week_start(today):
        target_for_week(db, user, monday)
        monday += timedelta(days=7)
    return user
