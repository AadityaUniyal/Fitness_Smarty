"""Turn a person's target and food history into a planning problem.

``build_problem`` is pure (no database), so the evaluation in eval/run_planner_eval.py exercises exactly the
code the app runs. Candidates are the everyday foods in app/planner/foods.py plus the foods the person logged in
the last 30 days (up to MAX_HISTORY_FOODS per meal, most frequent first, at their usual portion).
"""

from __future__ import annotations

import random
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import FoodPreference, LogEntry, MealPlan, User
from app.nutrition.catalog import FoodRecord, get_catalog
from app.planner.foods import ADDONS, KATORI, MEALS, PLANNABLE, SNACK, guess_role
from app.planner.optimise import (
    BASE_ROLES,
    MEAL_ROLES,
    W_REPEAT,
    Candidate,
    Problem,
    Targets,
    solve_planner,
    swap_dish,
)
from app.planner.prefs import penalties
from app.planner.prices import price_of
from app.planner.week import WeekSettings, day_keys, solve_week
from app.services.coach_service import target_for_week, week_start
from app.training.service import day_target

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
    """``flags`` are Candidate fields; the price defaults to app/planner/prices.py."""
    n = food.nutrients_for(grams)
    flags.setdefault("price", price_of(food.code, role))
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


class MenuError(ValueError):
    """A mess menu the planner can't use, with a message for the student."""


MESS_MEALS = ("breakfast", "lunch", "dinner")


def _menu_portion(food: FoodRecord, role: str) -> tuple[str, float]:
    """A household portion for a served dish that isn't on the everyday list (eval/MESS_PROTOCOL.md)."""
    if role in ("main", "side"):
        return "1 katori", KATORI
    if role == "onepot":
        return "1 plate", 200.0
    grams = round(food.serving_g or 100.0)
    return f"1 serving ({grams:g} g)", float(grams)


def build_mess_problem(
    targets: Targets,
    menu: dict[str, list[str]],
    veg: bool,
    foods: dict[str, FoodRecord],
    history: list[Logged],
    addons_at_meals: bool = True,
) -> tuple[Problem, list[str]]:
    """Mess mode: breakfast, lunch and dinner from the dishes the mess served (``menu``: meal -> codes), plus
    add-ons the student keeps or buys; the snack from add-ons only. A meal missing from ``menu`` uses the everyday
    list, as in ``build_problem``. Returns the problem and the names of served dishes left out because their
    nutrient data is flagged. Raises MenuError when a served meal has no staple or one-pot dish."""
    everyday = build_problem(targets, history, veg, set(), foods)
    familiar = {h.code for h in history}
    by_code = {p.code: p for p in PLANNABLE}
    out: dict[str, dict[str, Candidate]] = {m: {} for m in MEALS}
    skipped: list[str] = []
    for meal in MESS_MEALS:
        if not menu.get(meal):
            out[meal] = {c.key: c for c in everyday.candidates[meal]}
            continue
        for code in menu[meal]:
            food = foods.get(code)
            if food is None:
                continue
            if food.quality_flags:
                skipped.append(food.name)
                continue
            if veg and not is_veg_name(food.name):
                continue
            p = by_code.get(code)
            if p is not None and meal in p.meals:
                portion, grams, role, max_level = p.portion, p.grams, p.role, p.max_level
            else:
                role = guess_role(food.name)
                portion, grams = _menu_portion(food, role)
                max_level = 2.0
            if role not in MEAL_ROLES[meal]:
                continue
            out[meal][code] = _candidate(food, portion, grams, role, max_level, familiar=True, price=0.0)
        if not any(c.role in BASE_ROLES for c in out[meal].values()):
            raise MenuError(f"Add a roti, rice, paratha or other main item to {meal}, so there's a meal to plan.")
    for a in ADDONS:
        food = foods.get(a.code)
        if food is None or food.quality_flags or (veg and not a.veg):
            continue
        for meal in a.meals:
            served = meal in MESS_MEALS and bool(menu.get(meal))
            if meal != SNACK and (not served or not addons_at_meals):
                continue  # everyday meals already have their list; add-ons go only next to mess food
            if a.code in out[meal]:
                continue  # the mess serves it already
            out[meal][a.code] = _candidate(
                food, a.portion, a.grams, a.role, a.max_level, familiar=a.code in familiar, addon=True
            )
    return Problem(targets, {m: tuple(out[m].values()) for m in MEALS}), skipped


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
        "addon": c.addon,
        "price": round(c.price * level, 1),
    }


