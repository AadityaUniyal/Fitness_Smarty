"""Smoothed "trend weight" for display.

Day-to-day scale readings swing by a kilogram or more with water, salt and gut content,
which hides the slow change in body tissue that users care about. An exponentially
weighted moving average (as popularised by John Walker's *The Hacker's Diet*) gives a
readable trend line.

Design choices:

* **Gap-aware.** People skip weigh-ins. A plain EWMA would treat a reading after a
  10-day gap like one after a 1-day gap and barely move. Applying the daily smoothing
  ``d`` times in a row is equivalent to ``alpha_eff = 1 - (1 - alpha) ** d``, so the
  trend catches up in proportion to the time that has passed.
* **One point per weigh-in date.** We do not invent values for days without a
  reading; the UI can draw straight lines between points.

The trend lags real change by roughly ``1/alpha`` days, which is why the expenditure
estimator uses a regression slope on raw weigh-ins rather than this curve.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date


def weight_trend(weights: Mapping[date, float], alpha: float = 0.1) -> list[tuple[date, float]]:
    """Return ``[(date, trend_kg), ...]`` sorted by date, one entry per weigh-in.

    The first trend value equals the first reading. ``alpha`` is the weight given to a
    new reading after a one-day gap and must be in (0, 1].
    """
    if not 0.0 < alpha <= 1.0:
        raise ValueError("alpha must be in (0, 1]")
    points: list[tuple[date, float]] = []
    for day in sorted(weights):
        reading = weights[day]
        if not points:
            points.append((day, reading))
            continue
        prev_day, prev_trend = points[-1]
        gap_days = (day - prev_day).days
        alpha_eff = 1.0 - (1.0 - alpha) ** gap_days
        points.append((day, prev_trend + alpha_eff * (reading - prev_trend)))
    return points
