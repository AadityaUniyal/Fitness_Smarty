"""Simulated weigh-ins for the plateau protocol (eval/PLATEAU_PROTOCOL.md).

The data are not made from the detector's model: water is AR(1) with spikes and, for some women, a monthly
water cycle; the steady group also slows gradually. Each person is generated from a string seed, so every
method sees the same readings.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta

DAYS = 84
START = date(2026, 1, 5)  # a Monday


@dataclass(frozen=True)
class PlateauPerson:
    seed: int
    stall: bool
    onset: int | None  # day index the stall starts, for the stall group
    schedule: str
    readings: dict[date, float]


def sample_person(seed: int) -> PlateauPerson:
    rng = random.Random(f"plateau-{seed}")
    woman = rng.random() < 0.5
    cycle = woman and rng.random() < 0.5
    weight0 = rng.uniform(55, 110)
    rate = -rng.uniform(0.25, 1.0) / 7  # kg a day
    stall = rng.random() < 0.5
    onset = rng.randint(28, 63) if stall else None
    stall_rate = rng.uniform(-0.05, 0.05) / 7
    slowdown = rng.uniform(0, 0.3)
    water_sd = rng.uniform(0.3, 0.9)
    phi = rng.uniform(0.4, 0.85)
    phase = rng.randrange(28)
    cycle_kg = rng.uniform(0.5, 1.5)
    u = rng.random()
    schedule = "daily" if u < 0.5 else ("3x" if u < 0.8 else "weekly")
    weigh_day = rng.randrange(7)

    innov = water_sd * (1 - phi * phi) ** 0.5
    water = rng.gauss(0, water_sd)
    spike = 0.0
    tissue = weight0
    readings: dict[date, float] = {}
    for day in range(DAYS + 1):
        if stall and day >= onset:
            tissue += stall_rate
        else:
            tissue += rate * (1 - slowdown * day / DAYS)
        water = phi * water + rng.gauss(0, innov)
        spike *= 0.5
        if rng.random() < 0.03:
            spike += rng.uniform(0.5, 1.5)
        extra = cycle_kg if cycle and (day + phase) % 28 < 5 else 0.0
        skip = rng.random()
        weighs = (
            (schedule == "daily" and skip >= 0.1)
            or (schedule == "3x" and day % 7 in (0, 2, 4))
            or (schedule == "weekly" and day % 7 == weigh_day)
        )
        if weighs:
            readings[START + timedelta(days=day)] = round(tissue + water + spike + extra, 1)
    return PlateauPerson(seed, stall, onset, schedule, readings)


CHECK_DAYS = list(range(28, DAYS + 1, 7))
