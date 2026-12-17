"""The roadmap: from a chosen look and today's body estimate to phases, weekly rates and a path to the deadline.

Design: docs/ROADMAP_DESIGN.md, sections 3 and 5. Evaluation: eval/ROADMAP_PROTOCOL.md.

Model predictive control, the receding-horizon way (Rawlings, Mayne and Diehl 2017):

1. Candidate plans: a phase sequence allowed for the look and the starting point, phase lengths in whole weeks,
   and a weekly rate (share of body weight) per phase from a small grid.
2. Every candidate is simulated to the deadline with the body model (app/coach/body.py), for sigma points of the
   uncertain fat mass, lean mass and training effect ``theta``. All candidates run at once in numpy.
3. Each plan gets a score: distance from the look's band at the deadline, spread across sigma points, how hard the
   diet is, how jumpy the weekly rates are, and (for looks that want muscle) lean mass gained.
4. The best plan is returned. The app uses only its first week; next week the plan is made again from new data.

The search space is small (at most two phases plus automatic diet breaks), so a grid finds the exact best plan
within the grid in milliseconds. Every number below marked "app default" is a choice the evaluation tests.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from .body import (
    DEFICIT_LEAN_PROTECTION,
    FORBES_C,
    RHO_FAT,
    RHO_LEAN,
    THETA_MEAN,
    THETA_SD,
    lean_cap_per_day,
    partition,
)
from .profile import Sex
from .targets import MAX_GAIN_FRACTION_PER_WEEK, MAX_LOSS_FRACTION_PER_WEEK

Look = Literal["muscular", "fit", "slim", "strong", "healthy"]
PhaseKind = Literal["lean_out", "build", "recomp", "maintain", "diet_break", "strength"]
LOOKS: tuple[Look, ...] = ("muscular", "fit", "slim", "strong", "healthy")

LOOK_LABELS: dict[str, str] = {
    "muscular": "Muscular",
    "fit": "Fit and athletic",
    "slim": "Slim and toned",
    "strong": "Strong",
    "healthy": "Healthy",
}
PHASE_LABELS: dict[str, str] = {
    "lean_out": "Lean out",
    "build": "Build",
    "recomp": "Recomp",
    "maintain": "Maintain",
    "diet_break": "Diet break",
    "strength": "Strength block",
}

# Target body fat (low, high) by look and sex: app defaults, common coaching ranges for a visible result.
BANDS: dict[str, dict[str, tuple[float, float]]] = {
    "muscular": {"male": (0.12, 0.16), "female": (0.20, 0.25)},
    "fit": {"male": (0.11, 0.15), "female": (0.19, 0.24)},
    "slim": {"male": (0.13, 0.18), "female": (0.21, 0.27)},
}
TRAINING_GOAL: dict[str, str] = {
    "muscular": "muscle",
    "fit": "muscle",
    "slim": "fat_loss",
    "strong": "strength",
    "healthy": "fitness",
}
# g per kg of reference weight (Morton et al. 2018; Helms et al. 2014; ISSN 2017). Any lean-out phase uses
# at least LEAN_OUT_PROTEIN, since protein protects lean mass in a deficit.
PROTEIN: dict[str, float] = {"muscular": 1.8, "fit": 1.8, "slim": 2.0, "strong": 1.8, "healthy": 1.6}
LEAN_OUT_PROTEIN = 2.0
WANTS_LEAN_GAIN = {"muscular", "fit", "strong"}

# Weekly rates as a share of body weight (signed), by phase: app defaults inside the coach's safety caps.
RATES: dict[str, tuple[float, ...]] = {
    "lean_out": (-0.005, -0.0075, -0.010),
    "build": (0.0010, 0.00175, 0.0025),
    "recomp": (0.0,),
    "maintain": (-0.0025, 0.0, 0.0025),  # small corrections back towards where the person wants to stay
    "strength": (0.0, 0.0010),
}
assert all(-MAX_LOSS_FRACTION_PER_WEEK <= r <= MAX_GAIN_FRACTION_PER_WEEK for rs in RATES.values() for r in rs)

DIET_BREAK_EVERY = 10  # a maintenance week after every 10 lean-out weeks (app default)
DEFAULT_HORIZON = {"muscular": 26, "fit": 20, "slim": 16, "strong": 16, "healthy": 12}
MAX_WEEKS = 104
MIN_WEEKS = 4
HEALTHY_KG = 1.0
STRONG_BF_SLACK = 0.02
EXPECTED_TRAINING = 0.75  # share of the program a person who trains is assumed to do, before their own logs

# Score weights (app defaults, tuned on development seeds only).
W_TARGET = 10.0  # per squared point of body fat outside the band at the deadline
W_RISK = 0.3  # per squared point of spread at the deadline
W_DIET = 0.4  # per week, per squared %/week of loss
W_SMOOTH = 2.0  # per squared %/week change between weeks
W_LEAN = 3.0  # reward per kg of lean mass gained (looks that want muscle)
W_LEAN_LOSS = 5.0  # per kg of lean mass lost beyond LEAN_LOSS_FREE (looks that keep muscle)
LEAN_LOSS_FREE = 0.5


@dataclass(frozen=True)
class Phase:
    kind: str
    start_week: int
    weeks: int
    rate: float  # share of body weight per week, signed

    @property
    def label(self) -> str:
        return PHASE_LABELS[self.kind]


@dataclass(frozen=True)
class PathPoint:
    week: int
    weight: float
    weight_lo: float
    weight_hi: float
    body_fat: float
    body_fat_lo: float
    body_fat_hi: float
    lean: float


@dataclass(frozen=True)
class Roadmap:
    look: str
    band: tuple[float, float] | None
    weeks: int
    phases: list[Phase]
    path: list[PathPoint]
    reaches_target: bool
    earliest_weeks: int | None
    training_goal: str
    reasons: list[str] = field(default_factory=list)

    @property
    def this_week(self) -> Phase:
        return self.phases[0]

    @property
    def weekly_rates(self) -> list[float]:
        rates: list[float] = []
        for p in self.phases:
            rates.extend([p.rate] * p.weeks)
        return rates

    def protein_g_per_kg(self, week: int = 0) -> float:
        kind = phase_at(self.phases, week).kind
        base = PROTEIN[self.look]
        return max(base, LEAN_OUT_PROTEIN) if kind == "lean_out" else base


@dataclass(frozen=True)
class BodyState:
    """What the planner needs from the body filter: means and the FM/FFM covariance."""

    fm: float
    ffm: float
    var_fm: float
    var_ffm: float
    cov_fm_ffm: float

    @property
    def weight(self) -> float:
        return self.fm + self.ffm

    @property
    def body_fat(self) -> float:
        return self.fm / self.weight

    @classmethod
    def from_estimate(cls, est) -> BodyState:
        return cls(est.fm, est.ffm, est.cov[0][0], est.cov[1][1], est.cov[0][1])


def target_band(look: str, sex: Sex) -> tuple[float, float] | None:
    return BANDS[look][sex] if look in BANDS else None


def phase_at(phases: list[Phase], week: int) -> Phase:
    for p in phases:
        if p.start_week <= week < p.start_week + p.weeks:
            return p
    return phases[-1]


def _sequences(look: str, position: str, experience: str, no_deficit: bool) -> list[tuple[str, ...]]:
    """Phase orders that make sense for a look and where the person starts relative to its band."""
    recomp = "recomp" if experience == "beginner" else "maintain"
    table: dict[str, dict[str, list[tuple[str, ...]]]] = {
        "muscular": {
            "above": [("lean_out", "build"), ("lean_out",)],
            "inside": [("build",), ("build", "lean_out"), (recomp, "build")],
            "below": [("build",), ("build", "lean_out")],
        },
        "fit": {
            "above": [("lean_out",), ("lean_out", recomp), ("lean_out", "build")],
            "inside": [(recomp,), ("build",), ("build", "lean_out")],
            "below": [("build",), (recomp, "build")],
        },
        "slim": {
            "above": [("lean_out",), ("lean_out", "maintain")],
            "inside": [("maintain",), ("lean_out", "maintain")],
            "below": [("maintain",)],
        },
        "strong": {"above": [("strength",)], "inside": [("strength",)], "below": [("strength",)]},
        "healthy": {"above": [("maintain",)], "inside": [("maintain",)], "below": [("maintain",)]},
    }
    seqs = table[look][position]
    if no_deficit:
        seqs = [s for s in seqs if "lean_out" not in s] or [("maintain",)]
    return seqs


def _expand(kinds: tuple[str, ...], rates: tuple[float, ...], split: int, weeks: int) -> list[Phase]:
    """Phases for a candidate, with a diet-break week inserted after every DIET_BREAK_EVERY lean-out weeks."""
    lengths = [weeks] if len(kinds) == 1 else [split, weeks - split]
    phases: list[Phase] = []
    week = 0
    for kind, rate, length in zip(kinds, rates, lengths, strict=True):
        remaining = length
        while remaining > 0:
            if kind == "lean_out" and remaining > DIET_BREAK_EVERY:
                phases.append(Phase(kind, week, DIET_BREAK_EVERY, rate))
                week += DIET_BREAK_EVERY
                phases.append(Phase("diet_break", week, 1, 0.0))
                week += 1
                remaining -= DIET_BREAK_EVERY + 1
            else:
                phases.append(Phase(kind, week, remaining, rate))
                week += remaining
                remaining = 0
    return _merge(phases)


def _merge(phases: list[Phase]) -> list[Phase]:
    out: list[Phase] = []
    for p in phases:
        if p.weeks <= 0:
            continue
        if out and out[-1].kind == p.kind and out[-1].rate == p.rate:
            last = out[-1]
            out[-1] = Phase(last.kind, last.start_week, last.weeks + p.weeks, last.rate)
        else:
            out.append(p)
    return out


def _sigma_points(state: BodyState) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """7 sigma points over (FM, FFM, theta) with weights (kappa 1)."""
    cov = np.array(
        [
            [state.var_fm, state.cov_fm_ffm, 0.0],
            [state.cov_fm_ffm, state.var_ffm, 0.0],
            [0.0, 0.0, THETA_SD**2],
        ]
    )
    mean = np.array([state.fm, state.ffm, THETA_MEAN])
    n, kappa = 3, 1.0
    try:
        root = np.linalg.cholesky((n + kappa) * cov + 1e-9 * np.eye(n))
    except np.linalg.LinAlgError:
        vals, vecs = np.linalg.eigh((n + kappa) * cov)
        root = vecs @ np.diag(np.sqrt(np.clip(vals, 1e-9, None)))
    pts = [mean] + [mean + root[:, i] for i in range(n)] + [mean - root[:, i] for i in range(n)]
    pts = np.array(pts)
    w = np.full(2 * n + 1, 1.0 / (2 * (n + kappa)))
    w[0] = kappa / (n + kappa)
    pts[:, 0] = np.maximum(pts[:, 0], 2.0)
    pts[:, 2] = np.clip(pts[:, 2], 0.0, 1.0)
    return pts[:, 0], pts[:, 1], pts[:, 2], w


def _simulate(
    rates: np.ndarray, state: BodyState, training: float, cap: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Weekly (FM, FFM) for every plan (rows) and sigma point (columns); returns arrays (K, S, weeks + 1)."""
    fm0, ffm0, theta, w = _sigma_points(state)
    k, weeks = rates.shape
    fm = np.broadcast_to(fm0, (k, fm0.size)).copy()
    ffm = np.broadcast_to(ffm0, (k, ffm0.size)).copy()
    fms, ffms = [fm.copy()], [ffm.copy()]
    for week in range(weeks):
        r = rates[:, week][:, None]
        weight = fm + ffm
        d_weight = r * weight
        p = FORBES_C / (FORBES_C + np.maximum(fm, 2.0))
        p = np.where(r < 0, p * (1.0 - DEFICIT_LEAN_PROTECTION * theta * training), p)
        energy = d_weight / 7.0 * (p * RHO_LEAN + (1.0 - p) * RHO_FAT)
        fm, ffm = partition(fm, ffm, energy, training, theta, cap, days=7.0)
        fms.append(fm.copy())
        ffms.append(ffm.copy())
    return np.stack(fms, axis=2), np.stack(ffms, axis=2), w


