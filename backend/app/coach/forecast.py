"""Probabilistic weight forecast: where the scale is likely to read if the user keeps this week's target.

Model
-----
Three uncertain quantities, each measured from the user's own data:

1. **Where the weight is now.** A least-squares line through the last ``WINDOW_DAYS`` of weigh-ins gives
   today's level and its standard error. The residual scatter (shrunk towards a typical 0.6 kg, and with the
   standard error inflated for day-to-day persistence of water weight, exactly as in
   :mod:`app.coach.expenditure`) is also the noise of a single future weigh-in.
2. **How much they will eat.** The target, plus how far their logged intake has run above or below the
   target recently (``adherence bias``), with the uncertainty of that bias and an allowance for habits
   drifting (``ADHERENCE_DRIFT_REL_SD``).
3. **How much they burn.** The coach's estimate and its standard deviation, both in logged calories, so
   under-reporting cancels out.

Burn falls as weight falls (Mifflin-St Jeor: 10 kcal per kg of body mass, times the activity factor), so the
energy gap closes over time and the projected change is exponential rather than a straight line:

    change(t) = gap * (1 - exp(-k t / 7700)) / k

where ``gap`` is planned intake minus burn today and ``k`` is kcal of burn per kg. Uncertainty in ``gap``
scales the whole curve; the 7,700 kcal/kg rule adds ``KCAL_PER_KG_REL_SD`` relative uncertainty.

A forecast for a single weigh-in ``t`` days ahead is normal with

    variance = a^2 (level_se^2 + weigh_in_noise^2) + b^2 ((gap_sd * g(t))^2 + (0.10 * change)^2)

Recalibration. As derived, the bands were too narrow on simulated development users (only 65% of later
weigh-ins fell inside the 80% band): water spikes make readings heavier-tailed than a normal curve, and the
coach's burn estimate is pulled towards the formula, so it is biased and somewhat over-confident in logged
calories. The two parts of the spread are therefore scaled, ``STATIC_SD_SCALE`` for today's level and water
noise and ``CHANGE_SD_SCALE`` for the part that grows with time, by factors chosen on development users only
(seeds 1000-1199) to minimise CRPS, a proper scoring rule. That standard post-hoc recalibration brought the
80% band to 78-81% at every horizon there; ``eval/run_insights_eval.py --set fresh`` tests it on new users.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from .expenditure import (
    MAX_AUTOCORR,
    MIN_POINTS_FOR_AUTOCORR,
    MIN_WEIGH_INS,
    MIN_WEIGH_SPAN_DAYS,
    NOISE_PRIOR_WEIGHT,
    TYPICAL_WEIGHT_NOISE_KG,
    ExpenditureEstimate,
    _lag1_autocorrelation,
)
from .profile import ACTIVITY_FACTORS, Profile, prior_tdee

WINDOW_DAYS = 28
HORIZON_WEEKS = 8
KCAL_PER_KG = 7700.0
KCAL_PER_KG_REL_SD = 0.10
# Mifflin-St Jeor resting burn rises 10 kcal/day per kg of body mass; total burn scales with activity.
BMR_KCAL_PER_KG = 10.0
# Adherence: measured over this many recent days when enough of them are logged.
ADHERENCE_DAYS = 14
MIN_ADHERENCE_DAYS = 7
# Habits drift: the next weeks' average intake may differ from the last two weeks' by this share of the target.
ADHERENCE_DRIFT_REL_SD = 0.05
# Without enough logged days to measure adherence, assume the target is hit on average, give or take this.
ADHERENCE_PRIOR_REL_SD = 0.08

# Post-hoc spread scaling, chosen on development users only (see the module docstring).
STATIC_SD_SCALE = 1.2
CHANGE_SD_SCALE = 1.5

Z_50 = 0.6745
Z_80 = 1.2816
Z_95 = 1.9600


@dataclass(frozen=True)
class LevelFit:
    """Today's weight level from a line through recent weigh-ins."""

    level_kg: float
    level_se_kg: float
    slope_kg_per_day: float
    slope_se_kg_per_day: float
    noise_sd_kg: float
    weigh_ins: int


