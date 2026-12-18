"""Plateau detection: clear stalls are found, steady loss is not flagged, and too little data gives no answer."""

from datetime import date, timedelta

from app.coach.plateau import STALL_PROBABILITY, stall_probability, trend_drop

TODAY = date(2026, 3, 1)


def _series(rate_before: float, rate_after: float, bend_days_ago: int, wobble: float = 0.2) -> dict[date, float]:
    out = {}
    w = 80.0
    for back in range(42, -1, -1):
        day = TODAY - timedelta(days=back)
        w += (rate_after if back < bend_days_ago else rate_before) / 7
        out[day] = round(w + (wobble if back % 2 else -wobble), 2)
    return out


def test_clear_stall_is_found_and_dated():
    # A 3-week stall is not yet enough at the frozen threshold (it was set for 10% false alarms); 4 weeks is.
    assert stall_probability(_series(-0.8, 0.0, 21), TODAY).probability > 0.8
    fit = stall_probability(_series(-0.8, 0.0, 28), TODAY)
    assert fit is not None and fit.probability > STALL_PROBABILITY
    assert abs((TODAY - fit.bend).days - 28) <= 3
    assert fit.before_kg_per_week < -0.5


def test_steady_loss_is_not_flagged():
    fit = stall_probability(_series(-0.7, -0.7, 21), TODAY)
    assert fit is not None and fit.probability < 0.2


def test_too_few_readings():
    weekly = {TODAY - timedelta(days=7 * k): 80.0 - k for k in range(5)}
    assert stall_probability(weekly, TODAY) is None


def test_future_readings_are_ignored():
    data = _series(-0.8, 0.0, 21)
    data[TODAY + timedelta(days=3)] = 50.0
    assert stall_probability(data, TODAY) == stall_probability(_series(-0.8, 0.0, 21), TODAY)


def test_trend_drop_rule():
    assert trend_drop(_series(-0.8, -0.8, 0), TODAY) > 0.1
    assert trend_drop({TODAY: 80.0}, TODAY) is None


def test_coach_reports_plateau_for_loss_goal(client, onboarded):
    today = date.today()
    for back in range(40, 0, -1):
        w = 62 - 0.1 * max(back - 20, 0)  # losing, then flat for 20 days
        r = client.put(
            "/api/weights",
            headers=onboarded,
            json={
                "measured_on": str(today - timedelta(days=back)),
                "weight_kg": round(w + (0.15 if back % 2 else -0.15), 1),
            },
        )
        assert r.status_code == 200, r.text
    p = client.get(f"/api/coach?today={today}", headers=onboarded).json()["plateau"]
    assert p is not None and p["stalled"] is True and p["checks"]