def _plan_items(plan) -> list[dict]:
    return [_item(meal, c, level) for meal in MEALS for c, level in plan.meals.get(meal, ())]


def _problem(db: Session, user: User, day: date, veg: bool, targets: Targets, menu: dict | None) -> Problem:
    history = _history(db, user, day)
    if menu:
        return build_mess_problem(targets, menu, veg, get_catalog().foods, history)[0]
    yesterday_row = db.scalar(
        select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day == day - timedelta(days=1))
    )
    yesterday = {i["code"] for i in yesterday_row.items} if yesterday_row else set()
    return build_problem(targets, history, veg, yesterday, get_catalog().foods)


def make_plan(
    db: Session,
    user: User,
    day: date,
    veg: bool,
    menu: dict[str, list[str]] | None = None,
    today: date | None = None,
) -> MealPlan | None:
    """Plan ``day`` for ``user`` against that week's coach target, store it (replacing any earlier plan for
    the day) and return the stored row. With ``menu`` (meal -> dish codes the mess served) it plans in mess mode.
    Dishes this person tends to swap away weigh against a food, ones they keep weigh for it (``PREF_METHOD``).
    Returns None if no valid plan exists for these foods; raises MenuError for an unusable menu."""
    learn_from_past(db, user, today or day)
    targets = _targets_for(db, user, day)
    problem = _problem(db, user, day, veg, targets, menu)
    keys = {c.key for cands in problem.candidates.values() for c in cands}
    pref = _pref_penalties(db, user, keys)
    extra = {m: np.array([pref.get(c.key, 0.0) for c in problem.candidates[m]]) for m in MEALS} if pref else None
    plan = solve_planner(problem, extra=extra)
    if plan is None:
        return None
    row = _store(db, user, day, veg, menu, targets, plan, METHOD)
    db.commit()
    db.refresh(row)
    return row


def _targets_for(db: Session, user: User, day: date) -> Targets:
    weekly = target_for_week(db, user, week_start(day))
    split = day_target(db, user, weekly, day)  # training days get more carbs, rest days fewer
    if split:
        return Targets(split["calories"], split["protein_g"], split["carbs_g"], split["fat_g"])
    return Targets(weekly.calories, weekly.protein_g, weekly.carbs_g, weekly.fat_g)


def _store(db: Session, user: User, day: date, veg: bool, menu, targets: Targets, plan, method: str) -> MealPlan:
    row = db.scalar(select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day == day))
    if row is None:
        row = MealPlan(user_id=user.id, day=day)
        db.add(row)
    row.veg = veg
    row.method = method
    row.menu = menu or None
    row.learned = False
    row.targets = {"kcal": targets.kcal, "protein": targets.protein, "carbs": targets.carbs, "fat": targets.fat}
    row.items = _plan_items(plan)
    return row


# ---------------------------------------------------------------------------------------------------------
# A week at once (eval/WEEK_PLAN_PROTOCOL.md)

WEEK_METHOD = "day"  # eval/results/week_eval_heldout.md: W missed the days-on-target margin, so it does not ship
WEEK_SETTINGS = WeekSettings(w_var=3.0, w_budget=2.0)  # frozen on dev seeds: eval/results/week_eval_frozen.json
# eval/results/swap_eval_heldout.md: greedy beat Thompson and no learning on kept dishes, with days on target
# unchanged, so it ships with the w_pref frozen on dev seeds (eval/results/swap_eval_frozen.json).
PREF_METHOD = "greedy"
W_PREF = 4.0


def record_swap(db: Session, user: User, code: str) -> None:
    pref = _preference(db, user, code)
    pref.swapped += 1


