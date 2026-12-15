"""Suggest a few foods that would close this week's iron, calcium and folate gaps.

The solver is the greedy heuristic in app/her/optimise.py. An exact integer program was evaluated against it
(eval/results/suggestion_eval.md): on 475 simulated people with a gap it closed every gap for 97.1% against
greedy's 96.4% (+0.6 points, p = 0.38), short of the 3-point bar fixed before that run, so the simpler method ships.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.her.foods import SUGGESTABLE
from app.her.optimise import NUTRIENTS, Option, Problem, added, kcal, solve_greedy
from app.her.reference import ADULT_WOMEN
from app.her.service import nutrient_summary
from app.models import LogEntry, User
from app.nutrition.catalog import get_catalog

MIN_LOGGED_DAYS = 3  # fewer days than this and an average says more about one meal than about a diet
FAMILIAR_DAYS = 30
MAX_FOODS = 3
METHOD = "greedy"


def suggestions(db: Session, user: User, today: date, days: int, budget_kcal: float, veg: bool) -> dict:
    summary = nutrient_summary(db, user, today, days)
    base = {"days": days, "logged_days": summary["logged_days"], "budget_kcal": budget_kcal, "method": METHOD}
    if summary["logged_days"] < MIN_LOGGED_DAYS:
        return {**base, "status": "not_enough_logs", "gaps": [], "items": [], "added_kcal": 0}

    ears = {r.key: r.ear for r in ADULT_WOMEN}
    averages = {n["key"]: n["average"] or 0.0 for n in summary["nutrients"]}
    gaps = {k: max(0.0, ears[k] - averages[k]) for k in NUTRIENTS}
    gap_list = [
        {"key": r.key, "label": r.label, "unit": r.unit, "average": averages[r.key], "ear": r.ear, "gap": gaps[r.key]}
        for r in ADULT_WOMEN
    ]
    if all(g <= 0 for g in gaps.values()):
        return {**base, "status": "no_gap", "gaps": gap_list, "items": [], "added_kcal": 0}

    since = today - timedelta(days=FAMILIAR_DAYS - 1)
    familiar = set(
        db.scalars(
            select(LogEntry.food_code).where(
                LogEntry.user_id == user.id, LogEntry.eaten_on >= since, LogEntry.food_code.is_not(None)
            )
        )
    )
    catalog = get_catalog()
    options, info = [], {}
    for s in SUGGESTABLE:
        food = catalog.get(s.code)
        if food is None or (veg and not s.veg):
            continue
        micro = food.micronutrients_for(s.grams)
        if any(micro[n] is None for n in NUTRIENTS):
            continue
        options.append(Option(s.code, food.kcal_100g * s.grams / 100, micro, s.max_portions, s.code in familiar))
        info[s.code] = (food, s)

    problem = Problem(gaps, ears, tuple(options), budget_kcal, MAX_FOODS)
    plan = solve_greedy(problem)
    by_key = {o.key: o for o in options}
    items = []
    for code, portions in plan.portions.items():
        food, s = info[code]
        o = by_key[code]
        items.append(
            {
                "code": code,
                "name": food.name,
                "portion": s.portion,
                "portions": portions,
                "grams": round(s.grams * portions),
                "kcal": round(o.kcal * portions),
                "familiar": o.familiar,
                **{n: round(o.nutrients[n] * portions, 1) for n in NUTRIENTS},
            }
        )
    got = added(problem, plan)
    for g in gap_list:
        g["added"] = round(got[g["key"]], 1)
        g["closed"] = got[g["key"]] >= g["gap"] - 1e-9
    status = "closed" if all(g["closed"] for g in gap_list) else ("partial" if items else "none_fit")
    return {**base, "status": status, "gaps": gap_list, "items": items, "added_kcal": round(kcal(problem, plan))}
