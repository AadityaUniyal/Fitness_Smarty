"""Personal performance model: forecast next session's strength on every lift, with honest error bars.

The observation is the same as app/training/strength.py: for each loaded exercise in a session, the log of the
best Epley one-rep-max estimate, y = log(w * (1 + (reps + rir) / 30)). This module models all of a person's
lifts together:

    y_e(d) = level_e(d) + k_fit * F(d) - k_local * L_e(d) - k_system * S(d) + noise

* level_e / slope_e: a local linear trend per exercise, for slow change the training log doesn't explain.
* F(d): Banister's fitness channel, every hard set on earlier days decayed over FITNESS_TAU days. Gains come
  from sessions, not from the calendar, so a dense block of training lifts the forecast and a break lowers it.
* L_e(d), S(d): the fast "fatigue" channel. L_e sums that exercise's hard sets (4 or fewer reps in reserve) on
  earlier days, S sums every hard set, each decayed by exp(-days / tau), in units of 10 sets.
* k_local, k_system: the person's fatigue sensitivity, shared by their lifts. They sit in the same Kalman state
  as the levels with a population prior (fitted across lifters by empirical Bayes), so for a given tau the
  posterior is exact.
* The noise scale sigma^2 is unknown, with a conjugate inverse-gamma prior; every variance in the filter is
  relative to it. Forecasts are therefore Student-t and stay wide until a person has a few sessions.
* tau is averaged over a grid, together with a model without fatigue, weighted by marginal likelihood (Bayesian
  model averaging). With no fatigue in someone's data the no-fatigue model takes over.

Whether this ships, and with or without the fatigue readout, is decided by eval/PERFORMANCE_PROTOCOL.md and
eval/run_performance_eval.py. Load prescriptions are not affected either way.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

import numpy as np

# ── Hyperparameters (development split only; frozen before the fresh run) ─────────────────────────
FITNESS_TAU = 21.0
NK = 3  # static coefficients at the front of the state: k_local, k_system, k_fit
TAUS: tuple[float | None, ...] = (None, 2.0, 4.0, 7.0, 12.0)  # None: no fatigue channel
HARD_RIR = 4  # a set with at most this many reps in reserve counts as hard
SET_UNIT = 10.0  # fatigue loads are in units of 10 hard sets
SIGMA_REF = 0.06  # reference noise scale that the relative variances below are written against
LEVEL_SD_PER_DAY = 0.004
SLOPE_SD_PER_DAY = 0.0002
SLOPE_PRIOR_SD = 0.002
HIGH_REP_FACTOR = (0.15 / 0.09) ** 2  # sets with more than 12 reps to failure are noisier (as strength.py)
HIGH_REPS = 12
NEW_LEVEL_SD = 3.0  # an exercise's first session: practically flat prior on its level
MAX_GAP_DAYS = 60
# Inverse-gamma prior on sigma^2 and the population prior on (k_local, k_system) for each tau, from empirical
# Bayes on the development split (eval/run_performance_eval.py --fit-prior). Values are absolute (log units).
IG_A0 = 3.0
IG_SIGMA2_MEAN = 0.001567  # median per-lifter estimate, about 0.040 in log units
K_PRIOR: dict[float, tuple[tuple[float, float], tuple[float, float]]] = {
    # tau: ((mean k_local, mean k_system), (sd k_local, sd k_system)). Means: average of per-lifter posteriors
    # under a vague prior; SDs: type-II maximum likelihood over 0.0025-0.08.
    2.0: ((0.0164, 0.0239), (0.04, 0.04)),
    4.0: ((0.0150, 0.0219), (0.02, 0.02)),
    7.0: ((0.0133, 0.0230), (0.02, 0.02)),
    12.0: ((0.0124, 0.0330), (0.04, 0.04)),
}
K_FIT_PRIOR: tuple[float, float] = (0.0041, 0.01)  # (mean, sd) of k_fit, shared by every tau


@dataclass(frozen=True)
class Lift:
    """One logged set. `weight_kg` is None for bodyweight work (counts toward fatigue, not observed)."""

    day: date
    exercise: str
    weight_kg: float | None
    reps: int
    rir: int


def epley(weight: float, reps_to_failure: float) -> float:
    return weight * (1 + reps_to_failure / 30)


def session_observations(lifts: list[Lift]) -> dict[date, dict[str, float]]:
    """Per day and loaded exercise, the log of the best e1RM estimate."""
    out: dict[date, dict[str, float]] = {}
    for s in lifts:
        if s.weight_kg and s.weight_kg > 0 and s.reps > 0:
            y = math.log(epley(s.weight_kg, s.reps + s.rir))
            day = out.setdefault(s.day, {})
            day[s.exercise] = max(day.get(s.exercise, -math.inf), y)
    return out


def hard_sets(lifts: list[Lift]) -> dict[date, dict[str, int]]:
    out: dict[date, dict[str, int]] = {}
    for s in lifts:
        if s.reps > 0 and s.rir <= HARD_RIR:
            day = out.setdefault(s.day, {})
            day[s.exercise] = day.get(s.exercise, 0) + 1
    return out


# ── Student-t CDF (vectorised; numpy has none and scipy is not a runtime dependency) ───────────────
def _betacf(a: float, b: float, x: np.ndarray) -> np.ndarray:
    """Continued fraction for the incomplete beta function (modified Lentz), vectorised over x."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = np.ones_like(x)
    d = 1.0 - qab * x / qap
    d = np.where(np.abs(d) < tiny, tiny, d)
    d = 1.0 / d
    h = d.copy()
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = np.where(np.abs(d) < tiny, tiny, d)
        c = 1.0 + aa / c
        c = np.where(np.abs(c) < tiny, tiny, c)
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = np.where(np.abs(d) < tiny, tiny, d)
        c = 1.0 + aa / c
        c = np.where(np.abs(c) < tiny, tiny, c)
        d = 1.0 / d
        delta = d * c
        h *= delta
        if np.all(np.abs(delta - 1.0) < 1e-12):
            break
    return h


