from collections import Counter

from app.planner.foods import BREAKFAST, DINNER, LUNCH, SNACK
from app.planner.optimise import Candidate, Problem, Targets, meets_target, solve_planner, totals
from app.planner.prices import PRICE_PER_PORTION, price_of
from app.planner.week import WeekSettings, day_cost, day_keys, solve_week


def cand(key, role, kcal, protein, carbs, fat, price, **kw):
    return Candidate(key, key, "1 portion", 100.0, role, kcal, protein, carbs, fat, familiar=True, price=price, **kw)


ROTI = cand("roti", "staple", 150, 4, 30, 2, 6)
RICE = cand("rice", "staple", 180, 4, 40, 0.5, 8)
POHA = cand("poha", "onepot", 270, 7, 45, 8, 15)
UPMA = cand("upma", "onepot", 260, 7, 42, 8, 15)
OATS = cand("oats", "onepot", 250, 9, 40, 6, 12)
DALS = [cand(f"dal{i}", "main", 120 + 5 * i, 7, 15, 3, 15) for i in range(4)]
PANEER = cand("paneer", "main", 250, 14, 8, 18, 40)
CHICKEN = cand("chicken", "main", 230, 26, 2, 12, 60)
MILK = cand("milk", "drink", 150, 8, 12, 8, 15)
CURD = cand("curd", "side", 90, 5, 7, 5, 12)
FRUITS = [cand(f"fruit{i}", "fruit", 100, 1, 25, 0.3, 10, max_level=1.0) for i in range(3)]
PEANUTS = cand("peanuts", "snack", 170, 7, 5, 14, 5, max_level=1.0)

PROBLEM = Problem(
    Targets(kcal=2000, protein=80, carbs=260, fat=60),
    {
        BREAKFAST: (POHA, UPMA, OATS, MILK, *FRUITS),
        LUNCH: (ROTI, RICE, *DALS, PANEER, CHICKEN, CURD),
        SNACK: (*FRUITS, PEANUTS, MILK),
        DINNER: (ROTI, RICE, *DALS, PANEER, CHICKEN, CURD),
    },
)


def test_every_plannable_food_has_a_price():
    assert price_of("ASC096", "staple") == PRICE_PER_PORTION["ASC096"]
    assert price_of("NOT-IN-TABLE", "main") > 0


def test_week_spreads_foods_and_keeps_targets():
    week = solve_week([PROBLEM] * 7, budget=None, settings=WeekSettings(w_var=3.0))
    assert week is not None and len(week.days) == 7
    uses = Counter(k for d in week.days for k in day_keys(d, varied_only=True))
    alone = [solve_planner(PROBLEM)] * 7  # the daily planner gives the same day every time
    alone_uses = Counter(k for d in alone for k in day_keys(d, varied_only=True))
    assert max(uses.values()) < max(alone_uses.values())
    assert len(uses) > len(alone_uses)
    assert sum(meets_target(PROBLEM.targets, totals(d)) for d in week.days) >= 5


def test_budget_pulls_the_week_cost_down():
    free = solve_week([PROBLEM] * 7, budget=None)
    tight = solve_week([PROBLEM] * 7, budget=0.7 * free.cost, settings=WeekSettings(w_budget=2.0))
    assert tight.cost < free.cost
    assert tight.cost == sum(day_cost(d) for d in tight.days)


def test_warm_start_never_makes_a_day_worse():
    from app.planner.optimise import objective

    first = solve_planner(PROBLEM)
    again = solve_planner(PROBLEM, warm=first.choice, combos=None)
    assert objective(PROBLEM, again) <= objective(PROBLEM, first) + 1e-9


def test_no_valid_day_means_no_week():
    empty = Problem(PROBLEM.targets, {**PROBLEM.candidates, LUNCH: (CURD,)})
    assert solve_week([empty] * 7, budget=None) is None
