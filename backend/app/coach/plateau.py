"""Has weight loss stalled? A change-point test on the weigh-ins, and the fixed rule it is compared with.

The question is hard because water moves the scale by a kilogram or more from day to day while fat loss moves
it by about 0.1 kg. Two detectors (protocol: ``eval/PLATEAU_PROTOCOL.md``):

* **Change point (``stall_probability``).** Over the last 42 days, fit a continuous two-piece line ("hinge")
  with the bend at each candidate day and keep the best fit. The slope after the bend has a standard error from
  the residuals, inflated by ``(1 + φ) / (1 − φ)`` because water makes neighbouring readings move together (φ is
  the lag-1 autocorrelation of a single line's residuals). The result is the probability, under a normal
  approximation, that the slope after the bend is above ``STALL_KG_PER_WEEK`` (losing less than 0.1 kg a week).
* **Fixed rule (``trend_drop``).** How much the smoothed trend weight fell over the last 14 days.

Both use only the readings up to the day asked about. Neither changes calories: the weekly re-plan already
adjusts the target from the same weigh-ins, so a notice that also cut calories would count the stall twice.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from .trend import weight_trend

WINDOW_DAYS = 42
MIN_DAYS_AFTER_BEND = 14
MIN_READINGS_AFTER_BEND = 4
MIN_READINGS = 6
STALL_KG_PER_WEEK = -0.1
MAX_PHI = 0.9
RULE_DAYS = 14
# Frozen on the development seeds (eval/results/plateau_eval_dev.json): 10% of steady losers get a false alarm.
STALL_PROBABILITY = 0.894


@dataclass(frozen=True)
class StallFit:
    probability: float  # that the slope after the bend is above STALL_KG_PER_WEEK
    bend: date
    slope_kg_per_week: float  # after the bend
    slope_sd: float
    before_kg_per_week: float  # before the bend


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def stall_probability(weights: Mapping[date, float], today: date) -> StallFit | None:
    """The change-point test on readings from the last ``WINDOW_DAYS`` days up to ``today``. None when there
    are too few readings to judge."""
    start = today - timedelta(days=WINDOW_DAYS)
    days = sorted(d for d in weights if start < d <= today)
    if len(days) < MIN_READINGS:
        return None
    t = np.array([(d - today).days for d in days], dtype=float)  # days, ≤ 0
    y = np.array([weights[d] for d in days], dtype=float)
    n = len(t)

    # Correlation of the noise, from a single straight line's residuals.
    line = np.column_stack([np.ones(n), t])
    coef, *_ = np.linalg.lstsq(line, y, rcond=None)
    r = y - line @ coef
    denom = float(r @ r)
    phi = float(r[1:] @ r[:-1]) / denom if denom > 0 else 0.0
    phi = min(max(phi, 0.0), MAX_PHI)
    inflate = (1 + phi) / (1 - phi)

    best: tuple[float, float, np.ndarray, np.ndarray] | None = None
    for tau in t:
        after = t > tau
        if -tau < MIN_DAYS_AFTER_BEND or after.sum() < MIN_READINGS_AFTER_BEND or (~after).sum() < 2:
            continue
        x = np.column_stack([np.ones(n), t, np.maximum(0.0, t - tau)])
        beta, *_ = np.linalg.lstsq(x, y, rcond=None)
        sse = float(((y - x @ beta) ** 2).sum())
        if best is None or sse < best[0]:
            best = (sse, tau, beta, x)
    if best is None:
        return None
    sse, tau, beta, x = best
    sigma2 = sse / max(n - 3, 1)
    xtx_inv = np.linalg.pinv(x.T @ x)
    c = np.array([0.0, 1.0, 1.0])
    var = sigma2 * inflate * float(c @ xtx_inv @ c)
    slope = float(beta[1] + beta[2]) * 7
    sd = math.sqrt(max(var, 1e-12)) * 7
    prob = 1.0 - _normal_cdf((STALL_KG_PER_WEEK - slope) / sd)
    return StallFit(
        probability=prob,
        bend=today + timedelta(days=int(tau)),
        slope_kg_per_week=slope,
        slope_sd=sd,
        before_kg_per_week=float(beta[1]) * 7,
    )


def trend_drop(weights: Mapping[date, float], today: date) -> float | None:
    """How many kg the trend weight fell over the last ``RULE_DAYS`` days (positive = lost). None without a
    reading on or before the start of that span."""
    trend = weight_trend({d: w for d, w in weights.items() if d <= today})
    if not trend:
        return None
    cutoff = today - timedelta(days=RULE_DAYS)
    earlier = [v for d, v in trend if d <= cutoff]
    if not earlier:
        return None
    return earlier[-1] - trend[-1][1]
