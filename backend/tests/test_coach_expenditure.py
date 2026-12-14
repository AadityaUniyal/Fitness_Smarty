from datetime import date, timedelta

import pytest

from app.coach.expenditure import estimate_expenditure
from app.coach.profile import Profile, prior_tdee

MALE = Profile(sex="male", age=30, height_cm=180, weight_kg=80, activity="moderate")
FEMALE = Profile(sex="female", age=25, height_cm=165, weight_kg=60, activity="moderate")
START = date(2026, 3, 1)
AS_OF = START + timedelta(days=27)


def _days(n: int = 28) -> list[date]:
    return [START + timedelta(days=i) for i in range(n)]


def _noiseless(logged: float, kg_per_day: float, start_kg: float = 80.0):
    """Constant logged intake and a perfectly linear weight change over 28 days."""
    intakes = {d: logged for d in _days()}
    weights = {d: start_kg + kg_per_day * i for i, d in enumerate(_days())}
    return intakes, weights


def test_no_data_returns_prior_with_low_confidence():
    est = estimate_expenditure(MALE, {}, {}, as_of=AS_OF)
    mean, _ = prior_tdee(MALE)
    assert est.tdee == pytest.approx(mean)
    assert est.data_tdee is None and est.data_sd is None
    assert est.confidence == "low"
    assert est.logged_days == 0 and est.weigh_ins == 0
    assert any("formula" in line for line in est.explanation)


def test_too_few_weigh_ins_gives_no_data_estimate():
    intakes, weights = _noiseless(2000.0, -0.05)
    few = dict(list(sorted(weights.items()))[:3])
    est = estimate_expenditure(MALE, intakes, few, as_of=AS_OF)
    assert est.data_tdee is None
    assert est.confidence == "low"


def test_weigh_ins_must_span_ten_days():
    intakes, weights = _noiseless(2000.0, -0.05)
    short = {d: w for d, w in weights.items() if d < START + timedelta(days=9)}
    est = estimate_expenditure(MALE, intakes, short, as_of=AS_OF)
    assert est.data_tdee is None
    assert est.weight_slope_kg_per_week is None


def test_needs_seven_logged_days():
    intakes, weights = _noiseless(2000.0, -0.05)
    six = dict(list(sorted(intakes.items()))[:6])
    est = estimate_expenditure(MALE, six, weights, as_of=AS_OF)
    assert est.data_tdee is None
    assert est.weight_slope_kg_per_week is not None


def test_unlogged_days_are_missing_not_zero():
    _, weights = _noiseless(2000.0, 0.0)
    intakes = {d: 2000.0 for d in _days()[::4]}  # 7 of 28 days logged
    est = estimate_expenditure(MALE, intakes, weights, as_of=AS_OF)
    assert est.avg_logged_intake == pytest.approx(2000.0)
    assert est.logged_days == 7


def test_data_outside_window_is_ignored():
    intakes, weights = _noiseless(2000.0, -0.05)
    old = {d - timedelta(days=100): v for d, v in intakes.items()}
    est = estimate_expenditure(MALE, old, weights, as_of=AS_OF)
    assert est.logged_days == 0


def test_noiseless_case_recovers_known_tdee():
    # True TDEE 2,500: eating 2,000 means a 500 kcal/day deficit = 500/7700 kg/day.
    intakes, weights = _noiseless(2000.0, -500.0 / 7700.0)
    est = estimate_expenditure(MALE, intakes, weights, as_of=AS_OF)
    assert est.data_tdee == pytest.approx(2500.0, abs=1e-6)
    assert est.weight_slope_kg_per_week == pytest.approx(-7 * 500.0 / 7700.0)
    # Small pull towards the 2,759 kcal formula prior is expected.
    assert est.tdee == pytest.approx(2500.0, abs=15.0)
    assert est.confidence == "high"


def test_under_reporting_absorbed_at_maintenance():
    # True TDEE 2,500 at maintenance, user logs only 75% of what they eat.
    intakes, weights = _noiseless(0.75 * 2500.0, 0.0, start_kg=60.0)
    est = estimate_expenditure(FEMALE, intakes, weights, as_of=AS_OF)
    effective = 0.75 * 2500.0
    assert est.tdee == pytest.approx(effective, abs=15.0)


def test_low_coverage_widens_uncertainty():
    intakes, weights = _noiseless(2000.0, -0.05)
    sparse = {d: v for i, (d, v) in enumerate(sorted(intakes.items())) if i % 2 == 0}
    full = estimate_expenditure(MALE, intakes, weights, as_of=AS_OF)
    half = estimate_expenditure(MALE, sparse, weights, as_of=AS_OF)
    assert half.data_sd > full.data_sd


def test_noisier_weights_mean_wider_estimate():
    intakes, weights = _noiseless(2000.0, -0.05)
    noisy = {d: w + (0.8 if i % 2 else -0.8) for i, (d, w) in enumerate(sorted(weights.items()))}
    calm = estimate_expenditure(MALE, intakes, weights, as_of=AS_OF)
    rough = estimate_expenditure(MALE, intakes, noisy, as_of=AS_OF)
    assert rough.data_sd > calm.data_sd


def test_estimate_lies_between_prior_and_data():
    intakes, weights = _noiseless(2000.0, 0.0)
    est = estimate_expenditure(MALE, intakes, weights, as_of=AS_OF)
    assert est.data_tdee < est.tdee < est.prior_tdee


def test_explanation_is_plain_english_with_numbers():
    intakes, weights = _noiseless(2000.0, -500.0 / 7700.0)
    est = estimate_expenditure(MALE, intakes, weights, as_of=AS_OF)
    text = " ".join(est.explanation)
    assert 2 <= len(est.explanation) <= 4
    assert "fell 0.45 kg/week" in text
    assert "2,000 kcal" in text and "28 logged days" in text
    assert "posterior" not in text.lower()
