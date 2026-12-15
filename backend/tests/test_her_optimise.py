import random

import pytest

from app.her.optimise import NUTRIENTS, Option, Plan, Problem, kcal, objective, shortfall, solve_greedy, solve_ilp

pytest.importorskip("scipy")

EARS = {"iron_mg": 15.0, "calcium_mg": 800.0, "folate_ug": 180.0}


def opt(key, kcal_, iron=0.0, calcium=0.0, folate=0.0, max_portions=1, familiar=False):
    return Option(key, kcal_, {"iron_mg": iron, "calcium_mg": calcium, "folate_ug": folate}, max_portions, familiar)


def problem(options, iron=0.0, calcium=0.0, folate=0.0, budget=250.0, max_foods=3):
    gaps = {"iron_mg": iron, "calcium_mg": calcium, "folate_ug": folate}
    return Problem(gaps, EARS, tuple(options), budget, max_foods)


def test_greedy_can_be_trapped_where_the_integer_program_is_not():
    # Best iron per calorie first takes the snack, which leaves no room for the katori that closes the gap.
    p = problem([opt("snack", 100, iron=6), opt("katori", 200, iron=10)], iron=10, budget=200)
    assert solve_greedy(p).portions == {"snack": 1}
    assert shortfall(p, solve_greedy(p)) == pytest.approx(4 / 15)
    assert solve_ilp(p).portions == {"katori": 1}
    assert shortfall(p, solve_ilp(p)) == 0


def test_no_gap_means_no_suggestion():
    p = problem([opt("milk", 150, calcium=280)])
    assert solve_ilp(p).portions == {} and solve_greedy(p).portions == {}


def test_closes_the_gap_with_the_fewest_calories_and_prefers_familiar_foods():
    p = problem(
        [opt("paneer", 300, calcium=400), opt("curd", 90, calcium=180, max_portions=2), opt("milk", 150, calcium=280)],
        calcium=300,
    )
    # Two katoris of curd: 180 kcal and one food (milk + curd is 240 kcal; milk alone leaves 20 mg short).
    assert solve_ilp(p).portions == {"curd": 2}
    same = [opt("new", 100, iron=3), opt("usual", 100, iron=3, familiar=True)]
    assert solve_ilp(problem(same, iron=3)).portions == {"usual": 1}


@pytest.mark.parametrize("seed", range(40))
def test_both_respect_the_limits_and_the_integer_program_is_never_worse(seed):
    rng = random.Random(seed)
    options = [
        opt(
            f"f{i}",
            rng.uniform(30, 300),
            iron=rng.uniform(0, 5),
            calcium=rng.uniform(0, 300),
            folate=rng.uniform(0, 150),
            max_portions=rng.choice([1, 2]),
            familiar=rng.random() < 0.3,
        )
        for i in range(12)
    ]
    p = problem(
        options,
        iron=rng.uniform(0, 8),
        calcium=rng.uniform(0, 500),
        folate=rng.uniform(0, 100),
        budget=rng.choice([150, 250, 400]),
        max_foods=rng.choice([2, 3]),
    )
    by_key = {o.key: o for o in options}
    plans: dict[str, Plan] = {"ilp": solve_ilp(p), "greedy": solve_greedy(p)}
    for plan in plans.values():
        assert kcal(p, plan) <= p.budget_kcal + 1e-6
        assert len(plan.portions) <= p.max_foods
        assert all(0 < n <= by_key[k].max_portions for k, n in plan.portions.items())
    assert objective(p, plans["ilp"]) <= objective(p, plans["greedy"]) + 1e-6
    assert set(NUTRIENTS) == set(p.gaps)
