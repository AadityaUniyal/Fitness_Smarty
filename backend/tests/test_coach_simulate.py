from dataclasses import replace
from datetime import date, timedelta

import pytest

from app.coach.policies import adaptive_policy, static_formula_policy, weekly_formula_policy
from app.coach.profile import ACTIVITY_FACTORS
from app.coach.simulate import demo_history, sample_user, simulate_user

START = date(2026, 1, 5)


def test_simulation_is_deterministic():
    a = simulate_user(11, 6, adaptive_policy, start=START)
    b = simulate_user(11, 6, adaptive_policy, start=START)
    assert a.logged_intakes == b.logged_intakes
    assert a.weigh_ins == b.weigh_ins
    assert [t.calories for t in a.targets] == [t.calories for t in b.targets]
    assert a.tissue_kg == b.tissue_kg


def test_different_seeds_differ():
    assert sample_user(1) != sample_user(2)


def test_truth_differs_from_estimator_assumptions():
    users = [sample_user(s) for s in range(200)]
    assert len({round(u.truth.kcal_per_kg) for u in users}) > 100
    assert all(6000 <= u.truth.kcal_per_kg <= 8500 for u in users)
    mismatched = [u for u in users if abs(u.truth.activity_factor - ACTIVITY_FACTORS[u.profile.activity]) > 0.02]
    assert len(mismatched) > 100
    assert all(0.0 <= u.truth.under_report <= 0.30 for u in users)


def test_one_target_per_week_and_daily_records():
    result = simulate_user(3, 4, weekly_formula_policy, start=START)
    assert len(result.targets) == 4
    assert len(result.true_tdee) == len(result.actual_intake) == 28
    assert len(result.tissue_kg) == 29
    assert all(START <= d < START + timedelta(days=28) for d in result.logged_intakes)


def test_static_policy_never_changes_target():
    result = simulate_user(5, 5, static_formula_policy, start=START)
    assert len({t.calories for t in result.targets}) == 1


def test_noise_is_paired_across_policies():
    # Same seed => same weigh-in days and logged days, whatever the policy does.
    a = simulate_user(8, 4, static_formula_policy, start=START)
    b = simulate_user(8, 4, adaptive_policy, start=START)
    assert a.weigh_ins.keys() == b.weigh_ins.keys()
    assert a.logged_intakes.keys() == b.logged_intakes.keys()


def test_logged_intake_reflects_under_reporting():
    base = sample_user(21)
    user = replace(
        base,
        truth=replace(base.truth, under_report=0.25, missing_log_rate=0.0, adherence_offset=0.0),
    )
    result = simulate_user(21, 4, static_formula_policy, start=START, user=user)
    logged_mean = sum(result.logged_intakes.values()) / len(result.logged_intakes)
    actual_mean = sum(result.actual_intake) / len(result.actual_intake)
    assert logged_mean / actual_mean == pytest.approx(0.75, abs=0.02)


def test_demo_history_is_deterministic_and_ends_yesterday():
    a = demo_history(seed=7, weeks=4, start=START)
    b = demo_history(seed=7, weeks=4, start=START)
    assert a["intakes"] == b["intakes"] and a["weights"] == b["weights"]
    default = demo_history(seed=7, weeks=2)
    assert max(default["weights"]) <= date.today() - timedelta(days=1)
    assert max(default["intakes"]) <= date.today() - timedelta(days=1)


def test_demo_history_looks_realistic():
    demo = demo_history(seed=7, weeks=8, start=START)
    assert demo["goal"].kind == "lose"
    assert len(demo["weights"]) >= 40
    assert len(demo["intakes"]) >= 40
    assert all(1000 < v < 5000 for v in demo["intakes"].values())
    first, last = min(demo["weights"]), max(demo["weights"])
    assert demo["weights"][last] < demo["weights"][first]
