"""Estimate a user's real daily energy expenditure (TDEE) from their own logs.

Idea
----
Energy balance says that, over a few weeks,

    average intake - expenditure  =  rate of weight change x energy per kg of tissue

so if we know what someone ate and how fast their weight moved, we can solve for what
they burned. We combine that *data estimate* with the formula estimate from
:func:`app.coach.profile.prior_tdee`, weighting each by how precise it is.

Units of logging
----------------
The intake we see is what the user *logs*. If someone systematically under-logs by 20%,
the data estimate comes out ~20% low as well - but that is exactly what we want: the
resulting calorie target is in the same "units" as their logging, so "log 1,800 kcal"
still produces the intended deficit. For the same reason, the formula prior is widened
by ``LOGGING_REL_SD`` before blending: the formula predicts true burn, which can differ
from logged-units burn by an unknown logging bias.

Method (all steps deliberately simple enough to explain to a user)
------------------------------------------------------------------
1. Keep data in the window ``(as_of - window_days, as_of]``.
2. Weight change rate: ordinary least-squares slope of raw weigh-ins against day number.
   A regression slope uses every reading and does not lag like a moving average. Needs at
   least ``MIN_WEIGH_INS`` weigh-ins spanning ``MIN_WEIGH_SPAN_DAYS`` days.
   Its standard error is made honest in two ways (deviations from a textbook OLS SE):

   * *Shrunk residual variance.* With 4-6 weigh-ins the sample scatter is itself very
     uncertain and can be spuriously tiny. We blend it with a typical day-to-day
     fluctuation of ``TYPICAL_WEIGHT_NOISE_KG`` worth ``NOISE_PRIOR_WEIGHT`` pseudo-points
     (a conjugate prior on the variance), so few weigh-ins never look precise by luck.
   * *Autocorrelation.* Water retention lasts several days, so consecutive daily readings
     are not independent and plain OLS overstates precision. With enough readings we
     estimate the lag-1 correlation ``r`` of residuals, apply the usual small-sample bias
     correction (short series understate it by roughly ``(1 + 4r) / n``), and inflate the
     SE by ``sqrt((1 + r) / (1 - r))`` (the AR(1) effective-sample-size correction).

3. Intake: mean over *logged* days only (unlogged days are missing, not zero). Needs at
   least ``MIN_LOGGED_DAYS`` days. Uncertainty = standard error of the mean, plus a term
   for the risk that unlogged days differ from logged ones: if a fraction ``1 - c`` of
   days is unlogged and those days could differ by ``MISSING_DAY_REL_SD`` of intake, the
   true window average could shift by ``(1 - c) * MISSING_DAY_REL_SD * mean``.
4. ``data_tdee = avg_intake - slope_kg_per_day * kcal_per_kg``.
   ``kcal_per_kg = 7700`` is the classic "3,500 kcal per pound" rule of thumb and only an
   approximation: Kevin Hall's dynamic energy-balance research shows the energy content of
   weight change depends on body composition and how far into a diet someone is (early
   losses include glycogen and water). We add ``KCAL_PER_KG_REL_SD`` relative uncertainty
   on the energy-balance term to reflect this.
5. Final estimate: precision-weighted average of prior and data estimate (each weighted
   by 1/variance). Without a data estimate we return the prior with ``low`` confidence.
6. Confidence from the final standard deviation, see ``HIGH_CONFIDENCE_SD`` and
   ``MEDIUM_CONFIDENCE_SD``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal

from .profile import Profile, prior_tdee

Confidence = Literal["low", "medium", "high"]

MIN_WEIGH_INS = 4
MIN_WEIGH_SPAN_DAYS = 10
MIN_LOGGED_DAYS = 7

# Assumed typical day-to-day scale fluctuation (kg, standard deviation) and how many
# weigh-ins' worth of evidence that assumption counts for. We assume fluctuations of
# 0.3-0.9 kg are common and take the middle of that range.
TYPICAL_WEIGHT_NOISE_KG = 0.6
NOISE_PRIOR_WEIGHT = 4.0
# Minimum weigh-ins before we trust an estimate of their autocorrelation, and its cap.
MIN_POINTS_FOR_AUTOCORR = 10
MAX_AUTOCORR = 0.9

# How much unlogged days might differ from logged ones, relative to average intake.
MISSING_DAY_REL_SD = 0.10
# Relative uncertainty of the kcal-per-kg conversion.
KCAL_PER_KG_REL_SD = 0.10
# Extra relative uncertainty on the formula when comparing it to *logged* intake. Self-reported
# food intake is widely found to under-count, sometimes by a quarter or more, so the gap
# between "true burn" and "burn in logged units" is large and unknown per user.
LOGGING_REL_SD = 0.15

# Confidence bands on the final standard deviation (kcal/day). 125 kcal/day corresponds to
# about 0.11 kg/week of weight-rate error (125 * 7 / 7700) - roughly the precision a user
# notices; 250 kcal/day is about 0.23 kg/week.
HIGH_CONFIDENCE_SD = 125.0
MEDIUM_CONFIDENCE_SD = 250.0

# Below this |rate| (kg/week) we describe weight as steady rather than rising or falling.
STEADY_RATE_KG_PER_WEEK = 0.05


@dataclass
class ExpenditureEstimate:
    """Result of :func:`estimate_expenditure`. Energies are kcal/day.

    ``prior_sd`` is the formula uncertainty actually used in the blend (already widened by
    ``LOGGING_REL_SD``). ``weight_slope_kg_per_week`` is reported whenever the weigh-in
    requirement is met, even if intake data is insufficient.
    """

    tdee: float
    sd: float
    prior_tdee: float
    prior_sd: float
    data_tdee: float | None
    data_sd: float | None
    weight_slope_kg_per_week: float | None
    avg_logged_intake: float | None
    logged_days: int
    weigh_ins: int
    window_days: int
    confidence: Confidence
    explanation: list[str]


@dataclass(frozen=True)
class _SlopeFit:
    kg_per_day: float
    se_kg_per_day: float


@dataclass(frozen=True)
class _IntakeSummary:
    mean: float
    sd_of_mean: float
    days: int
    coverage: float


def estimate_expenditure(
    profile: Profile,
    intakes: Mapping[date, float],
    weights: Mapping[date, float],
    as_of: date,
    window_days: int = 28,
    kcal_per_kg: float = 7700.0,
) -> ExpenditureEstimate:
    """Estimate TDEE as of ``as_of`` from logged intakes and weigh-ins (see module docs).

    Non-positive values are treated as not logged.
    """
    window_start = as_of - timedelta(days=window_days - 1)
    day_intakes = _in_window(intakes, window_start, as_of)
    day_weights = _in_window(weights, window_start, as_of)

    formula_mean, formula_sd = prior_tdee(profile)
    prior_sd = math.hypot(formula_sd, LOGGING_REL_SD * formula_mean)

    slope = _fit_weight_slope(day_weights)
    intake = _summarise_intake(day_intakes, day_weights, as_of)
    avg_intake = intake.mean if intake.days else None
    slope_week = slope.kg_per_day * 7 if slope else None

    if slope is None or intake.days < MIN_LOGGED_DAYS:
        explanation = _explain_formula_only(formula_mean, prior_sd, intake.days, len(day_weights), window_days)
        return ExpenditureEstimate(
            tdee=formula_mean,
            sd=prior_sd,
            prior_tdee=formula_mean,
            prior_sd=prior_sd,
            data_tdee=None,
            data_sd=None,
            weight_slope_kg_per_week=slope_week,
            avg_logged_intake=avg_intake,
            logged_days=intake.days,
            weigh_ins=len(day_weights),
            window_days=window_days,
            confidence="low",
            explanation=explanation,
        )

    balance_kcal = slope.kg_per_day * kcal_per_kg
    data_tdee = intake.mean - balance_kcal
    data_sd = math.sqrt(
        (slope.se_kg_per_day * kcal_per_kg) ** 2
        + intake.sd_of_mean**2
        + ((1.0 - intake.coverage) * MISSING_DAY_REL_SD * intake.mean) ** 2
        + (KCAL_PER_KG_REL_SD * balance_kcal) ** 2
    )

    prior_var, data_var = prior_sd**2, data_sd**2
    data_weight = prior_var / (prior_var + data_var)
    tdee = formula_mean + data_weight * (data_tdee - formula_mean)
    sd = math.sqrt(prior_var * data_var / (prior_var + data_var))

    explanation = _explain_with_data(
        slope_week=slope.kg_per_day * 7,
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
        weight_slope_kg_per_week=slope.kg_per_day * 7,
        avg_logged_intake=intake.mean,
        logged_days=intake.days,
        weigh_ins=len(day_weights),
        window_days=window_days,
        confidence=_confidence(sd),
        explanation=explanation,
    )


def _in_window(values: Mapping[date, float], start: date, end: date) -> dict[date, float]:
    return {d: v for d, v in values.items() if start <= d <= end and v > 0}


def _fit_weight_slope(weights: Mapping[date, float]) -> _SlopeFit | None:
    """OLS slope of weight vs day with an honest standard error, or None if too little data."""
    if len(weights) < MIN_WEIGH_INS:
        return None
    days = sorted(weights)
    if (days[-1] - days[0]).days < MIN_WEIGH_SPAN_DAYS:
        return None

    xs = [float((d - days[0]).days) for d in days]
    ys = [weights[d] for d in days]
    n = len(xs)
    x_mean, y_mean = sum(xs) / n, sum(ys) / n
    sxx = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True)) / sxx
    residuals = [y - (y_mean + slope * (x - x_mean)) for x, y in zip(xs, ys, strict=True)]

    dof = n - 2
    sample_var = sum(e * e for e in residuals) / dof
    shrunk_var = (dof * sample_var + NOISE_PRIOR_WEIGHT * TYPICAL_WEIGHT_NOISE_KG**2) / (dof + NOISE_PRIOR_WEIGHT)
    r = _lag1_autocorrelation(residuals) if n >= MIN_POINTS_FOR_AUTOCORR else 0.0
    inflation = math.sqrt((1.0 + r) / (1.0 - r))
    return _SlopeFit(kg_per_day=slope, se_kg_per_day=math.sqrt(shrunk_var / sxx) * inflation)


def _lag1_autocorrelation(residuals: list[float]) -> float:
    """Bias-corrected lag-1 autocorrelation of consecutive residuals in [0, MAX_AUTOCORR]."""
    denom = sum(e * e for e in residuals)
    if denom == 0.0:
        return 0.0
    raw = sum(a * b for a, b in zip(residuals, residuals[1:], strict=False)) / denom
    corrected = raw + (1.0 + 4.0 * raw) / len(residuals)
    return min(max(corrected, 0.0), MAX_AUTOCORR)


def _summarise_intake(intakes: Mapping[date, float], weights: Mapping[date, float], as_of: date) -> _IntakeSummary:
    """Mean logged intake, its uncertainty, and the share of tracked days that were logged.

    Coverage is measured from the user's first data point in the window, so a brand-new
    user with 10 of 10 days logged counts as fully covered.
    """
    n = len(intakes)
    if n == 0:
        return _IntakeSummary(mean=0.0, sd_of_mean=0.0, days=0, coverage=0.0)
    first_day = min(list(intakes) + list(weights))
    tracked_days = (as_of - first_day).days + 1
    values = list(intakes.values())
    mean = sum(values) / n
    sd_of_mean = 0.0
    if n > 1:
        variance = sum((v - mean) ** 2 for v in values) / (n - 1)
        sd_of_mean = math.sqrt(variance / n)
    return _IntakeSummary(mean=mean, sd_of_mean=sd_of_mean, days=n, coverage=n / tracked_days)


def _confidence(sd: float) -> Confidence:
    if sd <= HIGH_CONFIDENCE_SD:
        return "high"
    if sd <= MEDIUM_CONFIDENCE_SD:
        return "medium"
    return "low"


def _kcal(value: float) -> str:
    """Format energy for people: nearest 10 kcal with a thousands separator."""
    return f"{round(value, -1):,.0f}"


def _describe_rate(kg_per_week: float) -> str:
    if abs(kg_per_week) < STEADY_RATE_KG_PER_WEEK:
        return "held roughly steady"
    verb = "fell" if kg_per_week < 0 else "rose"
    return f"{verb} {abs(kg_per_week):.2f} kg/week"


def _explain_formula_only(
    formula_mean: float, prior_sd: float, logged_days: int, weigh_ins: int, window_days: int
) -> list[str]:
    return [
        (
            "There isn't enough recent data to measure your burn yet: we need at least "
            f"{MIN_LOGGED_DAYS} days of food logs and {MIN_WEIGH_INS} weigh-ins spread over "
            f"{MIN_WEIGH_SPAN_DAYS}+ days within the last {window_days} days "
            f"(you have {logged_days} logged days and {weigh_ins} weigh-ins)."
        ),
        (
            "For now we use the standard formula for your age, height, weight and activity "
            f"level: about {_kcal(formula_mean)} kcal/day, which could be off by "
            f"{_kcal(prior_sd)} kcal or more for any one person."
        ),
    ]


def _explain_with_data(
    *,
    slope_week: float,
    intake: _IntakeSummary,
    data_tdee: float,
    formula_mean: float,
    data_weight: float,
    tdee: float,
    sd: float,
) -> list[str]:
    lines = [
        (
            f"Your weight trend {_describe_rate(slope_week)} while you averaged "
            f"{_kcal(intake.mean)} kcal on {intake.days} logged days, which implies you "
            f"burn about {_kcal(data_tdee)} kcal/day."
        )
    ]
    if data_weight >= 0.7:
        lines.append(
            f"The standard formula for your profile predicts about {_kcal(formula_mean)} "
            "kcal/day, but your logs and weigh-ins are consistent enough that we rely "
            "mostly on them."
        )
    elif data_weight >= 0.3:
        lines.append(
            f"The standard formula for your profile predicts about {_kcal(formula_mean)} kcal/day, so we blend the two."
        )
    else:
        lines.append(
            "Your data is still thin or noisy, so the estimate leans mostly on the standard "
            f"formula for your profile (about {_kcal(formula_mean)} kcal/day)."
        )
    lines.append(f"Best estimate: about {_kcal(tdee)} kcal/day, give or take {_kcal(sd)}.")
    if intake.coverage < 0.7:
        lines.append(
            f"You logged food on {intake.coverage:.0%} of days; logging more days will make this estimate sharper."
        )
    elif data_weight >= 0.3 and data_tdee < 0.9 * formula_mean:
        lines.append(
            "Your logs point to a lower burn than the formula. That can simply mean some food "
            "goes unlogged - that's fine, because your targets are set in the same terms as "
            "your logging."
        )
    return lines


KCAL_PER_STEP = 0.04
KCAL_PER_CARDIO_MIN = 6.0
ACTIVITY_SHRINKAGE = 0.75
MAX_ACTIVITY_SHIFT_KCAL = 350.0


def estimate_expenditure_with_activity(
    profile: Profile,
    intakes: Mapping[date, float],
    weights: Mapping[date, float],
    steps_by_day: Mapping[date, int],
    cardio_by_day: Mapping[date, int],
    *,
    as_of: date | None = None,
    window_days: int = 28,
) -> ExpenditureEstimate:
    """Activity-aware TDEE: uses recent 7-day vs prior 21-day step/cardio deltas as an exogenous
    covariate so TDEE adapts in days when activity shifts, without double-counting steady activity.
    """
    base = estimate_expenditure(profile, intakes, weights, as_of=as_of, window_days=window_days)
    end = as_of or max(list(intakes) + list(weights), default=date.today())
    recent_start = end - timedelta(days=6)
    prior_start = end - timedelta(days=window_days - 1)

    recent_steps = [v for d, v in steps_by_day.items() if recent_start <= d <= end]
    prior_steps = [v for d, v in steps_by_day.items() if prior_start <= d < recent_start]
    step_delta = 0.0
    if len(recent_steps) >= 5 and len(prior_steps) >= 5:
        step_delta = (sum(recent_steps) / len(recent_steps) - sum(prior_steps) / len(prior_steps)) * KCAL_PER_STEP

    recent_cardio = sum(v for d, v in cardio_by_day.items() if recent_start <= d <= end) / 7.0
    prior_cardio = sum(v for d, v in cardio_by_day.items() if prior_start <= d < recent_start) / max(1, window_days - 7)
    cardio_delta = (recent_cardio - prior_cardio) * KCAL_PER_CARDIO_MIN

    raw_shift = ACTIVITY_SHRINKAGE * (step_delta + cardio_delta)
    shift = max(-MAX_ACTIVITY_SHIFT_KCAL, min(MAX_ACTIVITY_SHIFT_KCAL, raw_shift))
    if abs(shift) < 15.0:
        return base

    return replace(
        base,
        tdee=base.tdee + shift,
        explanation=[
            *base.explanation,
            f"Recent activity shifted by about {shift:+.0f} kcal/day relative to your prior baseline.",
        ],
    )