def learn_from_past(db: Session, user: User, today: date) -> int:
    """Count each dish of every past planned day as kept (swapped dishes are no longer in the plan). Returns the
    number of days counted. Demo accounts are skipped, like match feedback."""
    if user.is_demo:
        return 0
    rows = db.scalars(
        select(MealPlan).where(MealPlan.user_id == user.id, MealPlan.day < today, MealPlan.learned.is_(False))
    ).all()
    for row in rows:
        for code in {i["code"] for i in row.items}:
            _preference(db, user, code).kept += 1
        row.learned = True
    return len(rows)


def _preference(db: Session, user: User, code: str) -> FoodPreference:
    pref = db.scalar(select(FoodPreference).where(FoodPreference.user_id == user.id, FoodPreference.code == code))
    if pref is None:
        pref = FoodPreference(user_id=user.id, code=code, kept=0, swapped=0)
        db.add(pref)
        db.flush()
    return pref


def _pref_penalties(db: Session, user: User, keys: set[str]) -> dict[str, float]:
    if PREF_METHOD == "none" or W_PREF == 0:
        return {}
    counts = {
        p.code: (p.kept, p.swapped)
        for p in db.scalars(select(FoodPreference).where(FoodPreference.user_id == user.id)).all()
    }
    return penalties(keys, counts, PREF_METHOD, W_PREF, random.Random())


def make_week(
    db: Session,
    user: User,
    start: date,
    veg: bool,
    budget: float | None = None,
    menus: dict[int, dict[str, list[str]]] | None = None,
    today: date | None = None,
) -> list[MealPlan] | None:
    """Plan 7 days from ``start`` and store them (replacing earlier plans for those days). ``menus`` maps a
    weekday (0 = Monday) to that day's mess menu. None if a day has no valid plan; MenuError for a bad menu."""
    learn_from_past(db, user, today or start)
    history = _history(db, user, start)
    foods = get_catalog().foods
    days = [start + timedelta(days=d) for d in range(7)]
    problems: list[Problem] = []
    shared: dict[tuple, Problem] = {}
    for day in days:
        targets = _targets_for(db, user, day)
        menu = (menus or {}).get(day.weekday()) or None
        key = (targets, repr(sorted((menu or {}).items())))
        if key not in shared:
            if menu:
                try:
                    shared[key] = build_mess_problem(targets, menu, veg, foods, history)[0]
                except MenuError as e:
                    raise MenuError(f"{day.strftime('%A')}: {e}") from e
            else:
                shared[key] = build_problem(targets, history, veg, set(), foods)
        problems.append(shared[key])
    keys = {c.key for p in shared.values() for cands in p.candidates.values() for c in cands}
    pref = _pref_penalties(db, user, keys)
    if WEEK_METHOD == "week":
        week = solve_week(problems, budget, WEEK_SETTINGS, pref)
        plans = None if week is None else week.days
    else:
        plans, prev = [], set()
        for p in problems:
            extra = {
                m: np.array([pref.get(c.key, 0.0) + (W_REPEAT if c.key in prev else 0.0) for c in p.candidates[m]])
                for m in MEALS
            }
            plan = solve_planner(p, extra=extra)
            if plan is None:
                plans = None
                break
            plans.append(plan)
            prev = day_keys(plan)
    if plans is None:
        db.rollback()
        return None
    rows = [
        _store(db, user, day, veg, (menus or {}).get(day.weekday()) or None, p.targets, plan, WEEK_METHOD)
        for day, p, plan in zip(days, problems, plans, strict=True)
    ]
    db.commit()
    for row in rows:
        db.refresh(row)
    return rows


def swap_in_plan(db: Session, user: User, row: MealPlan, meal: str, code: str) -> MealPlan | None:
    """Replace one dish in a stored plan. The other meals stay as they are; the meal is re-planned without the
    dish (keeping its other foods when possible). None if no valid meal is left without it."""
    t = row.targets
    targets = Targets(t["kcal"], t["protein"], t["carbs"], t["fat"])
    problem = _problem(db, user, row.day, row.veg, targets, row.menu)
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
