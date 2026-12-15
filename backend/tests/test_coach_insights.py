"""Unit tests for the weight forecast (app.coach.forecast) and the rate-change check (app.coach.changepoint)."""

import random
from datetime import date, timedelta

from app.coach import Profile, estimate_expenditure
from app.coach.changepoint import check_rate_change
from app.coach.forecast import fit_level, forecast_weight

AS_OF = date(2026, 3, 31)
PROFILE = Profile(sex="female", age=30, height_cm=162, weight_kg=70, activity="light")


def _weights(days: int, rate_per_week, noise: float = 0.3, seed: int = 1, every: int = 1) -> dict[date, float]:
    """Daily weigh-ins ending on AS_OF; ``rate_per_week(day_index)`` gives the true slope on each day."""
    rng = random.Random(seed)
    out, level = {}, 72.0
    for i in range(days):
        level += rate_per_week(i) / 7
        if i % every == 0:
            out[AS_OF - timedelta(days=days - 1 - i)] = level + rng.gauss(0, noise)
    return out


def test_level_needs_enough_weigh_ins():
    assert fit_level({AS_OF: 70.0, AS_OF - timedelta(days=1): 70.1}, AS_OF) is None


def test_level_recovers_line():
    weights = _weights(28, lambda _: -0.5, noise=0.0)
    fit = fit_level(weights, AS_OF)
    assert fit is not None
    assert abs(fit.slope_kg_per_day * 7 + 0.5) < 1e-6
    assert abs(fit.level_kg - weights[AS_OF]) < 1e-6


def _forecast(target: int, weights: dict[date, float]):
    intakes = {AS_OF - timedelta(days=i): float(target) for i in range(28)}
    targets = dict.fromkeys(intakes, float(target))
    estimate = estimate_expenditure(PROFILE, intakes, weights, as_of=AS_OF)
    return forecast_weight(PROFILE, estimate, target, intakes, weights, targets, AS_OF)


def test_forecast_follows_the_energy_gap_and_widens():
    weights = _weights(28, lambda _: -0.4)
    low, high = _forecast(1400, weights), _forecast(2400, weights)
    assert low is not None and high is not None
    assert low.points[-1].mean_kg < high.points[-1].mean_kg  # eating less predicts a lower weight
    sds = [p.sd_kg for p in low.points]
    assert sds == sorted(sds)
    assert all(p.low80 < p.mean_kg < p.high80 for p in low.points)
    assert len(low.explanation) == 3


def test_forecast_none_without_weigh_ins():
    assert _forecast(1800, {}) is None


def test_check_needs_enough_data():
    assert check_rate_change(_weights(10, lambda _: -0.5), AS_OF) is None


def test_check_finds_a_clear_stall():
    weights = _weights(56, lambda i: -1.0 if i < 28 else 0.0, noise=0.2)
    check = check_rate_change(weights, AS_OF)
    assert check is not None
    assert check.verdict == "changed" and check.probability_changed >= 0.8
    assert abs((check.change_on - (AS_OF - timedelta(days=28))).days) <= 7
    assert check.rate_before < -0.6 and abs(check.rate_after) < 0.4


def test_check_does_not_cry_wolf_on_a_steady_line():
    weights = _weights(56, lambda _: -0.5, noise=0.2, seed=3)
    check = check_rate_change(weights, AS_OF)
    assert check is not None and check.verdict != "changed"
