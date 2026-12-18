"""Plan a day of meals that meets a calorie and macro target, preferring foods the person already eats.

The objective, constraints and methods are fixed in eval/PLANNER_PROTOCOL.md. Every term is in percentage
points of the day's target so the terms can be added:

    1.0  x |kcal - target|                 0.25 x protein more than 30% above target
    1.0  x protein shortfall               0.5  x fat above target
    0.25 x |carbs - target|                0.2  x |meal kcal - meal share| for each meal
    2.0  per food not logged in 30 days    1.0  per food also in yesterday's plan

Each meal has 1 to 3 foods (the snack 1 to 2), each at 0.5, 1, 1.5 or 2 household portions, combined by
``MEAL_RULES``. Two solvers optimise the same objective:

- ``solve_planner`` (ships if the evaluation says so): enumerate every valid combination for each meal with
  NumPy, beam-search the four meals, then change one meal at a time to its best combination until nothing
  improves. Fast, but not guaranteed optimal.
- ``solve_exact``: the same problem as a mixed-integer program solved by HiGHS through SciPy. Optimal, used as
  the ceiling in the evaluation; SciPy is imported only when it is called.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field, replace

import numpy as np

from app.planner.foods import BREAKFAST, DINNER, LUNCH, MEALS, SNACK

LEVELS = (0.5, 1.0, 1.5, 2.0)
SHARES = {BREAKFAST: 0.25, LUNCH: 0.35, SNACK: 0.10, DINNER: 0.30}
MAX_FOODS = {BREAKFAST: 3, LUNCH: 3, SNACK: 2, DINNER: 3}
BASE_ROLES = ("staple", "onepot")
# Roles a meal may contain. Breakfast, lunch and dinner need exactly one staple or one-pot dish; at lunch and
# dinner a staple needs at least one main. The snack has no staple, one-pot dish or curry.
MEAL_ROLES = {
    BREAKFAST: ("staple", "onepot", "main", "side", "drink", "fruit", "snack"),
    LUNCH: ("staple", "onepot", "main", "side", "drink"),
    DINNER: ("staple", "onepot", "main", "side", "drink"),
    SNACK: ("main", "side", "drink", "fruit", "snack"),
}

W_KCAL = 1.0
W_PROTEIN_SHORT = 1.0
W_PROTEIN_OVER = 0.25
PROTEIN_OVER_RATIO = 1.30
W_FAT_OVER = 0.5
W_CARBS = 0.25
W_MEAL = 0.2
W_NEW = 2.0
W_REPEAT = 1.0

BEAM_WIDTH = 300
TOP_PER_MEAL = 300
PAIR_TOP = 200
RESTARTS = 2  # improvement runs, from the best beam plans
PRUNE_LOW, PRUNE_HIGH = 0.25, 2.0  # meal kcal kept by the planner, as multiples of the meal's share


@dataclass(frozen=True)
class Targets:
    kcal: float
    protein: float
    carbs: float
    fat: float


@dataclass(frozen=True)
class Candidate:
    """One food that may appear at one meal; macros are per household portion."""

    key: str
    name: str
    portion: str
    grams: float
    role: str
    kcal: float
    protein: float
    carbs: float
    fat: float
    max_level: float = 2.0
    familiar: bool = False
    repeat: bool = False  # also in yesterday's plan
    addon: bool = False  # mess mode: not served by the mess, kept or bought by the student
    price: float = 0.0  # rupees per portion (app/planner/prices.py); 0 for mess dishes

    @property
    def penalty(self) -> float:
        return (0.0 if self.familiar else W_NEW) + (W_REPEAT if self.repeat else 0.0)


@dataclass(frozen=True)
class Problem:
    targets: Targets
    candidates: dict[str, tuple[Candidate, ...]]  # meal -> foods allowed at that meal


@dataclass
class DayPlan:
    meals: dict[str, tuple[tuple[Candidate, float], ...]] = field(default_factory=dict)  # meal -> (food, level)
    seconds: float = 0.0
    choice: dict[str, int] | None = None  # combination index per meal, for a warm start with the same combos


# ---------------------------------------------------------------------------------------------------------
# Objective


def day_terms(kcal, protein, carbs, fat, t: Targets):
    """Day-level part of the objective. Works on floats and on NumPy arrays."""
    return (
        W_KCAL * np.abs(kcal - t.kcal) / t.kcal * 100
        + W_PROTEIN_SHORT * np.maximum(0.0, t.protein - protein) / t.protein * 100
        + W_PROTEIN_OVER * np.maximum(0.0, protein - PROTEIN_OVER_RATIO * t.protein) / t.protein * 100
        + W_FAT_OVER * np.maximum(0.0, fat - t.fat) / t.fat * 100
        + W_CARBS * np.abs(carbs - t.carbs) / max(t.carbs, 1.0) * 100
    )


def meal_term(meal: str, kcal, t: Targets):
    return W_MEAL * np.abs(kcal - SHARES[meal] * t.kcal) / t.kcal * 100


def totals(plan: DayPlan) -> dict[str, float]:
    out = {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    for items in plan.meals.values():
        for c, level in items:
            for k in out:
                out[k] += getattr(c, k) * level
    return out


def objective(problem: Problem, plan: DayPlan) -> float:
    t = problem.targets
    s = totals(plan)
    value = float(day_terms(s["kcal"], s["protein"], s["carbs"], s["fat"], t))
    for meal, items in plan.meals.items():
        value += float(meal_term(meal, sum(c.kcal * lv for c, lv in items), t))
        value += sum(c.penalty for c, _ in items)
    return value


def meets_target(t: Targets, s: dict[str, float]) -> bool:
    """The protocol's success measure: kcal within 5%, protein at least 90%, fat at most 115% of target."""
    return abs(s["kcal"] - t.kcal) <= 0.05 * t.kcal and s["protein"] >= 0.9 * t.protein and s["fat"] <= 1.15 * t.fat