def betainc(a: float, b: float, x: np.ndarray) -> np.ndarray:
    """Regularised incomplete beta I_x(a, b) for an array x in [0, 1]."""
    x = np.clip(np.asarray(x, dtype=float), 0.0, 1.0)
    out = np.empty_like(x)
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    with np.errstate(divide="ignore"):
        front = np.exp(lbeta + a * np.log(x) + b * np.log1p(-x))
    swap = x > (a + 1.0) / (a + b + 2.0)
    if np.any(~swap):
        xs = x[~swap]
        out[~swap] = front[~swap] * _betacf(a, b, xs) / a
    if np.any(swap):
        xs = x[swap]
        out[swap] = 1.0 - front[swap] * _betacf(b, a, 1.0 - xs) / b
    out[x <= 0.0] = 0.0
    out[x >= 1.0] = 1.0
    return out


def t_cdf_numpy(x: np.ndarray, nu: float) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    tail = 0.5 * betainc(nu / 2.0, 0.5, nu / (nu + x * x))
    return np.where(x > 0, 1.0 - tail, tail)


try:  # the same function in C when scipy is installed (development and evaluation); tests check they agree
    from scipy.special import stdtr as _stdtr

    def t_cdf(x: np.ndarray, nu: float) -> np.ndarray:
        return _stdtr(nu, np.asarray(x, dtype=float))

except ImportError:  # pragma: no cover - the server has no scipy
    t_cdf = t_cdf_numpy


def t_logpdf(x: float, nu: float) -> float:
    return (
        math.lgamma((nu + 1) / 2)
        - math.lgamma(nu / 2)
        - 0.5 * math.log(nu * math.pi)
        - (nu + 1) / 2 * math.log1p(x * x / nu)
    )


@dataclass(frozen=True)
class Component:
    weight: float
    loc: float
    scale: float
    nu: float


