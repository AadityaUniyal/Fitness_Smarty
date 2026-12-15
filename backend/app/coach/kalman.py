"""State-space (Kalman filter) estimate of daily energy expenditure (TDEE).

Same inputs, output and minimum-data rules as :func:`app.coach.expenditure.estimate_expenditure`;
only the way the data estimate is formed differs. Read that module first: the units of logging
(estimates are in *logged* calories, so under-reporting cancels in the target) and the
formula prior are unchanged.

Model
-----
One step per day, from the first weigh-in in the window to ``as_of``. The hidden state is

====== =========================================================================
``W``  body tissue weight (kg), i.e. weight without day-to-day water swings
``T``  expenditure in logged-calorie units (kcal/day)
``w``  water/gut-content offset on the scale (kg), an AR(1) process
``e``  relative error of the 7,700 kcal/kg rule for this user (constant)
``b``  how much unlogged days differ from the average logged day, relative (constant)
====== =========================================================================

and evolves as::

    W[t+1] = W[t] + (u[t] - T[t]) * (1 + e) / kcal_per_kg      (energy balance)
    T[t+1] = T[t] + process noise (sd TDEE_STEP_SD)              (slow random walk)
    w[t+1] = WATER_PHI * w[t] + innovation                       (water lasts a few days)
    scale reading[t] = W[t] + w[t] + day-specific noise

where ``u[t]`` is the logged intake. On a day without a food log we do *not* assume zero:
``u[t] = mean logged intake * (1 + b)`` and the day's intake variance is the spread of the
user's logged days. ``b`` is shared by all unlogged days, so a systematic difference between
logged and unlogged days is not averaged away (it cannot be learned from the data either, so
it simply widens the final uncertainty when coverage is low - the same idea as
``MISSING_DAY_REL_SD`` in the regression estimator). Likewise ``e`` widens the uncertainty in
proportion to the size of the deficit or surplus and has no effect at maintenance.

The energy-balance line is non-linear in ``T`` and ``e`` (their product), so the filter is an
*extended* Kalman filter that linearises around the current estimate each day. The water term
is an explicit AR(1) state instead of white noise because consecutive daily weigh-ins share
water retention; ignoring that makes daily weighers look far more precise than they are.

The noise level is personalised, like the regression estimator's shrunk residual variance: a
first pass measures how surprising the user's readings are relative to the assumed noise
(normalised innovations), and the scale-noise variances are rescaled before the final passes.

Prior and data estimate
-----------------------
``T`` starts at the Mifflin-St Jeor prior with the same widened uncertainty as the regression
estimator, so the filter *is* the blend of formula and data. To fill in ``data_tdee`` (and to
word the explanation) the same filter is also run with an uninformative start for ``T`` (three
passes in all: noise calibration, data-only, and with the prior). The final state of a Kalman
filter equals that of the RTS smoother at the last time point, and the coach only needs
expenditure *now*, so no smoothing pass is run.

``weight_slope_kg_per_week`` is the tissue trend the filter implies,
``(average logged intake - data estimate) * 7 / kcal_per_kg``, so the explanation's
arithmetic adds up. When intake data is insufficient it falls back to the regression slope.

All noise settings below are modelling assumptions, not measured values. Their final values
(the split of scale noise into a persistent and a day-specific part) were chosen on the
development users (seeds 1000-1499) only; see ``eval/results/coach_eval.md``.

Known weakness (found on the development users): the filter weights every day's weight change
equally, whereas a regression slope gives little weight to the first and last days of the
window. The glycogen/water drop at the start of a diet therefore biases the filter more than the
regression in the first month.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date, timedelta
from typing import NamedTuple

from .expenditure import (
    KCAL_PER_KG_REL_SD,
    LOGGING_REL_SD,
    MIN_LOGGED_DAYS,
    MISSING_DAY_REL_SD,
    NOISE_PRIOR_WEIGHT,
    ExpenditureEstimate,
    _confidence,
    _explain_formula_only,
    _explain_with_data,
    _fit_weight_slope,
    _in_window,
    _summarise_intake,
)
from .profile import Profile, prior_tdee

# Scale noise has two parts (kg sd): water retention that persists for several days (AR(1),
# day-to-day persistence WATER_PHI, i.e. an average lifetime of about 1 / (1 - 0.8) = 5 days),
# and a day-specific part (gut content, hydration on the morning) that does not carry over.
# Together about 0.57 kg, in line with the 0.6 kg the regression estimator assumes.
WATER_SD_KG = 0.45
WATER_PHI = 0.8
DAY_NOISE_SD_KG = 0.35
# Scale readings are rounded to 0.1 kg (uniform rounding error has sd 0.1 / sqrt(12)).
READING_SD_KG = 0.03
# Day-to-day random error in a logged day's total (portion estimates etc.), relative.
LOGGED_DAY_REL_SD = 0.05
# Unexplained tissue change per day (kg sd).
TISSUE_STEP_SD_KG = 0.02
# How far expenditure can drift from one day to the next (kcal/day sd). Over 28 days a random
# walk with sd 5 moves about +/-26 kcal, roughly the drop in burn from losing 2 kg.
TDEE_STEP_SD = 5.0
# Fallback day-to-day intake spread when only one day is logged, relative to its value.
DEFAULT_INTAKE_DAY_REL_SD = 0.15
# Starting uncertainty of tissue weight before the first reading (kg sd): effectively unknown.
INITIAL_TISSUE_SD_KG = 10.0
# Uninformative starting sd for T in the data-only run (kcal/day).
DIFFUSE_TDEE_SD = 5000.0
# Personal noise level: both scale-noise variances are multiplied by the user's own mean squared
# normalised innovation (~1 if the assumed noise fits), shrunk towards 1 with
# NOISE_PRIOR_WEIGHT pseudo-readings (as in the regression estimator) and kept within bounds.
NOISE_SCALE_BOUNDS = (0.25, 4.0)

_W, _T, _WATER, _E, _B = range(5)
_N = 5


def estimate_expenditure_kalman(
    profile: Profile,
    intakes: Mapping[date, float],
    weights: Mapping[date, float],
    as_of: date,
    window_days: int = 28,
    kcal_per_kg: float = 7700.0,
) -> ExpenditureEstimate:
    """Estimate TDEE as of ``as_of`` with a Kalman filter over the window (see module docs).

    Drop-in replacement for :func:`app.coach.expenditure.estimate_expenditure`. Non-positive
    values are treated as not logged.
    """
    window_start = as_of - timedelta(days=window_days - 1)
    day_intakes = _in_window(intakes, window_start, as_of)
    day_weights = _in_window(weights, window_start, as_of)

    formula_mean, formula_sd = prior_tdee(profile)
    prior_sd = math.hypot(formula_sd, LOGGING_REL_SD * formula_mean)
    intake = _summarise_intake(day_intakes, day_weights, as_of)
    avg_intake = intake.mean if intake.days else None
    slope = _fit_weight_slope(day_weights)  # also enforces the weigh-in count/span rules

    if slope is None or intake.days < MIN_LOGGED_DAYS:
        return ExpenditureEstimate(
            tdee=formula_mean,
            sd=prior_sd,
            prior_tdee=formula_mean,
            prior_sd=prior_sd,
            data_tdee=None,
            data_sd=None,
            weight_slope_kg_per_week=slope.kg_per_day * 7 if slope else None,
            avg_logged_intake=avg_intake,
            logged_days=intake.days,
            weigh_ins=len(day_weights),
            window_days=window_days,
            confidence="low",
            explanation=_explain_formula_only(formula_mean, prior_sd, intake.days, len(day_weights), window_days),
        )

    first_pass = _filter(day_intakes, day_weights, as_of, formula_mean, DIFFUSE_TDEE_SD, kcal_per_kg, 1.0)
    noise_scale = (NOISE_PRIOR_WEIGHT + first_pass.nis_sum) / (NOISE_PRIOR_WEIGHT + first_pass.nis_count)
    noise_scale = min(max(noise_scale, NOISE_SCALE_BOUNDS[0]), NOISE_SCALE_BOUNDS[1])
    tdee, sd, _, _ = _filter(day_intakes, day_weights, as_of, formula_mean, prior_sd, kcal_per_kg, noise_scale)
    data_tdee, data_sd, _, _ = _filter(
        day_intakes, day_weights, as_of, formula_mean, DIFFUSE_TDEE_SD, kcal_per_kg, noise_scale
    )
    data_weight = prior_sd**2 / (prior_sd**2 + data_sd**2)
    slope_week = (intake.mean - data_tdee) * 7.0 / kcal_per_kg

    explanation = _explain_with_data(
        slope_week=slope_week,
        intake=intake,
        data_tdee=data_tdee,
        formula_mean=formula_mean,
        data_weight=data_weight,
        tdee=tdee,
        sd=sd,
    )
    return ExpenditureEstimate(
        tdee=tdee,
        sd=sd,
        prior_tdee=formula_mean,
        prior_sd=prior_sd,
        data_tdee=data_tdee,
        data_sd=data_sd,
        weight_slope_kg_per_week=slope_week,
        avg_logged_intake=intake.mean,
        logged_days=intake.days,
        weigh_ins=len(day_weights),
        window_days=window_days,
        confidence=_confidence(sd),
        explanation=explanation,
    )


class _FilterResult(NamedTuple):
    tdee: float
    sd: float
    nis_sum: float  # sum of squared normalised innovations (each ~1 if the noise model fits)
    nis_count: int


def _filter(
    intakes: Mapping[date, float],
    weights: Mapping[date, float],
    as_of: date,
    tdee0: float,
    tdee0_sd: float,
    kcal_per_kg: float,
    noise_scale: float,
) -> _FilterResult:
    """Run the extended Kalman filter; return T's mean and sd after the as_of reading."""
    logged = list(intakes.values())
    mean_intake = sum(logged) / len(logged)
    if len(logged) > 1:
        intake_day_var = sum((v - mean_intake) ** 2 for v in logged) / (len(logged) - 1)
    else:
        intake_day_var = (DEFAULT_INTAKE_DAY_REL_SD * mean_intake) ** 2

    first_day = min(weights)
    x = [weights[first_day], tdee0, 0.0, 0.0, 0.0]
    p = [[0.0] * _N for _ in range(_N)]
    p[_W][_W] = INITIAL_TISSUE_SD_KG**2
    p[_T][_T] = tdee0_sd**2
    water_var = noise_scale * WATER_SD_KG**2
    p[_WATER][_WATER] = water_var
    p[_E][_E] = KCAL_PER_KG_REL_SD**2
    p[_B][_B] = MISSING_DAY_REL_SD**2
    water_step_var = water_var * (1.0 - WATER_PHI**2)
    reading_var = READING_SD_KG**2 + noise_scale * DAY_NOISE_SD_KG**2

    nis_sum, nis_count = 0.0, 0
    day = first_day
    while True:
        if day in weights:
            nis = _update(x, p, weights[day], reading_var)
            if day != first_day:  # the first reading only anchors the (unknown) tissue weight
                nis_sum += nis
                nis_count += 1
        if day >= as_of:
            break
        if day in intakes:
            u, du_db, intake_var = intakes[day], 0.0, (LOGGED_DAY_REL_SD * intakes[day]) ** 2
        else:
            u, du_db, intake_var = mean_intake * (1.0 + x[_B]), mean_intake, intake_day_var
        _predict(x, p, u, du_db, intake_var, kcal_per_kg, water_step_var)
        day += timedelta(days=1)
    return _FilterResult(x[_T], math.sqrt(p[_T][_T]), nis_sum, nis_count)