# ---------------------------------------------------------------------------------------------------------
# Valid food sets for one meal


def food_sets(meal: str, cands: tuple[Candidate, ...]) -> list[tuple[int, ...]]:
    """Index tuples of foods that may be eaten together at ``meal`` (portions are chosen separately)."""
    allowed = [i for i, c in enumerate(cands) if c.role in MEAL_ROLES[meal]]
    out = []
    for k in range(1, MAX_FOODS[meal] + 1):
        for combo in itertools.combinations(allowed, k):
            roles = [cands[i].role for i in combo]
            bases = sum(r in BASE_ROLES for r in roles)
            if meal == SNACK:
                out.append(combo)
            elif bases != 1 or meal in (LUNCH, DINNER) and "staple" in roles and "main" not in roles:
                continue
            else:
                out.append(combo)
    return out


@dataclass
class MealCombos:
    """Every valid (foods, portions) combination for one meal, as parallel arrays."""

    kcal: np.ndarray
    protein: np.ndarray
    carbs: np.ndarray
    fat: np.ndarray
    price: np.ndarray
    cost: np.ndarray  # this meal's share term plus food penalties
    foods: list[np.ndarray]  # per block of equal-sized combinations: candidate indices, shape (n, k)
    levels: list[np.ndarray]  # matching portion levels, shape (n, k)
    starts: np.ndarray  # first combination index of each block

    keep: np.ndarray | None = None  # after ``prune``: original index of each remaining combination

    def prune(self, mask: np.ndarray) -> MealCombos:
        idx = np.nonzero(mask)[0]
        return MealCombos(
            self.kcal[idx],
            self.protein[idx],
            self.carbs[idx],
            self.fat[idx],
            self.price[idx],
            self.cost[idx],
            self.foods,
            self.levels,
            self.starts,
            idx if self.keep is None else self.keep[idx],
        )

    def per_combo(self, vec: np.ndarray) -> np.ndarray:
        """Sum of a per-candidate value (times nothing: one count per food) over each remaining combination."""
        full = np.concatenate([vec[f].sum(axis=1) for f in self.foods]) if self.foods else np.zeros(0)
        return full if self.keep is None else full[self.keep]

    def items(self, i: int) -> tuple[tuple[int, float], ...]:
        """Combination i as (candidate index, level) pairs."""
        if self.keep is not None:
            i = int(self.keep[i])
        b = int(np.searchsorted(self.starts, i, side="right")) - 1
        r = i - int(self.starts[b])
        return tuple(zip(self.foods[b][r].tolist(), self.levels[b][r].tolist(), strict=True))


