"""Simulated people with a hidden fat/lean split, for evaluating the body model and roadmap.

Protocol: eval/ROADMAP_PROTOCOL.md. Built on app/coach/simulate.py (same profiles, expenditure, scale noise, logging
and weigh-in habits). Added hidden truth that the v3 model does **not** share: its own Forbes constant, energy per kg
of fat and lean tissue, training effect, lean-gain cap, training habit, starting body fat (drawn around the
Deurenberg estimate), and whether the person measures waist and neck.

The loop is closed: each week a policy sets calories from what was logged; the person eats around it (with the
existing adherence and under-reporting model), trains some share of the program, and their true fat and lean mass
move with the hidden physiology. Randomness is string-seeded with a fixed number of draws per day, so every method
sees the same people and the same noise (a paired comparison).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from types import MappingProxyType

from .body import LEAN_CAP_KG_PER_MONTH, deurenberg_body_fat, partition
from .simulate import (
    DAILY_WEIGH_SKIP,
    DEFAULT_START,
    GLYCOGEN_TIME_CONSTANT_DAYS,
    REPORT_NOISE_SD,
    SPIKE_PROBABILITY,
    Physiology,
    SimUser,
    _DailyDraws,
    _true_tdee,
    sample_user,
)
from .targets import WeeklyTarget

LOOK_SHARES = (("muscular", 0.30), ("fit", 0.25), ("slim", 0.30), ("strong", 0.05), ("healthy", 0.10))
EXPERIENCE_SHARES = (("beginner", 0.50), ("intermediate", 0.35), ("advanced", 0.15))
NAVY_NOISE_SD = 0.035


@dataclass(frozen=True)
class BodyTruth:
    """Hidden body-composition truth for one simulated person."""

    forbes_c: float
    rho_fat: float
    rho_lean: float
    theta: float
    cap_multiplier: float
    training_share: float
    start_body_fat: float
    measures: bool


@dataclass(frozen=True)
class BodySimUser:
    base: SimUser
    look: str
    experience: str
    body: BodyTruth

    @property
    def profile(self):
        return self.base.profile

    @property
    def truth(self) -> Physiology:
        return self.base.truth


@dataclass(frozen=True)
class RoadmapContext:
    """What a policy may see at the start of a week: only logged data, never the hidden truth."""

    week: int
    today: date
    start: date
    weeks_total: int
    user_profile: object  # Profile at sign-up
    look: str
    experience: str
    intakes: Mapping[date, float]
    weights: Mapping[date, float]
    body_fat_readings: Mapping[date, float]
    training: Mapping[date, float]
    previous: WeeklyTarget | None

    @property
    def weeks_left(self) -> int:
        return self.weeks_total - self.week


RoadmapPolicy = Callable[[RoadmapContext], WeeklyTarget]


@dataclass(frozen=True)
class BodySimResult:
    user: BodySimUser
    start: date
    targets: list[WeeklyTarget]
    fat: list[float]  # true fat mass at the start of each day, plus the final day
    lean: list[float]
    weigh_ins: dict[date, float]
    intakes: dict[date, float]
    body_fat_readings: dict[date, float]
    training: dict[date, float]

    def true_body_fat(self, day: int) -> float:
        return self.fat[day] / (self.fat[day] + self.lean[day])


def sample_body_user(seed: int, forbes_c: float | None = None, theta: float | None = None) -> BodySimUser:
    """A person with a look and hidden body truth (deterministic per seed; overrides are for sensitivity runs)."""
    base = sample_user(seed)
    rng = random.Random(f"roadmap-sim-user:{seed}")
    look = rng.choices([k for k, _ in LOOK_SHARES], weights=[w for _, w in LOOK_SHARES])[0]
    experience = rng.choices([k for k, _ in EXPERIENCE_SHARES], weights=[w for _, w in EXPERIENCE_SHARES])[0]
    p = base.profile
    estimate = deurenberg_body_fat(p.sex, p.age, p.height_cm, p.weight_kg)
    body = BodyTruth(
        forbes_c=rng.uniform(7.0, 14.0),
        rho_fat=rng.uniform(9000.0, 9800.0),
        rho_lean=rng.uniform(1600.0, 2000.0),
        theta=rng.uniform(0.0, 1.0),
        cap_multiplier=rng.uniform(0.6, 1.4),
        training_share=rng.uniform(0.4, 1.0),
        start_body_fat=min(max(estimate + rng.gauss(0.0, 0.05), 0.06), 0.50),
        measures=rng.random() < 0.5,
    )
    if forbes_c is not None:
        body = replace(body, forbes_c=forbes_c)
    if theta is not None:
        body = replace(body, theta=theta)
    return BodySimUser(base=base, look=look, experience=experience, body=body)


def simulate_body_user(
    seed: int,
    weeks: int,
    policy: RoadmapPolicy,
    start: date = DEFAULT_START,
    user: BodySimUser | None = None,
) -> BodySimResult:
    user = user or sample_body_user(seed)
    truth, profile, body = user.truth, user.profile, user.body
    rng = random.Random(f"roadmap-sim-days:{seed}")
    innovation_sd = truth.water_sd_kg * math.sqrt(1.0 - truth.water_phi**2)
    cap = LEAN_CAP_KG_PER_MONTH[user.experience] / 30.4 * body.cap_multiplier

    fat = [body.start_body_fat * profile.weight_kg]
    lean = [profile.weight_kg - fat[0]]
    logged: dict[date, float] = {}
    weighs: dict[date, float] = {}
    readings: dict[date, float] = {}
    training_log: dict[date, float] = {}
    targets: list[WeeklyTarget] = []
    water = rng.gauss(0.0, truth.water_sd_kg)
    glycogen = 0.0

    for t in range(weeks * 7):
        today = start + timedelta(days=t)
        if t % 7 == 0:
            ctx = RoadmapContext(
                week=t // 7,
                today=today,
                start=start,
                weeks_total=weeks,
                user_profile=profile,
                look=user.look,
                experience=user.experience,
                intakes=MappingProxyType(dict(logged)),
                weights=MappingProxyType(dict(weighs)),
                body_fat_readings=MappingProxyType(dict(readings)),
                training=MappingProxyType(dict(training_log)),
                previous=targets[-1] if targets else None,
            )
            targets.append(policy(ctx))
        draws = _DailyDraws.sample(rng)
        train_z = rng.gauss(0.0, 1.0)
        tape_z = rng.gauss(0.0, 1.0)

        weight = fat[-1] + lean[-1]
        direction = (
            math.copysign(1.0, targets[-1].applied_rate_kg_per_week) if targets[-1].applied_rate_kg_per_week else 0.0
        )
        glycogen += (direction * truth.glycogen_shift_kg - glycogen) * (
            1.0 - math.exp(-1.0 / GLYCOGEN_TIME_CONSTANT_DAYS)
        )
        spike = draws.spike_kg if draws.spike_u < SPIKE_PROBABILITY else 0.0
        water = truth.water_phi * water + innovation_sd * draws.water_z + spike
        if _weighs_today(truth.weigh_schedule, t, draws.skip_u):
            weighs[today] = round(weight + water + glycogen, 1)
        if body.measures and t % 7 == 0:
            readings[today] = round(fat[-1] / weight + NAVY_NOISE_SD * tape_z, 3)

        aimed_logged = targets[-1].calories * (1.0 + truth.adherence_offset + truth.adherence_sd * draws.adherence_z)
        actual = aimed_logged / (1.0 - truth.under_report)
        if draws.missing_u >= truth.missing_log_rate:
            logged[today] = round(aimed_logged * (1.0 + REPORT_NOISE_SD * draws.report_z))

        training = min(max(body.training_share * (1.0 + 0.1 * train_z), 0.0), 1.0)
        training_log[today] = round(training, 2)
        energy = actual - _true_tdee(profile, truth, weight)
        new_fat, new_lean = partition(
            fat[-1], lean[-1], energy, training, body.theta, cap,
            c=body.forbes_c, rho_fat=body.rho_fat, rho_lean=body.rho_lean,
        )  # fmt: skip
        fat.append(float(new_fat))
        lean.append(float(new_lean))

    return BodySimResult(
        user=user,
        start=start,
        targets=targets,
        fat=fat,
        lean=lean,
        weigh_ins=weighs,
        intakes=logged,
        body_fat_readings=readings,
        training=training_log,
    )


def _weighs_today(schedule: str, day: int, skip_u: float) -> bool:
    if schedule == "daily":
        return skip_u >= DAILY_WEIGH_SKIP
    if schedule == "3x_week":
        return day % 7 in (0, 2, 4)
    return day % 7 == 0
