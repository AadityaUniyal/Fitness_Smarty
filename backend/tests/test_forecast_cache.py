"""The strength forecast is fitted once per set of inputs and refitted when the history before today changes."""

from datetime import date, timedelta
from types import SimpleNamespace

from app.training import service

TODAY = date(2026, 12, 19)


def _row(day: date, weight: float, reps: int = 8):
    return SimpleNamespace(performed_on=day, exercise_key="squat", weight_kg=weight, reps=reps, rir=2)


def _history(n: int, weight: float = 60.0):
    return {"squat": [_row(TODAY - timedelta(days=3 * (n - i)), weight + i) for i in range(n)]}


def test_same_inputs_fit_once_and_new_history_refits(monkeypatch):
    service._FORECAST_CACHE.clear()
    calls = []
    real = service._fit_forecasts
    monkeypatch.setattr(service, "_fit_forecasts", lambda *a: calls.append(1) or real(*a))
    high_rep = {"squat": False}

    first = service.performance_forecasts(_history(8), high_rep, TODAY)
    again = service.performance_forecasts(_history(8), high_rep, TODAY)
    assert first == again
    assert len(calls) == 1

    service.performance_forecasts(_history(9), high_rep, TODAY)  # one more past session
    service.performance_forecasts(_history(8), high_rep, TODAY + timedelta(days=1))  # a new day
    assert len(calls) == 3


def test_sets_logged_today_do_not_change_the_key(monkeypatch):
    service._FORECAST_CACHE.clear()
    calls = []
    real = service._fit_forecasts
    monkeypatch.setattr(service, "_fit_forecasts", lambda *a: calls.append(1) or real(*a))
    sets = _history(8)
    service.performance_forecasts(sets, {"squat": False}, TODAY)
    sets["squat"].append(_row(TODAY, 90.0))  # the forecast only uses days before today
    service.performance_forecasts(sets, {"squat": False}, TODAY)
    assert len(calls) == 1


def test_callers_cannot_change_the_cached_result():
    service._FORECAST_CACHE.clear()
    out = service.performance_forecasts(_history(8), {"squat": False}, TODAY)
    assert out, "eight sessions should be enough for a forecast"
    out["squat"]["e1rm"] = -1
    assert service.performance_forecasts(_history(8), {"squat": False}, TODAY)["squat"]["e1rm"] != -1


def test_cache_is_bounded(monkeypatch):
    service._FORECAST_CACHE.clear()
    monkeypatch.setattr(service, "_FORECAST_CACHE_SIZE", 3)
    for i in range(5):
        service.performance_forecasts(_history(2), {"squat": False}, TODAY + timedelta(days=i))
    assert len(service._FORECAST_CACHE) == 3
