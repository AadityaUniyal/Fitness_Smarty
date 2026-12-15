"""Choose a few everyday foods that close iron, calcium and folate gaps within a calorie budget.

The problem: given the average daily shortfall of each nutrient below its EAR, pick whole portions of foods so
that, in order of priority,

1. as much of the shortfall as possible is closed (each nutrient measured as a fraction of its EAR, so 10% of the
   iron EAR counts the same as 10% of the calcium EAR),
2. as few calories as possible are added,
3. foods the person already eats, and fewer different foods, are preferred,

subject to: added calories at most ``budget_kcal``, at most ``max_foods`` different foods, and at most
``max_portions`` of any one food. It is a small covering problem with integer portions, which is NP-hard in
general; two solvers are compared in ``eval/run_suggestion_eval.py``:

- ``solve_ilp``: an exact integer linear program (SciPy's interface to the HiGHS solver).
- ``solve_greedy``: the usual heuristic, repeatedly adding the portion that closes the most shortfall per calorie.

Both optimise the same objective (``objective``), so any difference is due to the search, not the goal.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

NUTRIENTS = ("iron_mg", "calcium_mg", "folate_ug")

# Objective weights. Shortfall dominates: closing 1% of one EAR is worth more than any calorie saving within a
# realistic budget (1% x 1,000 = 10 > 600 kcal / 100). Calories then dominate the small food preferences.
W_SHORTFALL = 1_000.0
W_KCAL = 1 / 100
W_NEW_FOOD = 0.30  # per food the person hasn't logged recently
W_FOOD = 0.10  # per different food, so one katori beats two half-useful snacks at the same calories


@dataclass(frozen=True)
class Option:
    """One portion of one food."""

    key: str  # food code
    kcal: float
    nutrients: dict[str, float]  # per portion, keyed by NUTRIENTS
    max_portions: int
    familiar: bool = False


@dataclass(frozen=True)
class Problem:
    gaps: dict[str, float]  # shortfall below the EAR per nutrient, never negative
    ears: dict[str, float]
    options: tuple[Option, ...]
    budget_kcal: float
    max_foods: int = 3


@dataclass
class Plan:
    portions: dict[str, int] = field(default_factory=dict)  # food code -> whole portions
    seconds: float = 0.0


def added(problem: Problem, plan: Plan) -> dict[str, float]:
    by_key = {o.key: o for o in problem.options}
    return {n: sum(by_key[k].nutrients[n] * p for k, p in plan.portions.items()) for n in NUTRIENTS}


def kcal(problem: Problem, plan: Plan) -> float:
    by_key = {o.key: o for o in problem.options}
    return sum(by_key[k].kcal * p for k, p in plan.portions.items())


def shortfall(problem: Problem, plan: Plan) -> float:
    """Remaining shortfall, summed over nutrients as fractions of each EAR (0 = every gap closed)."""
    got = added(problem, plan)
    return sum(max(0.0, problem.gaps[n] - got[n]) / problem.ears[n] for n in NUTRIENTS)


def objective(problem: Problem, plan: Plan) -> float:
    by_key = {o.key: o for o in problem.options}
    used = [k for k, p in plan.portions.items() if p > 0]
    return (
        W_SHORTFALL * shortfall(problem, plan)
        + W_KCAL * kcal(problem, plan)
        + sum(W_FOOD + (0 if by_key[k].familiar else W_NEW_FOOD) for k in used)
    )


def solve_ilp(problem: Problem) -> Plan:
    """Exact: the integer program below, solved to optimality by HiGHS.

    Variables, for F foods and N nutrients: portions x_f (integer, 0..max_f), used y_f (binary), and shortfall
    s_n >= 0 (continuous).
        minimise   W_SHORTFALL * sum_n s_n / EAR_n + W_KCAL * sum_f kcal_f x_f + sum_f (W_FOOD + new_f) y_f
        subject to sum_f a_nf x_f + s_n >= gap_n   (each nutrient's gap is closed or the rest is shortfall)
                   sum_f kcal_f x_f <= budget
                   x_f - max_f y_f <= 0            (a food is counted as used if any portion is chosen)
                   sum_f y_f <= max_foods
    """
    # Imported here so the app needs SciPy only if this solver is the one that ships.
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    start = time.perf_counter()
    opts = [o for o in problem.options if o.kcal <= problem.budget_kcal]
    F, N = len(opts), len(NUTRIENTS)
    if F == 0 or all(problem.gaps[n] <= 0 for n in NUTRIENTS):
        return Plan(seconds=time.perf_counter() - start)
    # Variable order: x (F), y (F), s (N).
    c = np.concatenate(
        [
            [W_KCAL * o.kcal for o in opts],
            [W_FOOD + (0 if o.familiar else W_NEW_FOOD) for o in opts],
            [W_SHORTFALL / problem.ears[n] for n in NUTRIENTS],
        ]
    )
    rows, lower, upper = [], [], []

    def constrain(row, lo: float, hi: float) -> None:
        rows.append(row)
        lower.append(lo)
        upper.append(hi)

    for j, n in enumerate(NUTRIENTS):  # coverage
        row = np.zeros(2 * F + N)
        row[:F] = [o.nutrients[n] for o in opts]
        row[2 * F + j] = 1.0
        constrain(row, max(0.0, problem.gaps[n]), np.inf)
    row = np.zeros(2 * F + N)  # calorie budget
    row[:F] = [o.kcal for o in opts]
    constrain(row, -np.inf, problem.budget_kcal)
    for i, o in enumerate(opts):  # link portions to "used"
        row = np.zeros(2 * F + N)
        row[i], row[F + i] = 1.0, -o.max_portions
        constrain(row, -np.inf, 0.0)
    row = np.zeros(2 * F + N)  # food count
    row[F : 2 * F] = 1.0
    constrain(row, -np.inf, problem.max_foods)

    integrality = np.concatenate([np.ones(2 * F), np.zeros(N)])
    bounds = Bounds(
        np.zeros(2 * F + N),
        np.concatenate([[o.max_portions for o in opts], np.ones(F), np.full(N, np.inf)]),
    )
    res = milp(c, constraints=LinearConstraint(np.array(rows), lower, upper), integrality=integrality, bounds=bounds)
    if not res.success:  # cannot happen (x = 0 is always feasible), but never return garbage
        raise RuntimeError(f"HiGHS failed: {res.message}")
    portions = {o.key: int(round(res.x[i])) for i, o in enumerate(opts) if round(res.x[i]) > 0}
    return Plan(portions=portions, seconds=time.perf_counter() - start)


def solve_greedy(problem: Problem) -> Plan:
    """Heuristic: add, one portion at a time, the option that lowers the objective most per calorie.

    It stops when no portion that still fits the budget and the food limit lowers the objective. Each step is
    locally best, but an early choice can block a better combination later (a portion that helps two nutrients a
    little can crowd out the one food that would have closed the biggest gap).
    """
    start = time.perf_counter()
    plan = Plan()
    current = objective(problem, plan)
    while True:
        spent = kcal(problem, plan)
        best, best_rate, best_value = None, 0.0, current
        for o in problem.options:
            have = plan.portions.get(o.key, 0)
            new_food = have == 0
            if have >= o.max_portions or spent + o.kcal > problem.budget_kcal:
                continue
            if new_food and len(plan.portions) >= problem.max_foods:
                continue
            trial = Plan(portions={**plan.portions, o.key: have + 1})
            value = objective(problem, trial)
            rate = (current - value) / max(o.kcal, 1.0)
            if value < current and rate > best_rate:
                best, best_rate, best_value = o, rate, value
        if best is None:
            break
        plan.portions[best.key] = plan.portions.get(best.key, 0) + 1
        current = best_value
    plan.seconds = time.perf_counter() - start
    return plan