@dataclass(frozen=True)
class Forecast:
    """Predictive distribution of next session's log e1RM: a mixture of Student-t components."""

    components: tuple[Component, ...]

    def cdf(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        total = np.zeros_like(x)
        for c in self.components:
            total += c.weight * t_cdf((x - c.loc) / c.scale, c.nu)
        return total

    def quantiles(self, levels: np.ndarray, grid: int = 800) -> np.ndarray:
        lo = min(c.loc - 12 * c.scale for c in self.components)
        hi = max(c.loc + 12 * c.scale for c in self.components)
        xs = np.linspace(lo, hi, grid)
        cdf = np.maximum.accumulate(self.cdf(xs))
        return np.interp(levels, cdf, xs)

    @property
    def mean(self) -> float:
        return sum(c.weight * c.loc for c in self.components)


@dataclass
class _Filter:
    """Conjugate normal-inverse-gamma Kalman filter for one tau (None = no fatigue channel)."""

    tau: float | None
    high_rep: dict[str, bool]
    exercises: list[str] = field(default_factory=list)
    m: np.ndarray = field(default_factory=lambda: np.zeros(2))
    P: np.ndarray = field(default_factory=lambda: np.zeros((2, 2)))
    a: float = IG_A0
    b: float = IG_SIGMA2_MEAN * (IG_A0 - 1)
    loglik: float = 0.0
    day: date | None = None

    def __post_init__(self) -> None:
        # State: [k_local, k_system, k_fit, level_1, slope_1, ...]; variances relative to sigma^2.
        mean, sd = ((0.0, 0.0), (0.0, 0.0)) if self.tau is None else K_PRIOR[self.tau]
        self.m = np.array([*mean, K_FIT_PRIOR[0]], dtype=float)
        self.P = np.diag((np.array([*sd, K_FIT_PRIOR[1]]) / SIGMA_REF) ** 2)

    def _index(self, exercise: str) -> int:
        return NK + 2 * self.exercises.index(exercise)

    def _add(self, exercise: str, y: float) -> None:
        n = len(self.m)
        m = np.zeros(n + 2)
        m[:n] = self.m
        m[n] = y
        P = np.zeros((n + 2, n + 2))
        P[:n, :n] = self.P
        P[n, n] = (NEW_LEVEL_SD / SIGMA_REF) ** 2
        P[n + 1, n + 1] = (SLOPE_PRIOR_SD / SIGMA_REF) ** 2
        self.m, self.P = m, P
        self.exercises.append(exercise)

    def _advanced(self, day: date) -> tuple[np.ndarray, np.ndarray]:
        if self.day is None or not self.exercises:
            return self.m, self.P
        gap = min(MAX_GAP_DAYS, max(0, (day - self.day).days))
        if gap == 0:
            return self.m, self.P
        n = len(self.m)
        F = np.eye(n)
        Q = np.zeros(n)
        for i in range(NK, n, 2):
            F[i, i + 1] = gap
            Q[i] = gap * (LEVEL_SD_PER_DAY / SIGMA_REF) ** 2
            Q[i + 1] = gap * (SLOPE_SD_PER_DAY / SIGMA_REF) ** 2
        return F @ self.m, F @ self.P @ F.T + np.diag(Q)

    def _features(self, exercise: str, day: date, loads: dict[date, dict[str, int]]) -> tuple[float, float, float]:
        local = system = fit = 0.0
        for d, by_ex in loads.items():
            gap = (day - d).days
            if gap <= 0:
                continue
            total = sum(by_ex.values())
            fit += math.exp(-gap / FITNESS_TAU) * total
            if self.tau is not None:
                w = math.exp(-gap / self.tau)
                local += w * by_ex.get(exercise, 0)
                system += w * total
        return local / SET_UNIT, system / SET_UNIT, fit / SET_UNIT

    def _row(self, exercise: str, day: date, loads: dict[date, dict[str, int]]) -> np.ndarray:
        h = np.zeros(len(self.m))
        fl, fs, ff = self._features(exercise, day, loads)
        h[0], h[1], h[2] = -fl, -fs, ff
        h[self._index(exercise)] = 1.0
        return h

    def _r(self, exercise: str) -> float:
        return HIGH_REP_FACTOR if self.high_rep.get(exercise) else 1.0

    def observe_day(self, day: date, ys: dict[str, float], loads: dict[date, dict[str, int]]) -> None:
        """Update with one day's observations; `loads` must hold only days before `day` (or be filtered here)."""
        self.m, self.P = self._advanced(day)
        self.day = day
        for exercise in sorted(ys):
            y = ys[exercise]
            first = exercise not in self.exercises
            if first:
                self._add(exercise, y)
            h = self._row(exercise, day, loads)
            S = float(h @ self.P @ h) + self._r(exercise)
            v = y - float(h @ self.m)
            if not first:  # diffuse first observation of a lift: kept out of the model evidence
                nu = 2 * self.a
                scale = math.sqrt(S * self.b / self.a)
                self.loglik += t_logpdf(v / scale, nu) - math.log(scale)
            K = self.P @ h / S
            self.m = self.m + K * v
            self.P = self.P - np.outer(K, K) * S
            self.P = (self.P + self.P.T) / 2
            self.a += 0.5
            self.b += v * v / (2 * S)

    def forecast(self, exercise: str, day: date, loads: dict[date, dict[str, int]]) -> tuple[float, float, float]:
        m, P = self._advanced(day)
        h = np.zeros(len(m))
        fl, fs, ff = self._features(exercise, day, loads)
        h[0], h[1], h[2] = -fl, -fs, ff
        h[self._index(exercise)] = 1.0
        S = float(h @ P @ h) + self._r(exercise)
        return float(h @ m), math.sqrt(S * self.b / self.a), 2 * self.a

    def fatigue_cost(self, exercise: str, day: date, loads: dict[date, dict[str, int]]) -> float:
        fl, fs, _ = self._features(exercise, day, loads)
        return float(self.m[0] * fl + self.m[1] * fs)


class PerformanceModel:
    """All of one person's loaded lifts, filtered day by day across the tau grid."""

    def __init__(self, high_rep: dict[str, bool] | None = None, taus: tuple[float | None, ...] = TAUS):
        self.high_rep = high_rep or {}
        self.filters = [_Filter(t, self.high_rep) for t in taus]
        self.loads: dict[date, dict[str, int]] = {}
        self.sessions = 0

    def update(self, day: date, ys: dict[str, float], hard: dict[str, int]) -> None:
        """Add one day: its observations (log e1RM per loaded exercise) and its hard sets per exercise."""
        if ys:
            for f in self.filters:
                f.observe_day(day, ys, self.loads)
            self.sessions += 1
        if hard:
            merged = self.loads.setdefault(day, {})
            for k, v in hard.items():
                merged[k] = merged.get(k, 0) + v

    def weights(self) -> np.ndarray:
        ll = np.array([f.loglik for f in self.filters])
        w = np.exp(ll - ll.max())
        return w / w.sum()

    def knows(self, exercise: str) -> bool:
        return exercise in self.filters[0].exercises

    def forecast(self, exercise: str, day: date) -> Forecast:
        w = self.weights()
        comps = []
        for wi, f in zip(w, self.filters, strict=True):
            loc, scale, nu = f.forecast(exercise, day, self.loads)
            comps.append(Component(float(wi), loc, scale, nu))
        return Forecast(tuple(comps))

    def fatigue_cost(self, exercise: str, day: date) -> float:
        """Model-averaged fatigue cost in log units (0.03 = about 3% below where the trend alone would be)."""
        w = self.weights()
        return float(sum(wi * f.fatigue_cost(exercise, day, self.loads) for wi, f in zip(w, self.filters, strict=True)))

    def fatigue_evidence(self) -> float:
        """Posterior probability that fatigue matters for this person (1 - weight of the no-fatigue model)."""
        w = self.weights()
        return float(sum(wi for wi, f in zip(w, self.filters, strict=True) if f.tau is not None))


def fit(
    lifts: list[Lift],
    high_rep: dict[str, bool] | None = None,
    until: date | None = None,
    taus: tuple[float | None, ...] = TAUS,
) -> PerformanceModel:
    """Filter every day before `until` (all days if None), oldest first."""
    obs = session_observations(lifts)
    loads = hard_sets(lifts)
    model = PerformanceModel(high_rep, taus)
    for day in sorted(set(obs) | set(loads)):
        if until is not None and day >= until:
            break
        model.update(day, obs.get(day, {}), loads.get(day, {}))
    return model