def _position(bf: float, band: tuple[float, float] | None) -> str:
    if band is None:
        return "inside"
    if bf > band[1]:
        return "above"
    if bf < band[0]:
        return "below"
    return "inside"


def earliest_weeks(state: BodyState, look: str, sex: Sex, experience: str, training: float) -> int | None:
    """Weeks until the band is reachable at the fastest safe rate (mean path), or None beyond MAX_WEEKS."""
    band = target_band(look, sex)
    position = _position(state.body_fat, band)
    if band is None or position == "inside":
        return 0
    kind = "lean_out" if position == "above" else "build"
    rate = min(RATES[kind]) if kind == "lean_out" else max(RATES[kind])
    phases = _expand((kind,), (rate,), MAX_WEEKS, MAX_WEEKS)
    rates = np.array([[r for p in phases for r in [p.rate] * p.weeks]])
    fm, ffm, w = _simulate(rates, state, training, lean_cap_per_day(experience))
    bf = w @ (fm[0] / (fm[0] + ffm[0]))
    hits = np.nonzero(bf <= band[1])[0] if kind == "lean_out" else np.nonzero(bf >= band[0])[0]
    return int(hits[0]) if hits.size else None


def plan_roadmap(
    state: BodyState,
    sex: Sex,
    look: str,
    experience: str = "beginner",
    weeks: int | None = None,
    training: float = EXPECTED_TRAINING,
    start_weight: float | None = None,
    start_body_fat: float | None = None,
    no_deficit: bool = False,
    previous_rate: float | None = None,
) -> Roadmap:
    """Best plan to the deadline (``weeks`` from now; None means "whenever is realistic")."""
    if look not in LOOKS:
        raise ValueError(f"Unknown look: {look}")
    band = target_band(look, sex)
    cap = lean_cap_per_day(experience)
    start_weight = start_weight if start_weight is not None else state.weight
    start_body_fat = start_body_fat if start_body_fat is not None else state.body_fat
    earliest = earliest_weeks(state, look, sex, experience, training)
    if no_deficit and _position(state.body_fat, band) == "above":
        earliest = None
    if weeks is None:
        weeks = DEFAULT_HORIZON[look]
        if earliest:
            weeks = max(weeks, earliest + 2)
    weeks = int(min(max(weeks, 1), MAX_WEEKS))

    position = _position(state.body_fat, band)
    candidates: list[list[Phase]] = []
    step = 1 if weeks <= 12 else 2
    for kinds in _sequences(look, position, experience, no_deficit):
        splits = [weeks] if len(kinds) == 1 else list(range(2, weeks - 1, step))
        options = [tuple(r for r in RATES[k] if r >= 0) if no_deficit else RATES[k] for k in kinds]
        for rates in itertools.product(*options):
            for split in splits:
                candidates.append(_expand(kinds, rates, split, weeks))
    rate_rows = np.array([[r for p in c for r in [p.rate] * p.weeks] for c in candidates])

    fm, ffm, w = _simulate(rate_rows, state, training, cap)
    bf_end = fm[:, :, -1] / (fm[:, :, -1] + ffm[:, :, -1])
    bf_mean = bf_end @ w
    bf_sd = np.sqrt(np.maximum(((bf_end - bf_mean[:, None]) ** 2) @ w, 0.0))
    lean_change = (ffm[:, :, -1] - ffm[:, :, 0]) @ w
    weight_end = (fm[:, :, -1] + ffm[:, :, -1]) @ w

    def miss_of(bf, weight, margin=0.0):
        if band is not None:
            return np.maximum(band[0] + margin - bf, 0.0) + np.maximum(bf - (band[1] - margin), 0.0)
        if look == "healthy":
            return np.maximum(np.abs(weight - start_weight) - HEALTHY_KG, 0.0) / start_weight
        return np.maximum(bf - (start_body_fat + STRONG_BF_SLACK - margin), 0.0)  # strong

    miss = miss_of(bf_mean, weight_end)
    # Aim inside the band, not at its edge (a plan ending on the edge is a coin flip): by half the predicted spread,
    # at most a quarter of the band's width. The spread shrinks as data comes in, so the margin does too.
    width = (band[1] - band[0]) if band is not None else 0.04
    margin = np.minimum(0.5 * bf_sd, width / 4)
    aim_miss = miss_of(bf_mean, weight_end, margin)
    if band is None:
        # Healthy and strong: no body-fat band, so use the expected squared miss over the sigma points instead.
        aim_miss = np.sqrt(miss_of(bf_end, fm[:, :, -1] + ffm[:, :, -1]) ** 2 @ w)
    pct = rate_rows * 100.0
    score = W_TARGET * (aim_miss * 100.0) ** 2 + W_RISK * (bf_sd * 100.0) ** 2
    score += W_DIET * np.sum(np.minimum(pct, 0.0) ** 2, axis=1)
    jumps = np.diff(pct, axis=1)
    score += W_SMOOTH * np.sum(jumps**2, axis=1)
    if previous_rate is not None:
        score += W_SMOOTH * (pct[:, 0] - previous_rate * 100.0) ** 2
    if look in WANTS_LEAN_GAIN:
        score -= W_LEAN * lean_change
    else:
        score += W_LEAN_LOSS * np.maximum(-lean_change - LEAN_LOSS_FREE, 0.0)
    best = int(np.argmin(score))

    w_mean = (fm[best] + ffm[best]).T @ w
    w_sd = np.sqrt(np.maximum((((fm[best] + ffm[best]).T - w_mean[:, None]) ** 2) @ w, 0.0))
    bf_path = (fm[best] / (fm[best] + ffm[best])).T
    bf_path_mean = bf_path @ w
    bf_path_sd = np.sqrt(np.maximum(((bf_path - bf_path_mean[:, None]) ** 2) @ w, 0.0))
    lean_path = ffm[best].T @ w
    z80 = 1.2816
    path = [
        PathPoint(
            week=i,
            weight=round(float(w_mean[i]), 2),
            weight_lo=round(float(w_mean[i] - z80 * w_sd[i]), 2),
            weight_hi=round(float(w_mean[i] + z80 * w_sd[i]), 2),
            body_fat=round(float(bf_path_mean[i]), 4),
            body_fat_lo=round(float(max(bf_path_mean[i] - z80 * bf_path_sd[i], 0.02)), 4),
            body_fat_hi=round(float(bf_path_mean[i] + z80 * bf_path_sd[i]), 4),
            lean=round(float(lean_path[i]), 2),
        )
        for i in range(weeks + 1)
    ]
    reaches = bool(miss[best] < 1e-3)
    roadmap = Roadmap(
        look=look,
        band=band,
        weeks=weeks,
        phases=candidates[best],
        path=path,
        reaches_target=reaches,
        earliest_weeks=earliest,
        training_goal=TRAINING_GOAL[look],
    )
    return _with_reasons(roadmap, state, float(lean_change[best]), no_deficit)


