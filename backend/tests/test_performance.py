import math
import random
from datetime import date, timedelta

import numpy as np
import pytest

from app.training import performance as perf


def test_numpy_t_cdf_matches_scipy():
    stats = pytest.importorskip("scipy.stats")
    xs = np.linspace(-25, 25, 501)
    for nu in (1.0, 2.5, 6.0, 31.0, 400.0):
        assert np.abs(perf.t_cdf_numpy(xs, nu) - stats.t.cdf(xs, nu)).max() < 1e-10


def _clean_world(k_local: float, k_system: float, seed: int = 2) -> perf.PerformanceModel:
    """Three lifts observed directly (no rounding) with known fatigue at tau = 4 days."""
    rng = random.Random(seed)
    day, model, loads = date(2026, 1, 1), perf.PerformanceModel(), {}
    base = {"a": 4.4, "b": 3.9, "c": 4.1}
    for n in range(60):
        day += timedelta(days=rng.choice((1, 2, 2, 3)))
        hard = {e: rng.choice((0, 2, 3, 4, 6, 8)) for e in base}
        ys = {}
        for e in base:
            if not hard[e]:
                continue
            local = sum(v.get(e, 0) * math.exp(-(day - d).days / 4) for d, v in loads.items()) / 10
            system = sum(sum(v.values()) * math.exp(-(day - d).days / 4) for d, v in loads.items()) / 10
            ys[e] = base[e] + 0.002 * n - k_local * local - k_system * system + rng.gauss(0, 0.03)
        model.update(day, ys, hard)
        loads[day] = hard
    return model


def test_recovers_fatigue_size_and_a_short_time_constant():
    # The time constant is only weakly identified (2 and 4 days fit similar data); the size of the effect is not.
    model = _clean_world(0.06, 0.02)
    weights = dict(zip(perf.TAUS, model.weights(), strict=True))
    assert weights[None] < 0.01
    best = max(weights, key=weights.get)
    assert best in (2.0, 4.0)
    f = model.filters[perf.TAUS.index(best)]
    assert 0.03 < f.m[0] < 0.09
    sigma = math.sqrt(f.b / (f.a - 1))
    assert 0.02 < sigma < 0.045


def test_forecast_is_ordered_and_brackets_the_trend():
    model = _clean_world(0.0, 0.0)
    fc = model.forecast("a", date(2026, 6, 1))
    q = fc.quantiles(np.array([0.1, 0.5, 0.9]))
    assert q[0] < q[1] < q[2]
    assert abs(sum(c.weight for c in fc.components) - 1) < 1e-9
    assert q[0] < fc.mean < q[2]


def test_bodyweight_sets_add_fatigue_load_but_are_not_observed():
    lifts = [
        perf.Lift(date(2026, 1, 1), "squat", 60.0, 5, 2),
        perf.Lift(date(2026, 1, 1), "push_up", None, 15, 1),
        perf.Lift(date(2026, 1, 1), "plank", None, 0, 0),
        perf.Lift(date(2026, 1, 1), "squat", 60.0, 5, 6),  # too easy to count as hard
    ]
    assert set(perf.session_observations(lifts)[date(2026, 1, 1)]) == {"squat"}
    assert perf.hard_sets(lifts)[date(2026, 1, 1)] == {"squat": 1, "push_up": 1}
    model = perf.fit(lifts)
    assert model.knows("squat") and not model.knows("push_up")


def test_few_sessions_give_wider_forecasts_than_many():
    model = _clean_world(0.0, 0.0)
    early = perf.PerformanceModel()
    early.update(date(2026, 1, 2), {"a": 4.4}, {"a": 3})
    early.update(date(2026, 1, 4), {"a": 4.41}, {"a": 3})
    width = lambda m: np.diff(m.forecast("a", date(2026, 6, 1)).quantiles(np.array([0.1, 0.9])))[0]  # noqa: E731
    assert width(early) > width(model)
