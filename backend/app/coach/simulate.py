"""Synthetic users for evaluating the coach and for seeding a demo account.

The simulator is deliberately *not* built on the estimator's assumptions, otherwise an
evaluation would just confirm itself. Hidden "true" physiology differs from what the
coach assumes in these ways (all ranges are modelling assumptions, not measured data):

* **Energy density of weight change** is sampled per user from 6,000-8,500 kcal/kg
  (the coach assumes 7,700).
* **Resting expenditure** deviates from Mifflin-St Jeor by a per-user multiplier
  (sd 7%), and the **true activity factor** differs from the self-reported bucket
  (log-normal, sd ~10%, on average ~3% lower because people tend to overrate activity).
* **Expenditure tracks body mass**: recomputed every day from the current tissue mass,
  with modest **adaptive thermogenesis** in a deficit (up to 5% lower burn, growing with
  the fraction of weight lost).
* **Scale noise**: AR(1) water fluctuation (sd 0.3-0.9 kg, persistence 0.4-0.85) plus
  occasional spikes (salty meals etc.) that decay over days, and a glycogen/water shift of
  up to 1.2 kg in the first week or two of a deficit (or surplus).
* **Logging behaviour**: per-user under-reporting of 0-30%, 0-40% of days not logged
  (missing at random), small day-level reporting noise.
* **Weigh-in habits**: daily (skipping ~10% of days), three times a week, or weekly.
* **Adherence**: the user aims for the target in *logged* calories with a small
  persistent offset and day-to-day noise, so actual intake = logged / (1 - bias).

The loop is closed: each week the policy sets a target from logged data only, then the
simulated user eats around it. All randomness comes from string-seeded generators with a
fixed number of draws per day, so results are reproducible and every policy sees the same
noise for a given user (a paired comparison).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from types import MappingProxyType
from typing import Literal

from .policies import Policy, PolicyContext, adaptive_policy
from .profile import ACTIVITY_FACTORS, Profile, bmr_mifflin_st_jeor
from .targets import Goal, WeeklyTarget

WeighSchedule = Literal["daily", "3x_week", "weekly"]

DEFAULT_START = date(2026, 1, 5)
MAX_ADAPTATION = 0.05
SPIKE_PROBABILITY = 0.04
SPIKE_KG = (0.4, 1.2)
GLYCOGEN_TIME_CONSTANT_DAYS = 4.0
REPORT_NOISE_SD = 0.04
DAILY_WEIGH_SKIP = 0.10
ACTIVITY_LEVELS = ("sedentary", "light", "moderate", "active", "very_active")
ACTIVITY_WEIGHTS = (0.30, 0.30, 0.25, 0.10, 0.05)


@dataclass(frozen=True)
class Physiology:
    """Hidden truth about a simulated user; the coach never sees this."""

    bmr_multiplier: float
    activity_factor: float
    kcal_per_kg: float
    adaptation_coef: float
    glycogen_shift_kg: float
    water_sd_kg: float
    water_phi: float
    under_report: float
    missing_log_rate: float
    adherence_offset: float
    adherence_sd: float
    weigh_schedule: WeighSchedule


@dataclass(frozen=True)
class SimUser:
    """What the user tells the app (profile, goal) plus their hidden physiology."""

    profile: Profile
    goal: Goal
    truth: Physiology


@dataclass
class SimResult:
    """Everything one simulated run produced. Daily lists are indexed by day number."""

    user: SimUser
    start: date
    logged_intakes: dict[date, float]
    weigh_ins: dict[date, float]
    targets: list[WeeklyTarget]
    true_tdee: list[float]
    actual_intake: list[float]
    tissue_kg: list[float]

    def effective_tdee(self, first_day: int, last_day: int) -> float:
        """Mean true TDEE over days [first_day, last_day] in *logged* units."""
        window = self.true_tdee[first_day : last_day + 1]
        return sum(window) / len(window) * (1.0 - self.user.truth.under_report)

    def perfect_data_tdee(self, first_day: int, last_day: int) -> float:
        """What a log-based estimate converges to with noise-free data over the days.

        ``logged intake - weight change in kcal`` equals ``TDEE - bias * actual intake``:
        the weight change is in true calories while intake is in logged ones. This differs
        from :meth:`effective_tdee` by ``bias * (TDEE - intake)``, which cancels when the
        coach subtracts the goal deficit (also in true calories), so targets stay right.
        """
        days = last_day - first_day + 1
        mean_tdee = sum(self.true_tdee[first_day : last_day + 1]) / days
        mean_intake = sum(self.actual_intake[first_day : last_day + 1]) / days
        return mean_tdee - self.user.truth.under_report * mean_intake


def sample_user(seed: int) -> SimUser:
    """Draw a plausible adult with a goal and hidden physiology (deterministic per seed)."""
    rng = random.Random(f"coach-sim-user:{seed}")
    sex = rng.choice(("male", "female"))
    height = rng.gauss(176.0, 7.0) if sex == "male" else rng.gauss(163.0, 6.5)
    weight = round(rng.uniform(21.0, 35.0) * (height / 100.0) ** 2, 1)
    activity = rng.choices(ACTIVITY_LEVELS, weights=ACTIVITY_WEIGHTS)[0]
    profile = Profile(
        sex=sex,
        age=rng.randint(20, 65),
        height_cm=round(height, 1),
        weight_kg=weight,
        activity=activity,
    )
    truth = Physiology(
        bmr_multiplier=_clip(rng.gauss(1.0, 0.07), 0.85, 1.15),
        activity_factor=_clip(ACTIVITY_FACTORS[activity] * rng.lognormvariate(-0.03, 0.10), 1.15, 2.2),
        kcal_per_kg=rng.uniform(6000.0, 8500.0),
        adaptation_coef=rng.uniform(0.0, 1.0),
        glycogen_shift_kg=rng.uniform(0.0, 1.2),
        water_sd_kg=rng.uniform(0.3, 0.9),
        water_phi=rng.uniform(0.4, 0.85),
        under_report=rng.uniform(0.0, 0.30),
        missing_log_rate=rng.uniform(0.0, 0.40),
        adherence_offset=rng.gauss(0.0, 0.03),
        adherence_sd=rng.uniform(0.05, 0.15),
        weigh_schedule=rng.choice(("daily", "3x_week", "weekly")),
    )
    return SimUser(profile=profile, goal=_sample_goal(rng, weight), truth=truth)


def simulate_user(
    seed: int,
    weeks: int,
    policy: Policy,
    start: date = DEFAULT_START,
    user: SimUser | None = None,
    burn_change: tuple[int, float] | None = None,
) -> SimResult:
    """Run one closed-loop simulation of ``weeks`` weeks starting on ``start``.

    ``burn_change=(day, factor)`` multiplies true expenditure by ``factor`` from that day on (a new desk job,
    an injury, more training). It draws no random numbers, so every other part of the run is unchanged; the
    rate-change check is evaluated against it.
    """
    user = user or sample_user(seed)
    truth, profile = user.truth, user.profile
    rng = random.Random(f"coach-sim-days:{seed}")
    glycogen_sign = {"lose": -1.0, "maintain": 0.0, "gain": 1.0}[user.goal.kind]
    innovation_sd = truth.water_sd_kg * math.sqrt(1.0 - truth.water_phi**2)

    logged: dict[date, float] = {}
    weighs: dict[date, float] = {}
    targets: list[WeeklyTarget] = []
    true_tdee: list[float] = []
    actual_intake: list[float] = []
    tissue = [profile.weight_kg]
    water = rng.gauss(0.0, truth.water_sd_kg)

    for t in range(weeks * 7):
        today = start + timedelta(days=t)
        if t % 7 == 0:
            ctx = PolicyContext(
                week=t // 7,
                today=today,
                profile=profile,
                goal=user.goal,
                intakes=MappingProxyType(dict(logged)),
                weights=MappingProxyType(dict(weighs)),
                previous=targets[-1] if targets else None,
            )
            targets.append(policy(ctx))
        draws = _DailyDraws.sample(rng)

        spike = draws.spike_kg if draws.spike_u < SPIKE_PROBABILITY else 0.0
        water = truth.water_phi * water + innovation_sd * draws.water_z + spike
        glycogen = glycogen_sign * truth.glycogen_shift_kg * (1.0 - math.exp(-t / GLYCOGEN_TIME_CONSTANT_DAYS))
        if _weighs_today(truth.weigh_schedule, t, draws.skip_u):
            weighs[today] = round(tissue[-1] + water + glycogen, 1)

        aimed_logged = targets[-1].calories * (1.0 + truth.adherence_offset + truth.adherence_sd * draws.adherence_z)
        actual = aimed_logged / (1.0 - truth.under_report)
        if draws.missing_u >= truth.missing_log_rate:
            logged[today] = round(aimed_logged * (1.0 + REPORT_NOISE_SD * draws.report_z))

        tdee = _true_tdee(profile, truth, tissue[-1])
        if burn_change is not None and t >= burn_change[0]:
            tdee *= burn_change[1]
        true_tdee.append(tdee)
        actual_intake.append(actual)
        tissue.append(tissue[-1] + (actual - tdee) / truth.kcal_per_kg)

    return SimResult(
        user=user,
        start=start,
        logged_intakes=logged,
        weigh_ins=weighs,
        targets=targets,
        true_tdee=true_tdee,
        actual_intake=actual_intake,
        tissue_kg=tissue,
    )


def demo_history(seed: int = 7, weeks: int = 8, start: date | None = None) -> dict:
    """Realistic logged history for a demo account, coached by the adaptive policy.

    The demo user is a sampled user nudged towards a typical engaged app user (losing
    ~0.5 kg/week, daily weigh-ins, ~88% of days logged, 15% under-logging). Values are
    deterministic for a seed; by default dates end yesterday, so only the dates move.

    Returns ``{"profile", "goal", "intakes", "weights", "weekly_calories"}`` where intakes
    (kcal) and weights (kg) are ``{date: value}`` and profile is as at the first day.
    """
    if start is None:
        start = date.today() - timedelta(days=weeks * 7)
    base = sample_user(seed)
    user = replace(
        base,
        goal=Goal("lose", round(min(0.5, 0.008 * base.profile.weight_kg), 2)),
        truth=replace(base.truth, weigh_schedule="daily", missing_log_rate=0.12, under_report=0.15),
    )
    result = simulate_user(seed, weeks, adaptive_policy, start=start, user=user)
    return {
        "profile": user.profile,
        "goal": user.goal,
        "intakes": result.logged_intakes,
        "weights": result.weigh_ins,
        "weekly_calories": [t.calories for t in result.targets],
    }


@dataclass(frozen=True)
class _DailyDraws:
    """A fixed set of random draws per day keeps runs aligned across policies."""

    water_z: float
    spike_u: float
    spike_kg: float
    skip_u: float
    adherence_z: float
    report_z: float
    missing_u: float

    @classmethod
    def sample(cls, rng: random.Random) -> _DailyDraws:
        return cls(
            water_z=rng.gauss(0.0, 1.0),
            spike_u=rng.random(),
            spike_kg=rng.uniform(*SPIKE_KG),
            skip_u=rng.random(),
            adherence_z=rng.gauss(0.0, 1.0),
            report_z=rng.gauss(0.0, 1.0),
            missing_u=rng.random(),
        )


def _sample_goal(rng: random.Random, weight_kg: float) -> Goal:
    """Goals stay inside the coach's rate caps so every policy is judged on the same ask."""
    kind = rng.choices(("lose", "maintain", "gain"), weights=(0.6, 0.2, 0.2))[0]
    if kind == "lose":
        return Goal("lose", round(min(rng.uniform(0.25, 0.75), 0.008 * weight_kg), 2))
    if kind == "gain":
        return Goal("gain", round(min(rng.uniform(0.10, 0.30), 0.004 * weight_kg), 2))
    return Goal("maintain", 0.0)


def _true_tdee(profile: Profile, truth: Physiology, tissue_kg: float) -> float:
    """Hidden daily expenditure at the current tissue mass, with adaptive thermogenesis."""
    bmr = bmr_mifflin_st_jeor(replace(profile, weight_kg=tissue_kg)) * truth.bmr_multiplier
    fraction_lost = max(0.0, (profile.weight_kg - tissue_kg) / profile.weight_kg)
    adaptation = min(MAX_ADAPTATION, truth.adaptation_coef * fraction_lost)
    return bmr * truth.activity_factor * (1.0 - adaptation)


def _weighs_today(schedule: WeighSchedule, day: int, skip_u: float) -> bool:
    if schedule == "daily":
        return skip_u >= DAILY_WEIGH_SKIP
    if schedule == "3x_week":
        return day % 7 in (0, 2, 4)
    return day % 7 == 0


def _clip(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)