def _with_reasons(rm: Roadmap, state: BodyState, lean_change: float, no_deficit: bool) -> Roadmap:
    end = rm.path[-1]
    lines = [f"You're at about {state.body_fat:.0%} body fat (Smarty's estimate, still a range)."]
    if rm.band:
        lines.append(f"{LOOK_LABELS[rm.look]} means roughly {rm.band[0]:.0%}–{rm.band[1]:.0%}.")
    steps = []
    for p in rm.phases:
        if p.kind == "diet_break":
            steps.append("a week's diet break")
            continue
        pace = f" at {abs(p.rate) * 100:.2g}% of body weight a week" if p.rate else ""
        steps.append(f"{p.label.lower()} for {p.weeks} week{'s' if p.weeks != 1 else ''}{pace}")
    lines.append("Plan: " + ", then ".join(steps) + ".")
    lines.append(
        f"Expected at week {rm.weeks}: {end.weight:.1f} kg (likely {end.weight_lo:.1f}–{end.weight_hi:.1f}), "
        f"about {end.body_fat:.0%} body fat, lean mass {lean_change:+.1f} kg."
    )
    if not rm.reaches_target:
        if no_deficit:
            lines.append("Smarty won't plan any fat loss right now, so this look waits until later.")
        elif rm.earliest_weeks:
            lines.append(
                f"This deadline is too close to get there safely. The earliest realistic time is about "
                f"{rm.earliest_weeks} weeks, so the plan gets as close as it can."
            )
        else:
            lines.append(
                "This look isn't reachable safely within two years from here; the plan gets as close as it can."
            )
    return Roadmap(**{**rm.__dict__, "reasons": lines})


def rate_kg_per_week(roadmap: Roadmap, weight: float, week: int = 0) -> float:
    """Signed kg per week for a week of the plan at the current weight."""
    return phase_at(roadmap.phases, week).rate * weight


def round_rate(rate: float) -> float:
    return math.copysign(round(abs(rate), 2), rate)