@dataclass(frozen=True)
class ForecastPoint:
    day: date
    days_ahead: int
    mean_kg: float
    sd_kg: float

    @property
    def low80(self) -> float:
        return self.mean_kg - Z_80 * self.sd_kg

    @property
    def high80(self) -> float:
        return self.mean_kg + Z_80 * self.sd_kg


@dataclass(frozen=True)
class WeightForecast:
    as_of: date
    level: LevelFit
    target_calories: int
    adherence_bias_kcal: float
    adherence_bias_sd: float
    planned_intake: float
    burn: float
    burn_sd: float
    burn_per_kg: float
    points: list[ForecastPoint] = field(default_factory=list)
    explanation: list[str] = field(default_factory=list)

    @property
    def gap_kcal(self) -> float:
        return self.planned_intake - self.burn

    @property
    def gap_sd(self) -> float:
        return math.sqrt(self.burn_sd**2 + self.adherence_bias_sd**2)

    def predict(self, days_ahead: float) -> tuple[float, float]:
        """Mean and standard deviation (kg) of a single weigh-in ``days_ahead`` days after ``as_of``."""
        g = _exposure(days_ahead, self.burn_per_kg)
        change = self.gap_kcal * g
        static = self.level.level_se_kg**2 + self.level.noise_sd_kg**2
        growing = (self.gap_sd * g) ** 2 + (KCAL_PER_KG_REL_SD * change) ** 2
        variance = STATIC_SD_SCALE**2 * static + CHANGE_SD_SCALE**2 * growing
        return self.level.level_kg + change, math.sqrt(variance)


def fit_level(weights: Mapping[date, float], as_of: date, window_days: int = WINDOW_DAYS) -> LevelFit | None:
    """Least-squares line through weigh-ins in ``(as_of - window_days, as_of]``, evaluated at ``as_of``."""
    start = as_of - timedelta(days=window_days - 1)
    points = sorted((d, w) for d, w in weights.items() if start <= d <= as_of and w > 0)
    if len(points) < MIN_WEIGH_INS or (points[-1][0] - points[0][0]).days < MIN_WEIGH_SPAN_DAYS:
        return None
    xs = [float((d - as_of).days) for d, _ in points]
    ys = [w for _, w in points]
    n = len(xs)
    x_mean, y_mean = sum(xs) / n, sum(ys) / n
    sxx = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True)) / sxx
    residuals = [y - (y_mean + slope * (x - x_mean)) for x, y in zip(xs, ys, strict=True)]
    dof = n - 2
    sample_var = sum(e * e for e in residuals) / dof
    noise_var = (dof * sample_var + NOISE_PRIOR_WEIGHT * TYPICAL_WEIGHT_NOISE_KG**2) / (dof + NOISE_PRIOR_WEIGHT)
    r = _lag1_autocorrelation(residuals) if n >= MIN_POINTS_FOR_AUTOCORR else 0.0
    inflation = (1.0 + r) / (1.0 - min(r, MAX_AUTOCORR))
    level = y_mean + slope * (0.0 - x_mean)
    level_var = noise_var * (1.0 / n + x_mean**2 / sxx) * inflation
    return LevelFit(
        level_kg=level,
        level_se_kg=math.sqrt(level_var),
        slope_kg_per_day=slope,
        slope_se_kg_per_day=math.sqrt(noise_var / sxx * inflation),
        noise_sd_kg=math.sqrt(noise_var),
        weigh_ins=n,
    )


def adherence_bias(
    intakes: Mapping[date, float], daily_targets: Mapping[date, float], as_of: date
) -> tuple[float, float, int]:
    """How far logged intake ran from the target over recent logged days: (mean, sd of that mean, days)."""
    start = as_of - timedelta(days=ADHERENCE_DAYS - 1)
    gaps = [
        intakes[d] - daily_targets[d] for d in intakes if start <= d <= as_of and intakes[d] > 0 and d in daily_targets
    ]
    if len(gaps) < MIN_ADHERENCE_DAYS:
        return 0.0, math.inf, len(gaps)
    mean = sum(gaps) / len(gaps)
    var = sum((g - mean) ** 2 for g in gaps) / (len(gaps) - 1)
    return mean, math.sqrt(var / len(gaps)), len(gaps)