def enumerate_meal(meal: str, cands: tuple[Candidate, ...], t: Targets) -> MealCombos:
    unit = {
        k: np.array([getattr(c, k) for c in cands], dtype=float) for k in ("kcal", "protein", "carbs", "fat", "price")
    }
    max_level = np.array([c.max_level for c in cands], dtype=float)
    penalty = np.array([c.penalty for c in cands], dtype=float)
    parts: dict[str, list[np.ndarray]] = {k: [] for k in ("kcal", "protein", "carbs", "fat", "price", "cost")}
    blocks_f: list[np.ndarray] = []
    blocks_l: list[np.ndarray] = []
    starts: list[int] = []
    count = 0
    by_size: dict[int, list[tuple[int, ...]]] = {}
    for s in food_sets(meal, cands):
        by_size.setdefault(len(s), []).append(s)
    for k, sets in sorted(by_size.items()):
        idx = np.array(sets, dtype=int)  # (n, k)
        grid = np.array(list(itertools.product(LEVELS, repeat=k)), dtype=float)  # (g, k)
        ok = np.all(grid[None, :, :] <= max_level[idx][:, None, :] + 1e-9, axis=2)  # (n, g)
        n_idx, g_idx = np.nonzero(ok)
        levels = grid[g_idx]  # (m, k)
        foods = idx[n_idx]  # (m, k)
        for key in ("kcal", "protein", "carbs", "fat", "price"):
            parts[key].append((unit[key][foods] * levels).sum(axis=1))
        parts["cost"].append(penalty[foods].sum(axis=1))
        blocks_f.append(foods)
        blocks_l.append(levels)
        starts.append(count)
        count += len(foods)
    arrays = {k: np.concatenate(v) if v else np.zeros(0) for k, v in parts.items()}
    arrays["cost"] = arrays["cost"] + meal_term(meal, arrays["kcal"], t)
    return MealCombos(
        arrays["kcal"],
        arrays["protein"],
        arrays["carbs"],
        arrays["fat"],
        arrays["price"],
        arrays["cost"],
        blocks_f,
        blocks_l,
        np.array(starts, dtype=int),
    )


def _smallest(values: np.ndarray, k: int) -> np.ndarray:
    """Indices of the k smallest values, in increasing order (ties broken by index)."""
    if len(values) <= k:
        return np.argsort(values, kind="stable")
    part = np.argpartition(values, k - 1)[:k]
    return part[np.lexsort((part, values[part]))]


def _to_plan(problem: Problem, combos: dict[str, MealCombos], choice: dict[str, int]) -> DayPlan:
    plan = DayPlan()
    for meal in MEALS:
        cands = problem.candidates[meal]
        plan.meals[meal] = tuple((cands[i], lv) for i, lv in combos[meal].items(choice[meal]))
    return plan


# ---------------------------------------------------------------------------------------------------------
# The planner: beam search, then one-meal-at-a-time improvement


def planner_combos(problem: Problem) -> dict[str, MealCombos] | None:
    """Every valid combination per meal, without meals far from their calorie share. None if a meal has none.
    The week planner builds these once and reuses them for every day with the same foods and target."""
    t = problem.targets
    combos = {m: enumerate_meal(m, problem.candidates[m], t) for m in MEALS}
    if any(len(combos[m].cost) == 0 for m in MEALS):
        return None
    # Speed: drop meals far from their calorie share (the exact solver keeps them, so it stays the ceiling).
    for m in MEALS:
        share = SHARES[m] * t.kcal
        mask = (combos[m].kcal >= PRUNE_LOW * share) & (combos[m].kcal <= PRUNE_HIGH * share)
        if mask.any():
            combos[m] = combos[m].prune(mask)
    return combos


