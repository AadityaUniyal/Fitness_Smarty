"""Has my rate of weight change really changed, or is it water? A Bayesian change-point check.

People quit when the scale stalls, yet a week or two of flat readings is often just water. This module
answers the question with a probability instead of a guess.

Model
-----
Over the last ``WINDOW_DAYS`` of weigh-ins, compare two explanations:

* **No change (M0):** weight = level + rate x time + noise.
* **One change (M1):** the same line, but the rate changes by ``c`` on some day ``tau`` and the line stays
  continuous: weight = level + rate x time + c x max(0, time - tau) + noise. ``tau`` is unknown, so the
  evidence for M1 is averaged over every candidate day that leaves enough weigh-ins on both sides.

Each is a Bayesian linear regression with Gaussian priors on the coefficients (level, rate, change) and a
known noise variance, so the marginal likelihood of the weigh-ins has a closed form and needs only 3 x 3
matrices. Bayes' rule with prior probability ``PRIOR_CHANGE_PROBABILITY`` gives P(rate changed | weigh-ins).

Noise variance comes from the best one-change fit, shrunk towards a typical 0.6 kg like the burn estimator,
and is inflated by ``(1 + r) / (1 - r)`` for day-to-day persistence of water weight (lag-1 correlation r).
Ignoring that persistence would make a few heavy days look like a trend and raise false alarms.

The answer depends on the prior for the size of a change (``CHANGE_PRIOR_SD_KG_PER_WEEK``): a wider prior
penalises M1 for the changes it allows but the data don't show. The thresholds for saying "changed" or
"no change" were chosen in simulation; ``eval/run_insights_eval.py`` reports false alarms and detection.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Literal

from .expenditure import MAX_AUTOCORR, NOISE_PRIOR_WEIGHT, TYPICAL_WEIGHT_NOISE_KG, _lag1_autocorrelation

WINDOW_DAYS = 56
MIN_WEIGH_INS = 8
MIN_SPAN_DAYS = 21
MIN_POINTS_FOR_AUTOCORR = 10
# A change point must leave at least this much data on each side.
MIN_SIDE_POINTS = 3
MIN_SIDE_DAYS = 7
# Gaussian priors (kg, kg/week). Weight is fitted in weeks so rates come out in kg/week.
LEVEL_PRIOR_SD_KG = 10.0
RATE_PRIOR_SD = 1.0
CHANGE_PRIOR_SD_KG_PER_WEEK = 0.5
PRIOR_CHANGE_PROBABILITY = 0.5
# What the app says at each probability.
CHANGED_AT = 0.8
UNCHANGED_AT = 0.2

Verdict = Literal["changed", "unchanged", "unclear"]


@dataclass(frozen=True)
class RateCheck:
    as_of: date
    window_days: int
    weigh_ins: int
    probability_changed: float
    verdict: Verdict
    change_on: date | None
    rate_before: float
    rate_before_sd: float
    rate_after: float
    rate_after_sd: float
    rate_overall: float
    rate_overall_sd: float
    noise_sd_kg: float
    explanation: list[str] = field(default_factory=list)


def check_rate_change(
    weights: Mapping[date, float],
    as_of: date,
    window_days: int = WINDOW_DAYS,
    change_prior_sd: float = CHANGE_PRIOR_SD_KG_PER_WEEK,
    prior_change_probability: float = PRIOR_CHANGE_PROBABILITY,
) -> RateCheck | None:
    """P(the weight trend's rate changed within the window), or None with too few weigh-ins."""
    start = as_of - timedelta(days=window_days - 1)
    points = sorted((d, w) for d, w in weights.items() if start <= d <= as_of and w > 0)
    if len(points) < MIN_WEIGH_INS or (points[-1][0] - points[0][0]).days < MIN_SPAN_DAYS:
        return None
    days = [d for d, _ in points]
    xs = [(d - as_of).days / 7.0 for d in days]
    ys = [w for _, w in points]
    taus = _candidate_changes(days)
    if not taus:
        return None

    noise_var = _noise_variance(xs, ys, [xs[i] for i in taus])
    y_mean = sum(ys) / len(ys)
    prior0 = _Prior(mean=[y_mean, 0.0], var=[LEVEL_PRIOR_SD_KG**2, RATE_PRIOR_SD**2])
    prior1 = _Prior(mean=[y_mean, 0.0, 0.0], var=[LEVEL_PRIOR_SD_KG**2, RATE_PRIOR_SD**2, change_prior_sd**2])
    fit0 = _bayes_fit([[1.0, x] for x in xs], ys, noise_var, prior0)
    fits1 = [_bayes_fit([[1.0, x, max(0.0, x - xs[i])] for x in xs], ys, noise_var, prior1) for i in taus]
    log_m1 = _log_mean_exp([f.log_evidence for f in fits1])
    log_odds = (
        math.log(prior_change_probability) - math.log(1.0 - prior_change_probability) + log_m1 - fit0.log_evidence
    )
    probability = 1.0 / (1.0 + math.exp(-log_odds)) if log_odds > -700 else 0.0

    best = max(range(len(fits1)), key=lambda k: fits1[k].log_evidence)
    fit = fits1[best]
    rate_before, rate_change = fit.mean[1], fit.mean[2]
    var_after = fit.cov[1][1] + fit.cov[2][2] + 2.0 * fit.cov[1][2]
    verdict: Verdict = (
        "changed" if probability >= CHANGED_AT else "unchanged" if probability <= UNCHANGED_AT else "unclear"
    )
    check = RateCheck(
        as_of=as_of,
        window_days=window_days,
        weigh_ins=len(points),
        probability_changed=probability,
        verdict=verdict,
        change_on=days[taus[best]],
        rate_before=rate_before,
        rate_before_sd=math.sqrt(fit.cov[1][1]),
        rate_after=rate_before + rate_change,
        rate_after_sd=math.sqrt(max(var_after, 0.0)),
        rate_overall=fit0.mean[1],
        rate_overall_sd=math.sqrt(fit0.cov[1][1]),
        noise_sd_kg=math.sqrt(noise_var),
    )
    return _with_explanation(check)


# ── Bayesian linear regression with known noise variance ──────────────────────────────────────────────


@dataclass(frozen=True)
class _Prior:
    mean: list[float]
    var: list[float]


@dataclass(frozen=True)
class _Fit:
    mean: list[float]
    cov: list[list[float]]
    log_evidence: float


def _bayes_fit(rows: Sequence[Sequence[float]], ys: Sequence[float], noise_var: float, prior: _Prior) -> _Fit:
    """Posterior of coefficients and log marginal likelihood of ``ys`` (Gaussian prior, known noise)."""
    p, n = len(prior.mean), len(ys)
    precision = [[(1.0 / prior.var[i] if i == j else 0.0) for j in range(p)] for i in range(p)]
    rhs = [prior.mean[i] / prior.var[i] for i in range(p)]
    for row, y in zip(rows, ys, strict=True):
        for i in range(p):
            rhs[i] += row[i] * y / noise_var
            for j in range(p):
                precision[i][j] += row[i] * row[j] / noise_var
    cov = _inverse(precision)
    mean = [sum(cov[i][j] * rhs[j] for j in range(p)) for i in range(p)]
    quad_prior = sum(m * m / v for m, v in zip(prior.mean, prior.var, strict=True))
    quad_post = sum(mean[i] * precision[i][j] * mean[j] for i in range(p) for j in range(p))
    log_det_prior_precision = -sum(math.log(v) for v in prior.var)
    log_evidence = (
        -0.5 * n * math.log(2.0 * math.pi * noise_var)
        + 0.5 * log_det_prior_precision
        - 0.5 * _log_det(precision)
        - 0.5 * (sum(y * y for y in ys) / noise_var + quad_prior - quad_post)
    )
    return _Fit(mean=mean, cov=cov, log_evidence=log_evidence)


def _candidate_changes(days: list[date]) -> list[int]:
    """Indices of weigh-ins that can be a change point: enough data and days on both sides."""
    out = []
    for i in range(MIN_SIDE_POINTS - 1, len(days) - MIN_SIDE_POINTS):
        if (days[i] - days[0]).days >= MIN_SIDE_DAYS and (days[-1] - days[i]).days >= MIN_SIDE_DAYS:
            out.append(i)
    return out


def _noise_variance(xs: list[float], ys: list[float], taus: list[float]) -> float:
    """Residual variance of the best one-change least-squares fit, shrunk and inflated for autocorrelation."""
    best: list[float] | None = None
    for tau in taus:
        rows = [[1.0, x, max(0.0, x - tau)] for x in xs]
        residuals = _ols_residuals(rows, ys)
        if best is None or sum(e * e for e in residuals) < sum(e * e for e in best):
            best = residuals
    assert best is not None
    dof = max(len(ys) - 3, 1)
    sample_var = sum(e * e for e in best) / dof
    shrunk = (dof * sample_var + NOISE_PRIOR_WEIGHT * TYPICAL_WEIGHT_NOISE_KG**2) / (dof + NOISE_PRIOR_WEIGHT)
    r = _lag1_autocorrelation(best) if len(ys) >= MIN_POINTS_FOR_AUTOCORR else 0.0
    return shrunk * (1.0 + r) / (1.0 - min(r, MAX_AUTOCORR))


def _ols_residuals(rows: list[list[float]], ys: list[float]) -> list[float]:
    p = len(rows[0])
    xtx = [[sum(r[i] * r[j] for r in rows) for j in range(p)] for i in range(p)]
    for i in range(p):  # a whisker of ridge keeps a hinge with few points after it solvable
        xtx[i][i] += 1e-9
    xty = [sum(r[i] * y for r, y in zip(rows, ys, strict=True)) for i in range(p)]
    inv = _inverse(xtx)
    beta = [sum(inv[i][j] * xty[j] for j in range(p)) for i in range(p)]
    return [y - sum(b * v for b, v in zip(beta, r, strict=True)) for r, y in zip(rows, ys, strict=True)]


def _inverse(m: list[list[float]]) -> list[list[float]]:
    """Gauss-Jordan inverse with partial pivoting (matrices here are at most 3 x 3)."""
    n = len(m)
    a = [[*row, *(1.0 if i == j else 0.0 for j in range(n))] for i, row in enumerate(m)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        lead = a[col][col]
        a[col] = [v / lead for v in a[col]]
        for r in range(n):
            if r != col and a[r][col] != 0.0:
                factor = a[r][col]
                a[r] = [v - factor * w for v, w in zip(a[r], a[col], strict=True)]
    return [row[n:] for row in a]


def _log_det(m: list[list[float]]) -> float:
    """log determinant of a symmetric positive-definite matrix, by Cholesky."""
    n = len(m)
    lower = [[0.0] * n for _ in range(n)]
    log_det = 0.0
    for i in range(n):
        for j in range(i + 1):
            s = m[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                lower[i][i] = math.sqrt(s)
                log_det += 2.0 * math.log(lower[i][i])
            else:
                lower[i][j] = s / lower[j][j]
    return log_det


def _log_mean_exp(values: list[float]) -> float:
    top = max(values)
    return top + math.log(sum(math.exp(v - top) for v in values) / len(values))


# ── Plain-English summary ─────────────────────────────────────────────────────────────────────────────


def _rate(kg_per_week: float) -> str:
    if abs(kg_per_week) < 0.05:
        return "holding steady"
    return f"{'losing' if kg_per_week < 0 else 'gaining'} {abs(kg_per_week):.2f} kg a week"


def _with_explanation(c: RateCheck) -> RateCheck:
    p = c.probability_changed
    when = f"{c.change_on.day} {c.change_on:%b}" if c.change_on else "recently"
    if c.verdict == "changed":
        slowed = abs(c.rate_after) < abs(c.rate_before) and c.rate_after * c.rate_before >= 0
        lines = [
            f"Your rate has really changed: {p:.0%} likely, from {_rate(c.rate_before)} to {_rate(c.rate_after)} "
            f"since about {when}.",
            (
                "That's more than water can explain. The coach will reflect it in next week's target as it shows up "
                "in your burn estimate."
                if slowed
                else "That's more than water can explain."
            ),
        ]
    elif c.verdict == "unchanged":
        lines = [
            f"No real change: only {p:.0%} likely that your rate has shifted. Over the last {c.window_days // 7} "
            f"weeks you've been {_rate(c.rate_overall)}.",
            f"Flat or jumpy days fit normal water swings of about ±{c.noise_sd_kg:.1f} kg. Keep going.",
        ]
    else:
        lines = [
            f"Too early to tell: {p:.0%} likely that your rate has changed (from {_rate(c.rate_before)} to "
            f"{_rate(c.rate_after)} since about {when}).",
            "Another week or two of weigh-ins will settle it.",
        ]
    return replace(c, explanation=lines)
