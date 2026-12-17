"""Turn a person's target and food history into a planning problem.

``build_problem`` is pure (no database), so the evaluation in eval/run_planner_eval.py exercises exactly the
code the app runs. Candidates are the everyday foods in app/planner/foods.py plus the foods the person logged in
the last 30 days (up to MAX_HISTORY_FOODS per meal, most frequent first, at their usual portion).
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LogEntry, MealPlan, User
from app.nutrition.catalog import FoodRecord, get_catalog
from app.planner.foods import MEALS, PLANNABLE, guess_role
from app.planner.optimise import MEAL_ROLES, Candidate, Problem, Targets, solve_planner, swap_dish
from app.services.coach_service import target_for_week, week_start

HISTORY_DAYS = 30
MAX_HISTORY_FOODS = 8  # per meal, so a long history can't slow the search down
# A logged food whose name contains one of these is left out of vegetarian plans.
NON_VEG_WORDS = (
    "chicken",
    "mutton",
    "fish",
    "egg",
    "anda",
    "prawn",
    "keema",
    "meat",
    "lamb",
    "pork",
    "beef",
    "omelette",
)


@dataclass(frozen=True)
class Logged:
    """One past log entry: what was eaten, at which meal, and how much."""

    meal: str
    code: str
    grams: float


def is_veg_name(name: str) -> bool:
    lower = name.lower()
    return not any(w in lower for w in NON_VEG_WORDS)


def _candidate(food: FoodRecord, portion: str, grams: float, role: str, max_level: float, **flags) -> Candidate:
    n = food.nutrients_for(grams)
    return Candidate(
        key=food.code,
        name=food.name,
        portion=portion,
        grams=grams,
        role=role,
        kcal=n["kcal"],
        protein=n["protein_g"],
        carbs=n["carbs_g"],
        fat=n["fat_g"],
        max_level=max_level,
        **flags,
    )


def build_problem(
    targets: Targets,
    history: list[Logged],
    veg: bool,
    yesterday: set[str],
    foods: dict[str, FoodRecord],
) -> Problem:
    """Candidates for each meal. ``foods`` maps catalog codes to records (the catalog, or a subset in tests)."""
    familiar = {h.code for h in history}

    def usable(code: str) -> FoodRecord | None:
        food = foods.get(code)
        if food is None or food.quality_flags:
            return None
        return food

    out: dict[str, dict[str, Candidate]] = {m: {} for m in MEALS}
    for p in PLANNABLE:
        food = usable(p.code)
        if food is None or (veg and not p.veg):
            continue
        for meal in p.meals:
            out[meal][p.code] = _candidate(
                food,
                p.portion,
                p.grams,
                p.role,
                p.max_level,
                familiar=p.code in familiar,
                repeat=p.code in yesterday,
            )

    grams_by: dict[tuple[str, str], list[float]] = defaultdict(list)
    counts: dict[str, Counter] = defaultdict(Counter)
    for h in history:
        if h.meal in MEALS and h.grams > 0:
            grams_by[(h.meal, h.code)].append(h.grams)
            counts[h.meal][h.code] += 1
    for meal in MEALS:
        added = 0
        for code, _ in counts[meal].most_common():
            if added >= MAX_HISTORY_FOODS:
                break
            if code in out[meal]:
                continue  # already offered at a standard portion
            food = usable(code)
            if food is None or (veg and not is_veg_name(food.name)):
                continue
            role = guess_role(food.name)
            if role not in MEAL_ROLES[meal]:
                continue
            grams = max(10.0, round(statistics.median(grams_by[(meal, code)]) / 10) * 10)
            out[meal][code] = _candidate(
                food, f"{grams:g} g", grams, role, 2.0, familiar=True, repeat=code in yesterday
            )
            added += 1
    return Problem(targets, {m: tuple(out[m].values()) for m in MEALS})


# ---------------------------------------------------------------------------------------------------------
# Database side

METHOD = "planner"  # app/planner/optimise.solve_planner; see eval/results/planner_eval.md
ADHERENCE_DAYS = 28


def _history(db: Session, user: User, day: date) -> list[Logged]:
    since = day - timedelta(days=HISTORY_DAYS)
    rows = db.execute(
        select(LogEntry.meal, LogEntry.food_code, LogEntry.grams).where(
            LogEntry.user_id == user.id,
            LogEntry.eaten_on >= since,
            LogEntry.eaten_on < day,
            LogEntry.food_code.is_not(None),
        )
    )
    return [Logged(meal, code, grams) for meal, code, grams in rows]


def _item(meal: str, c: Candidate, level: float) -> dict:
    return {
        "meal": meal,
        "code": c.key,
        "name": c.name,
        "portion": c.portion,
        "level": level,
        "grams": round(c.grams * level),
        "kcal": round(c.kcal * level),
        "protein_g": round(c.protein * level, 1),
        "carbs_g": round(c.carbs * level, 1),
        "fat_g": round(c.fat * level, 1),
        "familiar": c.familiar,
    }


def _plan_items(plan) -> list[dict]:
    return [_item(meal, c, level) for meal in MEALS for c, level in plan.meals.get(meal, ())]


def make_plan(db: Session, user: User, day: date, veg: bool) -> MealPlan | None:
    """Plan ``day`` for ``user`` against that week's coach target, store it (replacing any earlier plan for
    the day) and return the stored row. Returns None if no valid plan exists for these foods."""
    weekly = target_for_week(db, user, week_start(day))
    targets = Targets(weekly.calories, weekly.protein_g, weekly.carbs_g, weekly.fat_g)
    yesterday_row = db.scalar(
        select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day == day - timedelta(days=1))
    )
    yesterday = {i["code"] for i in yesterday_row.items} if yesterday_row else set()
    problem = build_problem(targets, _history(db, user, day), veg, yesterday, get_catalog().foods)
    plan = solve_planner(problem)
    if plan is None:
        return None
    row = db.scalar(select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day == day))
    if row is None:
        row = MealPlan(user_id=user.id, day=day)
        db.add(row)
    row.veg = veg
    row.method = METHOD
    row.targets = {"kcal": targets.kcal, "protein": targets.protein, "carbs": targets.carbs, "fat": targets.fat}
    row.items = _plan_items(plan)
    db.commit()
    db.refresh(row)
    return row


def swap_in_plan(db: Session, user: User, row: MealPlan, meal: str, code: str) -> MealPlan | None:
    """Replace one dish in a stored plan. The other meals stay as they are; the meal is re-planned without the
    dish (keeping its other foods when possible). None if no valid meal is left without it."""
    t = row.targets
    targets = Targets(t["kcal"], t["protein"], t["carbs"], t["fat"])
    yesterday_row = db.scalar(
        select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day == row.day - timedelta(days=1))
    )
    yesterday = {i["code"] for i in yesterday_row.items} if yesterday_row else set()
    problem = build_problem(targets, _history(db, user, row.day), row.veg, yesterday, get_catalog().foods)
    others = [i for i in row.items if i["meal"] != meal]
    keep = {i["code"] for i in row.items if i["meal"] == meal and i["code"] != code}
    fixed = {
        "kcal": sum(i["kcal"] for i in others),
        "protein": sum(i["protein_g"] for i in others),
        "carbs": sum(i["carbs_g"] for i in others),
        "fat": sum(i["fat_g"] for i in others),
    }
    candidates = tuple(c for c in problem.candidates[meal] if c.key != code)
    new = swap_dish(targets, meal, candidates, keep, fixed)
    if new is None:
        return None
    replaced = others + [_item(meal, c, level) for c, level in new]
    row.items = sorted(replaced, key=lambda i: MEALS.index(i["meal"]))
    db.commit()
    db.refresh(row)
    return row


def day_adherence(items: list[dict], logged_kcal_by_code: dict[str, float]) -> float:
    """Share of planned calories whose food was logged that day, each food counted up to its planned amount."""
    planned: dict[str, float] = defaultdict(float)
    for i in items:
        planned[i["code"]] += i["kcal"]
    total = sum(planned.values())
    if total <= 0:
        return 0.0
    return sum(min(kcal, logged_kcal_by_code.get(code, 0.0)) for code, kcal in planned.items()) / total


def adherence(db: Session, user: User, today: date) -> dict:
    """Adherence for planned days before today (today is still being eaten), over the last ADHERENCE_DAYS."""
    since = today - timedelta(days=ADHERENCE_DAYS)
    plans = db.scalars(
        select(MealPlan)
        .where(MealPlan.user_id == user.id, MealPlan.day >= since, MealPlan.day < today)
        .order_by(MealPlan.day)
    ).all()
    days = []
    for p in plans:
        logged = dict(
            db.execute(
                select(LogEntry.food_code, func.sum(LogEntry.kcal))
                .where(LogEntry.user_id == user.id, LogEntry.eaten_on == p.day, LogEntry.food_code.is_not(None))
                .group_by(LogEntry.food_code)
            ).all()
        )
        days.append({"day": p.day, "adherence": round(day_adherence(p.items, logged), 3)})
    mean = round(sum(d["adherence"] for d in days) / len(days), 3) if days else None
    return {"window_days": ADHERENCE_DAYS, "planned_days": len(days), "mean": mean, "days": days}