def solve_planner(
    problem: Problem,
    combos: dict[str, MealCombos] | None = None,
    extra: dict[str, np.ndarray] | None = None,
    budget: tuple[float, float] | None = None,
    warm: dict[str, int] | None = None,
    restarts: int = RESTARTS,
) -> DayPlan | None:
    """Plan one day. The week planner passes ``combos`` (from ``planner_combos``), ``extra`` (a penalty per
    candidate per meal, for variety) and ``budget`` (allowance in rupees, weight): the day then also pays
    ``weight x max(0, cost - allowance) / allowance x 100``. With ``warm`` (a previous plan's ``choice`` on
    the same combos) the beam search is skipped and only the local improvement runs, from that plan."""
    start = time.perf_counter()
    t = problem.targets
    if combos is None:
        combos = planner_combos(problem)
        if combos is None:
            return None
    if extra:
        combos = {m: replace(c, cost=c.cost + c.per_combo(extra[m])) if m in extra else c for m, c in combos.items()}

    def terms(kcal, protein, carbs, fat, price):
        value = day_terms(kcal, protein, carbs, fat, t)
        if budget is not None:
            allowance, weight = budget
            value = value + weight * np.maximum(0.0, price - allowance) / max(allowance, 1.0) * 100
        return value

    keys = ("kcal", "protein", "carbs", "fat", "price")
    if warm is not None:
        return _finish(problem, combos, *_improve(dict(warm), combos, terms, keys), start)

    # Shortlist per meal: how well the meal alone, scaled up to a whole day, would fit the day's target.
    short: dict[str, np.ndarray] = {}
    for m in MEALS:
        c, s = combos[m], SHARES[m]
        proxy = c.cost + s * terms(*(getattr(c, k) / s for k in keys))
        short[m] = _smallest(proxy, TOP_PER_MEAL)

    # Beam over meals: partial plans ranked by their costs plus the day terms scaled to the share covered.
    beam_choice = short[MEALS[0]][:, None]  # (b, meals so far)
    covered = SHARES[MEALS[0]]
    c0 = combos[MEALS[0]]
    sums = {k: getattr(c0, k)[beam_choice[:, 0]] for k in keys}
    cost = c0.cost[beam_choice[:, 0]]
    for m in MEALS[1:]:
        c, sl = combos[m], short[m]
        covered += SHARES[m]
        new = {k: (sums[k][:, None] + getattr(c, k)[sl][None, :]).ravel() for k in sums}
        new_cost = (cost[:, None] + c.cost[sl][None, :]).ravel()
        last = m == MEALS[-1]
        scale = 1.0 if last else covered
        rank = new_cost + scale * terms(*(new[k] / scale for k in keys))
        keep = _smallest(rank, BEAM_WIDTH)
        b_idx, s_idx = np.divmod(keep, len(sl))
        beam_choice = np.concatenate([beam_choice[b_idx], sl[s_idx][:, None]], axis=1)
        sums = {k: v[keep] for k, v in new.items()}
        cost = new_cost[keep]

    best_choice, best_value = None, float("inf")
    for row in beam_choice[:restarts]:
        choice, value = _improve({m: int(row[j]) for j, m in enumerate(MEALS)}, combos, terms, keys)
        if value < best_value - 1e-9:
            best_choice, best_value = choice, value
    return _finish(problem, combos, best_choice, best_value, start)


def _finish(problem: Problem, combos, choice: dict[str, int], value: float, start: float) -> DayPlan:
    plan = _to_plan(problem, combos, choice)
    plan.choice = dict(choice)
    plan.seconds = time.perf_counter() - start
    return plan


