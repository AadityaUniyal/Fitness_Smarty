from datetime import date

import pytest

from app.coach.trend import weight_trend

D0 = date(2026, 3, 1)


def test_empty_input_returns_empty_list():
    assert weight_trend({}) == []


def test_first_point_equals_first_reading():
    assert weight_trend({D0: 80.0}) == [(D0, 80.0)]


def test_daily_update_uses_alpha():
    trend = weight_trend({D0: 80.0, date(2026, 3, 2): 81.0}, alpha=0.1)
    # 80 + 0.1 * (81 - 80)
    assert trend[1][1] == pytest.approx(80.1)


def test_gap_uses_compounded_alpha():
    trend = weight_trend({D0: 80.0, date(2026, 3, 4): 81.0}, alpha=0.1)
    # 3-day gap: alpha_eff = 1 - 0.9**3 = 0.271
    assert trend[1][1] == pytest.approx(80.271)


def test_gap_equals_repeated_daily_updates_towards_same_reading():
    with_gap = weight_trend({D0: 80.0, date(2026, 3, 6): 78.0})
    daily = weight_trend({date(2026, 3, d): (80.0 if d == 1 else 78.0) for d in range(1, 7)})
    assert with_gap[-1][1] == pytest.approx(daily[-1][1])


def test_output_sorted_one_point_per_weigh_in():
    weights = {date(2026, 3, 5): 79.0, D0: 80.0, date(2026, 3, 3): 79.5}
    trend = weight_trend(weights)
    assert [d for d, _ in trend] == sorted(weights)


def test_invalid_alpha_rejected():
    with pytest.raises(ValueError):
        weight_trend({D0: 80.0}, alpha=0.0)
