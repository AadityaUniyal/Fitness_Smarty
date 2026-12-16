"""Track each lifter's strength on each exercise and prescribe the next session's load.

Every logged set (load w, reps r, reps in reserve k) gives an estimate of the one-rep max with Epley's formula,
e1RM = w * (1 + (r + k) / 30): the set is treated as r + k reps to failure. Single estimates are noisy (day-to-day
readiness; RIR guesses are often off by a rep or more), so a Kalman filter tracks the log of e1RM as a local
linear trend, a level and a rate of change per day that are both learned from the person's own sessions:

    level_t = level_{t-Δ} + Δ * slope + w_level,      slope_t = slope_{t-Δ} + w_slope
    y_session = level_t + v,   y = log of the best e1RM estimate in the session (the top set, least fatigued)

Prescription inverts Epley at the predicted level for the session date: to hit R reps with k in reserve, the
load is e1RM / (1 + (R + k) / 30), rounded to the exercise's smallest increment.

Noise settings are assumptions chosen on the simulator's development split (eval/run_strength_eval.py) and
were frozen before its fresh run. Epley is least accurate above about 10-12 reps to failure, so sets further
from failure than that are trusted less.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

OBS_SD = 0.09  # log units: readiness and RIR misjudgement (chosen on the dev split from 0.04-0.16)
HIGH_REP_OBS_SD = 0.15  # sets with more than HIGH_REPS reps to failure
HIGH_REPS = 12
LEVEL_SD_PER_DAY = 0.004
SLOPE_PRIOR_SD = 0.002  # per day, about 1.4% a week
SLOPE_SD_PER_DAY = 0.0002
MAX_GAP_DAYS = 60


def epley(weight: float, reps_to_failure: float) -> float:
    return weight * (1 + reps_to_failure / 30)


def load_for(e1rm: float, reps: int, rir: int) -> float:
    return e1rm / (1 + (reps + rir) / 30)


def round_to(value: float, increment: float) -> float:
    if increment <= 0:
        return round(value, 1)
    return max(increment, round(value / increment) * increment)


@dataclass
class SetLog:
    day: date
    weight_kg: float
    reps: int
    rir: int


@dataclass
class StrengthState:
    level: float  # log e1RM
    slope: float  # per day
    p11: float  # covariance of (level, slope)
    p12: float
    p22: float
    day: date
    sessions: int

    @property
    def e1rm(self) -> float:
        return math.exp(self.level)

    def predict(self, day: date) -> StrengthState:
        gap = min(MAX_GAP_DAYS, max(0, (day - self.day).days))
        level = self.level + gap * self.slope
        p11 = self.p11 + 2 * gap * self.p12 + gap * gap * self.p22 + gap * LEVEL_SD_PER_DAY**2
        p12 = self.p12 + gap * self.p22
        p22 = self.p22 + gap * SLOPE_SD_PER_DAY**2
        return StrengthState(level, self.slope, p11, p12, p22, day, self.sessions)


def _session_observation(sets: list[SetLog], rir_bias: float = 0.0) -> tuple[float, float]:
    best = max(sets, key=lambda s: epley(s.weight_kg, s.reps + s.rir))
    to_failure = max(0.0, best.reps + best.rir - rir_bias)
    sd = HIGH_REP_OBS_SD if to_failure > HIGH_REPS else OBS_SD
    return math.log(epley(best.weight_kg, to_failure)), sd**2


def estimate_rir_bias(history: list[SetLog]) -> float:
    """Estimate systematic RIR under-reporting (negative bias) from constant-load multi-set sessions.

    If a lifter logs 0 RIR on set 1 yet completes at least as many reps on set 2 at the same load,
    they likely had ~1 rep more in reserve than reported (bias = -1.0).
    """
    by_day: dict[date, list[SetLog]] = {}
    for s in history:
        if s.weight_kg > 0 and s.reps > 0:
            by_day.setdefault(s.day, []).append(s)
    signals: list[float] = []
    for sets in by_day.values():
        if len(sets) < 2:
            continue
        s1, s2 = sets[0], sets[1]
        if abs(s1.weight_kg - s2.weight_kg) < 1e-6 and s1.rir == 0 and s2.reps >= s1.reps:
            signals.append(-1.0)
    if not signals:
        return 0.0
    return max(-1.0, min(0.0, sum(signals) / len(signals)))


def track_calibrated(history: list[SetLog]) -> list[StrengthState]:
    """Kalman tracker with per-user RIR-bias calibration."""
    bias = estimate_rir_bias(history)
    if bias == 0.0:
        return track(history)
    calibrated = [
        SetLog(s.day, s.weight_kg, s.reps, max(0, int(round(s.rir - bias))))
        for s in history
    ]
    return track(calibrated)


def track(history: list[SetLog]) -> list[StrengthState]:
    """Filter every session (sets grouped by day, oldest first); returns the state after each session."""
    by_day: dict[date, list[SetLog]] = {}
    for s in history:
        if s.weight_kg > 0 and s.reps > 0:
            by_day.setdefault(s.day, []).append(s)
    states: list[StrengthState] = []
    state: StrengthState | None = None
    for day in sorted(by_day):
        y, r = _session_observation(by_day[day])
        if state is None:
            state = StrengthState(y, 0.0, r, 0.0, SLOPE_PRIOR_SD**2, day, 1)
        else:
            prior = state.predict(day)
            innovation = y - prior.level
            s = prior.p11 + r
            k1, k2 = prior.p11 / s, prior.p12 / s
            state = StrengthState(
                prior.level + k1 * innovation,
                prior.slope + k2 * innovation,
                (1 - k1) * prior.p11,
                (1 - k1) * prior.p12,
                prior.p22 - k2 * prior.p12,
                day,
                prior.sessions + 1,
            )
        states.append(state)
    return states


@dataclass
class Prescription:
    weight_kg: float
    reps: int
    rir: int
    e1rm: float
    e1rm_low: float  # 80% range of today's e1RM
    e1rm_high: float
    based_on_sessions: int


def prescribe(history: list[SetLog], day: date, reps: int, rir: int, increment: float) -> Prescription | None:
    """Load for `reps` reps with `rir` in reserve on `day`, or None before the first logged session."""
    states = track(history)
    if not states:
        return None
    predicted = states[-1].predict(day)
    sd = math.sqrt(predicted.p11)
    e1rm = math.exp(predicted.level)
    return Prescription(
        weight_kg=round_to(load_for(e1rm, reps, rir), increment),
        reps=reps,
        rir=rir,
        e1rm=e1rm,
        e1rm_low=math.exp(predicted.level - 1.2816 * sd),
        e1rm_high=math.exp(predicted.level + 1.2816 * sd),
        based_on_sessions=predicted.sessions,
    )


# ── What ships for prescriptions ──────────────────────────────────────────────────────────────────
# On the fresh split of eval/run_strength_eval.py the Kalman prescriptions beat this rule in four of five
# scenarios but failed the pre-registered robustness check when people under-report reps in reserve, so this
# rule prescribes loads and the tracker above only draws the strength trend.
RIR_STEP = 0.025  # change in load per rep of reserve away from the target


def autoregulate(last_weight: float, last_rir: int, target_rir: int, increment: float) -> float:
    """Next load from last session's first set: about 2.5% per rep of reserve away from the target."""
    return round_to(last_weight * (1 + RIR_STEP * (last_rir - target_rir)), increment)