def _improve(choice: dict[str, int], combos, terms, keys) -> tuple[dict[str, int], float]:
    """Change one meal, then two meals at once, for their best combinations until nothing improves.

    Single changes miss moves such as "a smaller breakfast and a bigger lunch" that only help together, so
    each pair of meals is also searched over each meal's PAIR_TOP best combinations given the rest.
    """

    def rest(choice: dict[str, int], skip: tuple[str, ...]) -> tuple[dict[str, float], float]:
        kept = [o for o in MEALS if o not in skip]
        return (
            {k: sum(getattr(combos[o], k)[choice[o]] for o in kept) for k in keys},
            sum(combos[o].cost[choice[o]] for o in kept),
        )

    def values_for(m: str, choice: dict[str, int]) -> np.ndarray:
        """Objective of the whole day for every combination of meal m, the other meals fixed."""
        others, other_cost = rest(choice, (m,))
        c = combos[m]
        return other_cost + c.cost + terms(*(others[k] + getattr(c, k) for k in keys))

    while True:
        changed = False
        for m in MEALS:
            values = values_for(m, choice)
            best = int(np.argmin(values))
            if values[best] < values[choice[m]] - 1e-9:
                choice[m] = best
                changed = True
        cache: dict[str, np.ndarray] = {}  # values_for per meal, valid until the next change
        for a, b in itertools.combinations(MEALS, 2):
            for m in (a, b):
                if m not in cache:
                    cache[m] = values_for(m, choice)
            current = float(cache[a][choice[a]])
            top_a = _smallest(cache[a], PAIR_TOP)
            top_b = _smallest(cache[b], PAIR_TOP)
            others, other_cost = rest(choice, (a, b))
            ca, cb = combos[a], combos[b]
            grid = {k: others[k] + getattr(ca, k)[top_a][:, None] + getattr(cb, k)[top_b][None, :] for k in keys}
            values = other_cost + ca.cost[top_a][:, None] + cb.cost[top_b][None, :] + terms(*grid.values())
            i, j = np.unravel_index(int(np.argmin(values)), values.shape)
            if values[i, j] < current - 1e-9:
                choice[a], choice[b] = int(top_a[i]), int(top_b[j])
                changed = True
                cache.clear()
        if not changed:
            return choice, float(values_for(MEALS[0], choice)[choice[MEALS[0]]])


# ---------------------------------------------------------------------------------------------------------
# Swap one dish


def swap_dish(
    targets: Targets,
    meal: str,
    candidates: tuple[Candidate, ...],
    keep: set[str],
    fixed: dict[str, float],
) -> tuple[tuple[Candidate, float], ...] | None:
    """Re-plan one meal after the person drops a dish from it.

    ``candidates`` are the meal's foods without the dropped one, ``keep`` the keys of the meal's other foods
    and ``fixed`` the kcal/protein/carbs/fat of the rest of the day, which doesn't change. The new meal
    minimises the same objective for the whole day; combinations that keep the meal's other foods (at any
    portion) win when any is valid, so dropping the dal keeps the roti. None if the meal has no valid
    combination left.
    """
    combos = enumerate_meal(meal, candidates, targets)
    if len(combos.cost) == 0:
        return None
    keep_idx = [i for i, c in enumerate(candidates) if c.key in keep]
    mask = np.concatenate(
        [
            np.all([(f == k).any(axis=1) for k in keep_idx], axis=0) if keep_idx else np.ones(len(f), dtype=bool)
            for f in combos.foods
        ]
    )
    keys = ("kcal", "protein", "carbs", "fat")
    values = combos.cost + day_terms(*(fixed[k] + getattr(combos, k) for k in keys), targets)
    if mask.any():
        values = np.where(mask, values, np.inf)
    best = int(np.argmin(values))
    return tuple((candidates[i], lv) for i, lv in combos.items(best))


# ---------------------------------------------------------------------------------------------------------
# Exact: mixed-integer program