def forecast_weight(
    profile: Profile,
    estimate: ExpenditureEstimate,
    target_calories: int,
    intakes: Mapping[date, float],
    weights: Mapping[date, float],
    daily_targets: Mapping[date, float],
    as_of: date,
    weeks: int = HORIZON_WEEKS,
) -> WeightForecast | None:
    """Forecast weekly weigh-ins for ``weeks`` weeks if the user keeps ``target_calories``.

    ``estimate`` is the coach's burn estimate as of ``as_of``; ``daily_targets`` maps past days to the
    target that applied then. Returns None without enough recent weigh-ins to place today's weight.
    """
    level = fit_level(weights, as_of)
    if level is None:
        return None
    bias, bias_se, bias_days = adherence_bias(intakes, daily_targets, as_of)
    if bias_days < MIN_ADHERENCE_DAYS:
        bias, bias_sd = 0.0, ADHERENCE_PRIOR_REL_SD * target_calories
    else:
        bias_sd = math.hypot(bias_se, ADHERENCE_DRIFT_REL_SD * target_calories)
    formula_burn = prior_tdee(profile)[0]
    burn_per_kg = BMR_KCAL_PER_KG * ACTIVITY_FACTORS[profile.activity] * estimate.tdee / formula_burn
    forecast = WeightForecast(
        as_of=as_of,
        level=level,
        target_calories=target_calories,
        adherence_bias_kcal=bias,
        adherence_bias_sd=bias_sd,
        planned_intake=target_calories + bias,
        burn=estimate.tdee,
        burn_sd=estimate.sd,
        burn_per_kg=burn_per_kg,
    )
    points = []
    for week in range(1, weeks + 1):
        mean, sd = forecast.predict(7 * week)
        points.append(ForecastPoint(day=as_of + timedelta(days=7 * week), days_ahead=7 * week, mean_kg=mean, sd_kg=sd))
    return replace(forecast, points=points, explanation=_explain(forecast, points))


def _exposure(days: float, burn_per_kg: float) -> float:
    """kg of weight change per kcal/day of energy gap after ``days``, as burn adjusts to the new weight."""
    if burn_per_kg <= 0:
        return days / KCAL_PER_KG
    return (1.0 - math.exp(-burn_per_kg * days / KCAL_PER_KG)) / burn_per_kg


def _kcal(value: float) -> str:
    return f"{round(value, -1):,.0f}"


def _explain(f: WeightForecast, points: list[ForecastPoint]) -> list[str]:
    last = points[-1]
    weekly = f.gap_kcal * 7 / KCAL_PER_KG
    if abs(weekly) < 0.05:
        direction = "stay about where it is"
    else:
        direction = f"{'fall' if weekly < 0 else 'rise'} about {abs(weekly):.2f} kg a week at first"
    intake = f"your target of {_kcal(f.target_calories)} kcal"
    if abs(f.adherence_bias_kcal) >= 50:
        side = "over" if f.adherence_bias_kcal > 0 else "under"
        intake += f" (you've logged about {_kcal(abs(f.adherence_bias_kcal))} kcal {side} it lately)"
    lines = [
        (
            f"If you keep eating around {intake} and burn about {_kcal(f.burn)} kcal a day, your weight should "
            f"{direction}."
        ),
        (
            f"In {len(points)} weeks the scale will most likely read about {last.mean_kg:.1f} kg; 8 in 10 weigh-ins "
            f"on that day should land between {last.low80:.1f} and {last.high80:.1f} kg."
        ),
        (
            f"The range covers three things we can't know exactly: how much you'll really eat, your burn "
            f"(±{_kcal(f.burn_sd)} kcal), and day-to-day water swings of about ±{f.level.noise_sd_kg:.1f} kg."
        ),
    ]
    return lines