def _predict(
    x: list[float],
    p: list[list[float]],
    u: float,
    du_db: float,
    intake_var: float,
    kcal_per_kg: float,
    water_step_var: float,
) -> None:
    """One day of dynamics: x <- f(x), P <- F P F' + Q (in place).

    F is the identity except for the W row (energy balance, linearised) and the water
    persistence, so only the W and water rows/columns of P change.
    """
    scale = (1.0 + x[_E]) / kcal_per_kg
    f_t, f_e, f_b = -scale, (u - x[_T]) / kcal_per_kg, scale * du_db  # dW'/dT, dW'/de, dW'/db
    x[_W] += (u - x[_T]) * scale
    x[_WATER] *= WATER_PHI

    p_w, p_t, p_e, p_b = p[_W], p[_T], p[_E], p[_B]
    fp_w = [p_w[j] + f_t * p_t[j] + f_e * p_e[j] + f_b * p_b[j] for j in range(_N)]  # row W of F P
    new_ww = fp_w[_W] + f_t * fp_w[_T] + f_e * fp_w[_E] + f_b * fp_w[_B]
    new_ww += intake_var * scale**2 + TISSUE_STEP_SD_KG**2
    new_water_water = WATER_PHI**2 * p[_WATER][_WATER] + water_step_var
    new_w_water = WATER_PHI * fp_w[_WATER]
    for j in (_T, _E, _B):
        p[_W][j] = p[j][_W] = fp_w[j]
        p[_WATER][j] = p[j][_WATER] = WATER_PHI * p[_WATER][j]
    p[_W][_W] = new_ww
    p[_W][_WATER] = p[_WATER][_W] = new_w_water
    p[_WATER][_WATER] = new_water_water
    p[_T][_T] += TDEE_STEP_SD**2


def _update(x: list[float], p: list[list[float]], reading: float, reading_var: float) -> float:
    """Condition on a scale reading = W + water + noise (in place).

    Returns the squared normalised innovation, used to calibrate the personal noise level.
    """
    # H = [1, 0, 1, 0, 0], so P H' is the sum of the W and water columns.
    ph = [p[i][_W] + p[i][_WATER] for i in range(_N)]
    innovation = reading - (x[_W] + x[_WATER])
    innovation_var = ph[_W] + ph[_WATER] + reading_var
    nis = innovation**2 / innovation_var
    gain = [v / innovation_var for v in ph]
    for i in range(_N):
        x[i] += gain[i] * innovation
    for i in range(_N):
        for j in range(_N):
            p[i][j] -= gain[i] * ph[j]
    for i in range(_N):  # keep P exactly symmetric against rounding drift
        for j in range(i + 1, _N):
            avg = 0.5 * (p[i][j] + p[j][i])
            p[i][j] = p[j][i] = avg
    return nis
