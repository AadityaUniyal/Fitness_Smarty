from datetime import date, timedelta

import pytest

from app.coach.expenditure import ExpenditureEstimate, estimate_expenditure
from app.coach.profile import Profile
from app.coach.targets import Goal, compute_target

MALE = Profile(sex="male", age=30, height_cm=180, weight_kg=80, activity="moderate")
FEMALE = Profile(sex="female", age=25, height_cm=165, weight_kg=60, activity="moderate")


def _estimate(tdee: float) -> ExpenditureEstimate:
    return ExpenditureEstimate(
        tdee=tdee,
        sd=100.0,
        prior_tdee=tdee,
        prior_sd=400.0,
        data_tdee=tdee,
        data_sd=110.0,
        weight_slope_kg_per_week=-0.5,
        avg_logged_intake=tdee - 500,
        logged_days=25,
        weigh_ins=20,
        window_days=28,
        confidence="high",
        explanation=[],
    )


def test_maintain_matches_expenditure_rounded_to_ten():
    target = compute_target(MALE, Goal("maintain", 0.0), _estimate(2734.0))
    assert target.calories == 2730
    assert target.applied_rate_kg_per_week == 0.0
    assert not (target.was_clamped or target.was_smoothed or target.hit_floor)


def test_loss_deficit_from_rate():
    # 0.5 kg/week * 7700 / 7 = 550 kcal/day
    target = compute_target(MALE, Goal("lose", 0.5), _estimate(2750.0))
    assert target.calories == 2200
    assert target.goal_rate_kg_per_week == pytest.approx(-0.5)


def test_gain_surplus_from_rate():
    # 0.25 kg/week * 7700 / 7 = 275 kcal/day
    target = compute_target(MALE, Goal("gain", 0.25), _estimate(2750.0))
    assert target.calories == 3020  # 3025 rounds to even ten


def test_loss_rate_clamped_to_one_percent():
    target = compute_target(MALE, Goal("lose", 2.0), _estimate(3500.0))
    assert target.was_clamped
    assert target.applied_rate_kg_per_week == pytest.approx(-0.8)
    assert any("cap" in r for r in target.reasons)


def test_gain_rate_clamped_to_half_percent():
    target = compute_target(MALE, Goal("gain", 1.0), _estimate(2750.0))
    assert target.was_clamped
    assert target.applied_rate_kg_per_week == pytest.approx(0.4)


def test_floor_limits_deficit_to_quarter_of_expenditure():
    # 0.6 kg/week would need ~660 kcal/day off 2400; the floor is 75% x 2400 = 1800.
    target = compute_target(FEMALE, Goal("lose", 0.6), _estimate(2400.0))
    assert target.hit_floor
    assert target.calories == 1800


def test_floor_is_sex_minimum_when_quarter_deficit_is_lower():
    small_male = Profile(sex="male", age=60, height_cm=160, weight_kg=50, activity="sedentary")
    # 75% x 1600 = 1200 < 1500, so the 1,500 kcal minimum applies.
    target = compute_target(small_male, Goal("lose", 0.4), _estimate(1600.0))
    assert target.hit_floor
    assert target.calories == 1500


def test_smoothing_limits_weekly_change():
    target = compute_target(MALE, Goal("maintain", 0.0), _estimate(2600.0), previous_calories=2000)
    assert target.was_smoothed
    assert target.calories == 2150


def test_smoothing_works_downwards_too():
    target = compute_target(MALE, Goal("maintain", 0.0), _estimate(2600.0), previous_calories=3000)
    assert target.calories == 2850


def test_no_smoothing_without_previous():
    target = compute_target(MALE, Goal("maintain", 0.0), _estimate(2600.0))
    assert not target.was_smoothed
    assert target.calories == 2600


def test_floor_overrides_smoothing():
    # Smoothing alone would allow 1100 + 150 = 1250; the 75% x 1800 = 1350 floor wins.
    target = compute_target(FEMALE, Goal("lose", 0.5), _estimate(1800.0), previous_calories=1100)
    assert target.hit_floor
    assert target.calories == 1350


def test_protein_capped_so_carbs_stay_positive_for_heavy_users():
    heavy = Profile(sex="female", age=40, height_cm=160, weight_kg=150, activity="sedentary")
    target = compute_target(heavy, Goal("lose", 0.5), _estimate(1500.0))
    assert target.carbs_g > 0
    assert target.protein_g * 4 <= 0.35 * target.calories + 4


@pytest.mark.parametrize("tdee", [1700.0, 2300.0, 3100.0, 4200.0])
@pytest.mark.parametrize("profile", [MALE, FEMALE])
def test_macros_sum_to_calories(profile, tdee):
    target = compute_target(profile, Goal("lose", 0.3), _estimate(tdee))
    kcal = 4 * target.protein_g + 4 * target.carbs_g + 9 * target.fat_g
    assert kcal == pytest.approx(target.calories, abs=10)
    assert target.protein_g == round(1.6 * profile.weight_kg)
    assert target.carbs_g >= 0
    assert 9 * target.fat_g == pytest.approx(0.25 * target.calories, abs=9)


def test_negative_rate_rejected():
    with pytest.raises(ValueError):
        compute_target(MALE, Goal("lose", -0.5), _estimate(2500.0))


def test_reasons_explain_number():
    target = compute_target(MALE, Goal("lose", 0.5), _estimate(2750.0))
    text = " ".join(target.reasons)
    assert "2,750 kcal/day" in text
    assert "deficit of about 550 kcal/day" in text


def test_under_reporter_in_correct_deficit_keeps_same_logged_target():
    # Eats 2,000 kcal against a true burn of 2,500 (deficit 500), but logs only 75% (1,500).
    # The goal is exactly that deficit, so the right logged target is what they log now.
    start = date(2026, 3, 1)
    days = [start + timedelta(days=i) for i in range(28)]
    intakes = {d: 1500.0 for d in days}
    weights = {d: 60.0 - 500.0 / 7700.0 * i for i, d in enumerate(days)}
    estimate = estimate_expenditure(FEMALE, intakes, weights, as_of=days[-1])
    goal = Goal("lose", round(500.0 * 7 / 7700.0, 4))
    target = compute_target(FEMALE, goal, estimate)
    assert target.calories == pytest.approx(1500, abs=20)
