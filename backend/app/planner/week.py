"""Plan a week of meals at once: the daily objective plus variety across the week and a budget in rupees.

Method W in eval/WEEK_PLAN_PROTOCOL.md. Each day is solved by the daily planner with three additions:

* a variety penalty ``w_var`` for every other day of the week the same non-staple food is planned (roti, rice,
  bread, idli and dosa may repeat daily);
* the daily planner's repeat penalty for the day before **and** the day after;
* a budget term ``w_budget x max(0, day cost - allowance) / allowance x 100``.

Pass 1 plans the days in order, each with allowance = remaining budget / remaining days (one improvement run
from the beam, where the daily planner uses two). Pass 2 re-plans each day with the other six fixed, allowance =
budget - their cost, by local improvement from the day's pass-1 plan. Each distinct day problem (same foods and
target) has its meal combinations built once and reused, which is most of the speed.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from app.planner.foods import MEALS
from app.planner.optimise import W_REPEAT, DayPlan, MealCombos, Problem, planner_combos, solve_planner

VARIETY_EXEMPT_ROLES = frozenset({"staple"})


@dataclass(frozen=True)
class WeekSettings:
    w_var: float = 1.0
    w_budget: float = 1.0
    passes: int = 2
    restarts: int = 1  # improvement runs from the beam in pass 1 (the daily planner uses 2); pass 2 refines anyway


@dataclass
class WeekPlan:
    days: list[DayPlan]
    seconds: float = 0.0

    @property
    def cost(self) -> float:
        return sum(day_cost(d) for d in self.days)


def day_cost(plan: DayPlan) -> float:
    return sum(c.price * lv for items in plan.meals.values() for c, lv in items)


def day_keys(plan: DayPlan | None, varied_only: bool = False) -> set[str]:
    if plan is None:
        return set()
    return {
        c.key
        for items in plan.meals.values()
        for c, _ in items
        if not varied_only or c.role not in VARIETY_EXEMPT_ROLES
    }


def _extra(
    problem: Problem, uses: dict[str, int], neighbours: set[str], s: WeekSettings, pref: dict[str, float]
) -> dict[str, np.ndarray]:
    out = {}
    for m in MEALS:
        cands = problem.candidates[m]
        out[m] = np.array(
            [
                (0.0 if c.role in VARIETY_EXEMPT_ROLES else s.w_var * uses.get(c.key, 0))
                + (W_REPEAT if c.key in neighbours else 0.0)
                + pref.get(c.key, 0.0)
                for c in cands
            ],
            dtype=float,
        )
    return out


def solve_week(
    problems: list[Problem],
    budget: float | None,
    settings: WeekSettings = WeekSettings(),
    pref: dict[str, float] | None = None,
) -> WeekPlan | None:
    """Plan ``len(problems)`` days (usually 7). ``pref`` adds a penalty per food key whenever it is planned (the
    swap learner, app/planner/prefs.py). Pass the same Problem object for days that share foods and target
    so their combinations are built once. ``budget`` is rupees for the whole week; None plans without one.
    Returns None if any day has no valid plan."""
    start = time.perf_counter()
    cache: dict[int, dict[str, MealCombos]] = {}
    for p in problems:
        if id(p) not in cache:
            combos = planner_combos(p)
            if combos is None:
                return None
            cache[id(p)] = combos
    n = len(problems)
    plans: list[DayPlan | None] = [None] * n

    def solve_day(d: int, allowance: float | None, warm: bool = False) -> DayPlan | None:
        uses: dict[str, int] = {}
        for j, other in enumerate(plans):
            if j != d:
                for key in day_keys(other, varied_only=True):
                    uses[key] = uses.get(key, 0) + 1
        neighbours = day_keys(plans[d - 1] if d > 0 else None) | day_keys(plans[d + 1] if d + 1 < n else None)
        extra = _extra(problems[d], uses, neighbours, settings, pref or {})
        b = None if allowance is None else (max(allowance, 0.0), settings.w_budget)
        start_from = plans[d].choice if warm and plans[d] is not None else None
        return solve_planner(problems[d], cache[id(problems[d])], extra, b, start_from, restarts=settings.restarts)

    spent = 0.0
    for d in range(n):
        allowance = None if budget is None else (budget - spent) / (n - d)
        plans[d] = solve_day(d, allowance)
        if plans[d] is None:
            return None
        spent += day_cost(plans[d])
    for _ in range(settings.passes - 1):
        for d in range(n):
            others = sum(day_cost(p) for j, p in enumerate(plans) if j != d)
            new = solve_day(d, None if budget is None else budget - others, warm=True)
            if new is not None:
                plans[d] = new
    return WeekPlan([p for p in plans if p is not None], time.perf_counter() - start)
