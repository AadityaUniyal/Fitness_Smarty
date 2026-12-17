"""Roadmap planner (app/coach/roadmap.py): properties that must hold for every person, look and deadline."""

import time

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.coach.roadmap import (
    BANDS,
    LOOKS,
    MAX_WEEKS,
    BodyState,
    plan_roadmap,
)
from app.coach.targets import MAX_GAIN_FRACTION_PER_WEEK, MAX_LOSS_FRACTION_PER_WEEK


def state(weight: float, bf: float, sd: float = 0.05) -> BodyState:
    s2 = (sd * weight) ** 2
    return BodyState(bf * weight, (1 - bf) * weight, s2 + 0.04, s2 + 0.04, -s2 + 0.04)


people = st.fixed_dictionaries(
    {
        "sex": st.sampled_from(["male", "female"]),
        "weight": st.floats(45, 130),
        "bf": st.floats(0.07, 0.45),
        "look": st.sampled_from(LOOKS),
        "experience": st.sampled_from(["beginner", "intermediate", "advanced"]),
        "weeks": st.one_of(st.none(), st.integers(1, 120)),
        "no_deficit": st.booleans(),
    }
)


@settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(people)
def test_every_plan_is_safe_and_adds_up(p):
    rm = plan_roadmap(
        state(p["weight"], p["bf"]), p["sex"], p["look"], p["experience"], p["weeks"], no_deficit=p["no_deficit"]
    )
    assert 1 <= rm.weeks <= MAX_WEEKS
    # Phases tile the timeline exactly, in order.
    week = 0
    for phase in rm.phases:
        assert phase.start_week == week and phase.weeks > 0
        week += phase.weeks
    assert week == rm.weeks
    assert len(rm.weekly_rates) == rm.weeks
    assert all(-MAX_LOSS_FRACTION_PER_WEEK <= r <= MAX_GAIN_FRACTION_PER_WEEK for r in rm.weekly_rates)
    if p["no_deficit"]:
        assert all(r >= 0 for r in rm.weekly_rates)
    # No run of lean-out longer than the diet-break interval.
    assert all(ph.weeks <= 10 for ph in rm.phases if ph.kind == "lean_out")
    assert len(rm.path) == rm.weeks + 1
    for point in rm.path:
        assert point.body_fat_lo <= point.body_fat <= point.body_fat_hi
        assert point.weight_lo <= point.weight <= point.weight_hi
    assert rm.reasons


@pytest.mark.parametrize("look", ["muscular", "fit", "slim"])
def test_someone_well_above_the_band_leans_out_first(look):
    rm = plan_roadmap(state(85, 0.30), "male", look, weeks=30)
    assert rm.phases[0].kind == "lean_out"
    assert rm.path[-1].body_fat < rm.path[0].body_fat


def test_lean_beginner_who_wants_muscle_builds_and_gains_lean_mass():
    rm = plan_roadmap(state(66, 0.12), "male", "muscular", "beginner", weeks=20)
    assert rm.phases[0].kind in ("build", "recomp")
    assert any(p.kind == "build" for p in rm.phases)
    assert rm.path[-1].lean > rm.path[0].lean + 1.0
    assert rm.reaches_target


def test_a_deadline_too_close_says_so_and_gives_the_earliest_date():
    rm = plan_roadmap(state(95, 0.35), "female", "slim", weeks=6)
    assert not rm.reaches_target
    assert rm.earliest_weeks is not None and rm.earliest_weeks > 6
    assert any("earliest realistic" in line for line in rm.reasons)


def test_whenever_realistic_reaches_the_band():
    rm = plan_roadmap(state(95, 0.35), "female", "slim", weeks=None)
    band = BANDS["slim"]["female"]
    assert rm.reaches_target
    assert band[0] <= rm.path[-1].body_fat <= band[1]


def test_pregnancy_or_breastfeeding_never_gets_a_deficit():
    rm = plan_roadmap(state(75, 0.36), "female", "slim", weeks=20, no_deficit=True)
    assert all(r >= 0 for r in rm.weekly_rates)
    assert not rm.reaches_target
    assert any("won't plan any fat loss" in line for line in rm.reasons)


def test_previous_rate_keeps_the_plan_steady():
    s = state(80, 0.20)
    free = plan_roadmap(s, "male", "fit", "beginner", weeks=12)
    held = plan_roadmap(s, "male", "fit", "beginner", weeks=12, previous_rate=free.weekly_rates[0])
    assert held.weekly_rates[0] == free.weekly_rates[0]


def test_planning_is_fast_enough_for_a_free_server():
    s = state(82, 0.27)
    start = time.perf_counter()
    for _ in range(5):
        plan_roadmap(s, "male", "muscular", "beginner", weeks=52)
    assert (time.perf_counter() - start) / 5 < 0.2


def test_baseline_goals_match_what_the_app_does_today():
    from app.coach.roadmap import TRAINING_GOAL
    from app.coach.roadmap_policies import LOOK_DEFAULT_GOAL
    from app.training.service import DIET_FOR_GOAL

    for look, goal in TRAINING_GOAL.items():
        assert LOOK_DEFAULT_GOAL[look] == DIET_FOR_GOAL[goal]


def test_v3_policy_runs_a_short_simulation_safely():
    from app.coach.roadmap_policies import make_v3_policy
    from app.coach.simulate_body import simulate_body_user
    from app.coach.targets import MIN_CALORIES

    result = simulate_body_user(5000, 4, make_v3_policy())
    assert len(result.targets) == 4
    assert all(t.calories >= MIN_CALORIES[result.user.profile.sex] for t in result.targets)