def solve_exact(problem: Problem, time_limit: float = 60.0) -> DayPlan | None:
    """The same objective and rules as a MILP, solved by HiGHS.

    Binary x[m,i,l] = food i eaten at meal m at portion level l. Per meal: at most one level per food, 1 to
    MAX_FOODS foods, exactly one staple or one-pot dish (not at the snack), and at lunch and dinner the number
    of mains is at least the number of staples. Absolute deviations and one-sided excesses become continuous
    variables bounded below by the linear expressions they replace.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp

    start = time.perf_counter()
    t = problem.targets
    xs: list[tuple[str, int, float]] = []
    for m in MEALS:
        for i, c in enumerate(problem.candidates[m]):
            if c.role not in MEAL_ROLES[m]:
                continue
            for lv in LEVELS:
                if lv <= c.max_level + 1e-9:
                    xs.append((m, i, lv))
    nx = len(xs)
    # Continuous: dK, sP, oP, oF, dC, then one dM per meal.
    names = ["dK", "sP", "oP", "oF", "dC"] + [f"dM_{m}" for m in MEALS]
    col = {n: nx + j for j, n in enumerate(names)}
    nv = nx + len(names)

    def macro(key: str, meal: str | None = None) -> np.ndarray:
        row = np.zeros(nv)
        for j, (m, i, lv) in enumerate(xs):
            if meal is None or m == meal:
                row[j] = getattr(problem.candidates[m][i], key) * lv
        return row

    cvec = np.zeros(nv)
    for j, (m, i, _) in enumerate(xs):
        cvec[j] = problem.candidates[m][i].penalty
    cvec[col["dK"]] = W_KCAL
    cvec[col["sP"]] = W_PROTEIN_SHORT
    cvec[col["oP"]] = W_PROTEIN_OVER
    cvec[col["oF"]] = W_FAT_OVER
    cvec[col["dC"]] = W_CARBS
    for m in MEALS:
        cvec[col[f"dM_{m}"]] = W_MEAL

    rows, lo, hi = [], [], []

    def add(row: np.ndarray, lower: float, upper: float) -> None:
        rows.append(row)
        lo.append(lower)
        hi.append(upper)

    def pct(key: str, target: float, meal: str | None = None) -> np.ndarray:
        return macro(key, meal) * (100.0 / target)

    k_row, p_row, f_row = pct("kcal", t.kcal), pct("protein", t.protein), pct("fat", t.fat)
    c_row = pct("carbs", max(t.carbs, 1.0))
    # dK >= |100 K / T - 100|
    r = -k_row.copy()
    r[col["dK"]] = 1
    add(r, -100.0, np.inf)
    r = k_row.copy()
    r[col["dK"]] = 1
    add(r, 100.0, np.inf)
    # sP >= 100 - 100 P / P_T
    r = p_row.copy()
    r[col["sP"]] = 1
    add(r, 100.0, np.inf)
    # oP >= 100 P / P_T - 130
    r = -p_row.copy()
    r[col["oP"]] = 1
    add(r, -100.0 * PROTEIN_OVER_RATIO, np.inf)
    # oF >= 100 F / F_T - 100
    r = -f_row.copy()
    r[col["oF"]] = 1
    add(r, -100.0, np.inf)
    # dC >= |100 C / C_T - 100|
    target_c = 100.0 * t.carbs / max(t.carbs, 1.0)
    r = -c_row.copy()
    r[col["dC"]] = 1
    add(r, -target_c, np.inf)
    r = c_row.copy()
    r[col["dC"]] = 1
    add(r, target_c, np.inf)
    for m in MEALS:
        mk = pct("kcal", t.kcal, m)
        share = 100.0 * SHARES[m]
        r = -mk.copy()
        r[col[f"dM_{m}"]] = 1
        add(r, -share, np.inf)
        r = mk.copy()
        r[col[f"dM_{m}"]] = 1
        add(r, share, np.inf)

        cands = problem.candidates[m]
        count = np.zeros(nv)
        base = np.zeros(nv)
        mains_minus_staples = np.zeros(nv)
        per_food: dict[int, np.ndarray] = {}
        for j, (mm, i, _) in enumerate(xs):
            if mm != m:
                continue
            count[j] = 1
            per_food.setdefault(i, np.zeros(nv))[j] = 1
            role = cands[i].role
            if role in BASE_ROLES:
                base[j] = 1
            if role == "main":
                mains_minus_staples[j] = 1
            elif role == "staple":
                mains_minus_staples[j] = -1
        for row in per_food.values():
            add(row, -np.inf, 1.0)
        add(count, 1.0, MAX_FOODS[m])
        if m != SNACK:
            add(base, 1.0, 1.0)
        if m in (LUNCH, DINNER):
            add(mains_minus_staples, 0.0, np.inf)

    integrality = np.concatenate([np.ones(nx), np.zeros(len(names))])
    bounds = Bounds(np.zeros(nv), np.concatenate([np.ones(nx), np.full(len(names), np.inf)]))
    res = milp(
        cvec,
        constraints=LinearConstraint(np.array(rows), lo, hi),
        integrality=integrality,
        bounds=bounds,
        options={"time_limit": time_limit},
    )
    if res.x is None:
        return None
    plan = DayPlan()
    for m in MEALS:
        chosen = [(problem.candidates[mm][i], lv) for j, (mm, i, lv) in enumerate(xs) if mm == m and res.x[j] > 0.5]
        plan.meals[m] = tuple(chosen)
    plan.seconds = time.perf_counter() - start
    return plan
