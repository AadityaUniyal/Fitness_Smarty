"""Body model: track fat mass, lean mass and the real energy balance from a person's own logs.

Design: docs/ROADMAP_DESIGN.md, section 4. Evaluation: eval/ROADMAP_PROTOCOL.md.

State, per day::

    x = [FM, FFM, b, water]

* ``FM`` fat mass and ``FFM`` fat-free (lean) mass, kg.
* ``b`` kcal/day: real expenditure minus the Mifflin-St Jeor formula, **plus** the person's typical logging error.
  From weight alone the two cannot be told apart (both show up as "eats X by the log, weight moves as if the
  balance were Y"), so the model estimates their combined effect and claims nothing about either part.
* ``water`` kg: day-to-day scale noise, persistent from one day to the next (AR(1)), as in coach/trend.py.

How the body changes (process model)
------------------------------------
Energy balance ``E = intake - (formula TDEE + b)``. The weight change it causes is split between fat and lean
tissue with Forbes' rule as written by Hall (Br J Nutr 2007): the lean share of a change is ``p = C / (C + FM)``,
``C ≈ 10.4 kg``, with ~9,440 kcal per kg of fat and ~1,816 per kg of lean tissue (Hall, Int J Obes 2008). Leaner
people lose more lean tissue in a deficit and gain more in a surplus.

Resistance training changes the split through one uncertain parameter ``theta`` in [0, 1] and the share of the
program done in the last week, ``T`` in [0, 1]:

* in a deficit the lean share of the loss shrinks: ``p' = p * (1 - 0.8 * theta * T)``;
* at any balance, training adds lean tissue paid for by fat (energy-neutral), at up to the realistic lean-gain
  rate for the person's experience, scaled down in a deficit: ``g = theta * T * cap * clip(0.5 + E/1000, 0, 1)``;
* total lean gain never exceeds ``cap``; any excess energy goes to fat.

``theta``, the 0.8 and the lean-gain caps are *app defaults* (labelled assumptions), not measured constants. The
evaluation tests how much the results move when the simulated truth differs from them.

What is observed
----------------
* Scale weight: ``FM + FFM + water``.
* Optional waist and neck (and hip for women): the US Navy formula gives body fat, ``FM / (FM + FFM)``, with a
  wide noise (3.5 points), since home tape measuring is rough.

The model is nonlinear (Forbes' split depends on FM), so an unscented Kalman filter (Julier and Uhlmann, Proc IEEE
2004) runs over days. Plain numpy; microseconds per day.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

import numpy as np

from .profile import ACTIVITY_FACTORS, PRIOR_REL_SD, Profile, Sex

Experience = Literal["beginner", "intermediate", "advanced"]
BodyType = Literal["lean", "average", "soft"]

FORBES_C = 10.4
RHO_FAT = 9440.0
RHO_LEAN = 1816.0
DEFICIT_LEAN_PROTECTION = 0.8
# Realistic lean gain with good training and enough food, kg a month (app defaults, labelled assumptions).
LEAN_CAP_KG_PER_MONTH: dict[str, float] = {"beginner": 1.0, "intermediate": 0.5, "advanced": 0.25}
THETA_MEAN = 0.5
THETA_SD = 0.25

# Filter noise. Tuned on development seeds only (eval/ROADMAP_PROTOCOL.md).
WATER_SD_KG = 0.6
WATER_PHI = 0.7
SCALE_SD_KG = 0.05
NAVY_SD = 0.035
B_DRIFT_SD = 12.0  # kcal/day per day: how fast b may wander (activity, logging habits)
LOGGED_INTAKE_REL_SD = 0.10  # kept after eval/INTAKE_UNCERTAINTY_PROTOCOL.md (see its Deviations)
MISSING_INTAKE_SD = 500.0
START_BF_SD = 0.05
START_WEIGHT_SD = 0.4
MIN_FM_KG = 2.0
IMPUTE_WINDOW_DAYS = 14

# Starting body fat from a plain body-type answer: shift from the BMI estimate, percentage points.
BODY_TYPE_SHIFT: dict[str, float] = {"lean": -0.05, "average": 0.0, "soft": 0.05}


def deurenberg_body_fat(sex: Sex, age: int, height_cm: float, weight_kg: float) -> float:
    """Body fat from BMI, age and sex (Deurenberg, Weststrate and Seidell, Br J Nutr 1991): a population estimate.

    ``BF% = 1.2 BMI + 0.23 age - 10.8 sex - 5.4`` with sex 1 for men, 0 for women. Typically several points off for
    one person, which is why it only seeds the filter."""
    bmi = weight_kg / (height_cm / 100.0) ** 2
    percent = 1.2 * bmi + 0.23 * age - 10.8 * (1 if sex == "male" else 0) - 5.4
    return min(max(percent / 100.0, 0.04), 0.60)


def navy_body_fat(
    sex: Sex, height_cm: float, waist_cm: float, neck_cm: float, hip_cm: float | None = None
) -> float | None:
    """US Navy circumference equations (Hodgdon and Beckett 1984), in the common metric form.

    Men: waist and neck. Women: waist, neck and hip. Returns None when the measurements cannot be used (for example
    a neck larger than the waist)."""
    if sex == "male":
        span = waist_cm - neck_cm
        if span <= 0:
            return None
        density = 1.0324 - 0.19077 * math.log10(span) + 0.15456 * math.log10(height_cm)
    else:
        if hip_cm is None:
            return None
        span = waist_cm + hip_cm - neck_cm
        if span <= 0:
            return None
        density = 1.29579 - 0.35004 * math.log10(span) + 0.22100 * math.log10(height_cm)
    percent = 495.0 / density - 450.0
    if not 2.0 <= percent <= 65.0:
        return None
    return percent / 100.0


def formula_tdee(profile: Profile, weight_kg: np.ndarray | float) -> np.ndarray | float:
    """Mifflin-St Jeor resting rate times the activity factor, at the given weight (vectorised)."""
    sex_offset = 5.0 if profile.sex == "male" else -161.0
    bmr = 10.0 * weight_kg + 6.25 * profile.height_cm - 5.0 * profile.age + sex_offset
    return bmr * ACTIVITY_FACTORS[profile.activity]


def lean_cap_per_day(experience: str) -> float:
    return LEAN_CAP_KG_PER_MONTH.get(experience, LEAN_CAP_KG_PER_MONTH["beginner"]) / 30.4


def partition(
    fm: np.ndarray,
    ffm: np.ndarray,
    energy: np.ndarray,
    training: np.ndarray | float,
    theta: np.ndarray | float,
    cap: np.ndarray | float,
    days: float = 1.0,
    c: np.ndarray | float = FORBES_C,
    rho_fat: np.ndarray | float = RHO_FAT,
    rho_lean: np.ndarray | float = RHO_LEAN,
) -> tuple[np.ndarray, np.ndarray]:
    """New (FM, FFM) after ``days`` at a daily energy balance ``energy`` (kcal/day). Vectorised over any shape.

    Exactly conserves energy: ``dFM * rho_fat + dFFM * rho_lean == energy * days`` (tested)."""
    fm = np.asarray(fm, dtype=float)
    energy = np.asarray(energy, dtype=float)
    p = c / (c + np.maximum(fm, MIN_FM_KG))
    p = np.where(energy < 0, p * (1.0 - DEFICIT_LEAN_PROTECTION * theta * training), p)
    denom = p * rho_lean + (1.0 - p) * rho_fat
    d_weight = energy * days / denom
    d_ffm = p * d_weight
    d_fm = (1.0 - p) * d_weight
    drive = theta * training * cap * days * np.clip(0.5 + energy / 1000.0, 0.0, 1.0)
    d_ffm = d_ffm + drive
    d_fm = d_fm - drive * rho_lean / rho_fat
    excess = np.maximum(d_ffm - cap * days, 0.0)
    d_ffm = d_ffm - excess
    d_fm = d_fm + excess * rho_lean / rho_fat
    new_fm = np.maximum(fm + d_fm, MIN_FM_KG)
    return new_fm, np.asarray(ffm, dtype=float) + d_ffm


def energy_per_kg(fm: float, energy_sign: float, training: float = 0.0, theta: float = THETA_MEAN) -> float:
    """kcal per kg of weight change at this body fat, from Forbes' split (ignores the training drive).

    Used to turn a planned weekly rate into a daily calorie gap, instead of the flat 7,700 kcal/kg rule."""
    p = FORBES_C / (FORBES_C + max(fm, MIN_FM_KG))
    if energy_sign < 0:
        p *= 1.0 - DEFICIT_LEAN_PROTECTION * theta * training
    return p * RHO_LEAN + (1.0 - p) * RHO_FAT


@dataclass(frozen=True)
class BodyEstimate:
    """The filter's view on ``as_of``. Masses in kg, energies in kcal/day, shares 0-1."""

    as_of: date
    fm: float
    ffm: float
    b: float
    cov: tuple[tuple[float, ...], ...]  # 4 x 4, state order [FM, FFM, b, water]
    tdee: float
    tdee_sd: float
    weigh_ins: int
    logged_days: int
    measurements: int

    @property
    def weight(self) -> float:
        return self.fm + self.ffm

    @property
    def body_fat(self) -> float:
        return self.fm / self.weight

    @property
    def body_fat_sd(self) -> float:
        """Delta-method standard deviation of FM / (FM + FFM)."""
        w = self.weight
        grad = np.array([self.ffm / w**2, -self.fm / w**2])
        cov = np.array(self.cov)[:2, :2]
        return float(math.sqrt(max(grad @ cov @ grad, 0.0)))

    @property
    def fm_sd(self) -> float:
        return math.sqrt(max(self.cov[0][0], 0.0))

    @property
    def ffm_sd(self) -> float:
        return math.sqrt(max(self.cov[1][1], 0.0))

    @property
    def b_sd(self) -> float:
        return math.sqrt(max(self.cov[2][2], 0.0))


class BodyFilter:
    """Unscented Kalman filter over days. Call :meth:`advance` once per day, in order."""

    N = 4

    def __init__(
        self,
        profile: Profile,
        start: date,
        start_weight: float,
        start_body_fat: float | None = None,
        start_body_fat_sd: float = START_BF_SD,
        experience: str = "beginner",
        theta: float = THETA_MEAN,
    ) -> None:
        self.profile = profile
        self.day = start
        self.cap = lean_cap_per_day(experience)
        self.theta = theta
        bf = (
            start_body_fat
            if start_body_fat is not None
            else deurenberg_body_fat(profile.sex, profile.age, profile.height_cm, start_weight)
        )
        fm = bf * start_weight
        s2 = (start_body_fat_sd * start_weight) ** 2
        v = START_WEIGHT_SD**2 / 4  # so that var(FM + FFM) = START_WEIGHT_SD ** 2
        b_sd = PRIOR_REL_SD * float(formula_tdee(profile, start_weight))
        self.x = np.array([fm, start_weight - fm, 0.0, 0.0])
        self.P = np.array(
            [
                [s2 + v, -s2 + v, 0.0, 0.0],
                [-s2 + v, s2 + v, 0.0, 0.0],
                [0.0, 0.0, b_sd**2, 0.0],
                [0.0, 0.0, 0.0, WATER_SD_KG**2],
            ]
        )
        self.weigh_ins = 0
        self.logged_days = 0
        self.measurements = 0
        self._recent_intake: list[tuple[date, float]] = []
        # Merwe scaled sigma points: alpha 1, beta 2, kappa 0.
        n = self.N
        lam = 0.0
        self._scale = math.sqrt(n + lam)
        self._wm = np.full(2 * n + 1, 1.0 / (2 * (n + lam)))
        self._wc = self._wm.copy()
        self._wm[0] = lam / (n + lam)
        self._wc[0] = lam / (n + lam) + 2.0

    # --- one day ---------------------------------------------------------------------------------------------
    def advance(
        self,
        intake: float | None,
        weight: float | None = None,
        body_fat: float | None = None,
        training: float = 0.0,
        intake_sd: float | None = None,
    ) -> None:
        """Move the state through ``self.day`` (eating ``intake`` by the log), then use that day's observations.
        ``intake_sd`` is the logged day's own spread in kcal; without it the day counts as accurate to
        LOGGED_INTAKE_REL_SD."""
        if intake is not None:
            self.logged_days += 1
            self._recent_intake.append((self.day, intake))
            energy_sd = LOGGED_INTAKE_REL_SD * intake if intake_sd is None else intake_sd
            eaten = intake
        else:
            cutoff = self.day - timedelta(days=IMPUTE_WINDOW_DAYS)
            recent = [v for d, v in self._recent_intake if d > cutoff]
            if recent:
                eaten = sum(recent) / len(recent)
            else:
                # Nothing logged yet: assume the person eats what keeps them where the model thinks they are.
                eaten = float(formula_tdee(self.profile, self.x[0] + self.x[1])) + self.x[2]
            energy_sd = MISSING_INTAKE_SD
        self._recent_intake = [(d, v) for d, v in self._recent_intake if d > self.day - timedelta(IMPUTE_WINDOW_DAYS)]
        self._predict(eaten, energy_sd, training)
        if weight is not None:
            self.weigh_ins += 1
            self._update(lambda s: s[:, 0] + s[:, 1] + s[:, 3], weight, SCALE_SD_KG**2)
        if body_fat is not None:
            self.measurements += 1
            self._update(lambda s: s[:, 0] / (s[:, 0] + s[:, 1]), body_fat, NAVY_SD**2)
        self.day += timedelta(days=1)

    def estimate(self) -> BodyEstimate:
        fm, ffm, b, _ = (float(v) for v in self.x)
        weight = fm + ffm
        tdee = float(formula_tdee(self.profile, weight)) + b
        # The formula part moves with weight (10 kcal per kg x activity); b carries the rest.
        slope = 10.0 * ACTIVITY_FACTORS[self.profile.activity]
        g = np.array([slope, slope, 1.0, 0.0])
        tdee_sd = float(math.sqrt(max(g @ self.P @ g, 0.0)))
        return BodyEstimate(
            as_of=self.day - timedelta(days=1),
            fm=fm,
            ffm=ffm,
            b=b,
            cov=tuple(tuple(float(v) for v in row) for row in self.P),
            tdee=tdee,
            tdee_sd=tdee_sd,
            weigh_ins=self.weigh_ins,
            logged_days=self.logged_days,
            measurements=self.measurements,
        )

    # --- UKF internals ---------------------------------------------------------------------------------------
    def _sigma(self) -> np.ndarray:
        n = self.N
        P = 0.5 * (self.P + self.P.T)
        try:
            root = np.linalg.cholesky(P + 1e-9 * np.eye(n))
        except np.linalg.LinAlgError:
            vals, vecs = np.linalg.eigh(P)
            root = vecs @ np.diag(np.sqrt(np.clip(vals, 1e-9, None)))
        pts = np.empty((2 * n + 1, n))
        pts[0] = self.x
        for i in range(n):
            pts[1 + i] = self.x + self._scale * root[:, i]
            pts[1 + n + i] = self.x - self._scale * root[:, i]
        return pts

    def _predict(self, eaten: float, energy_sd: float, training: float) -> None:
        s = self._sigma()
        fm, ffm, b, water = s[:, 0], s[:, 1], s[:, 2], s[:, 3]
        energy = eaten - (formula_tdee(self.profile, fm + ffm) + b)
        new_fm, new_ffm = partition(fm, ffm, energy, training, self.theta, self.cap)
        prop = np.column_stack([new_fm, new_ffm, b, WATER_PHI * water])
        x = self._wm @ prop
        d = prop - x
        P = (self._wc[:, None] * d).T @ d
        # Process noise: uncertain intake (split like a weight change at the current body fat), the uncertain
        # training effect on lean mass, drift in b, and new water.
        p = FORBES_C / (FORBES_C + max(x[0], MIN_FM_KG))
        denom = p * RHO_LEAN + (1 - p) * RHO_FAT
        dw_sd = energy_sd / denom
        lean_extra = THETA_SD * training * self.cap
        Q = np.zeros((4, 4))
        Q[0, 0] = ((1 - p) * dw_sd) ** 2 + (lean_extra * RHO_LEAN / RHO_FAT) ** 2
        Q[1, 1] = (p * dw_sd) ** 2 + lean_extra**2
        Q[0, 1] = Q[1, 0] = (1 - p) * p * dw_sd**2 - lean_extra**2 * RHO_LEAN / RHO_FAT
        Q[2, 2] = B_DRIFT_SD**2
        Q[3, 3] = WATER_SD_KG**2 * (1 - WATER_PHI**2)
        self.x = x
        self.P = P + Q

    def _update(self, h, z: float, r: float) -> None:
        s = self._sigma()
        zs = h(s)
        z_mean = float(self._wm @ zs)
        dz = zs - z_mean
        dx = s - self.x
        s_zz = float(self._wc @ (dz * dz)) + r
        p_xz = (self._wc[:, None] * dx).T @ dz
        k = p_xz / s_zz
        self.x = self.x + k * (z - z_mean)
        self.P = self.P - np.outer(k, k) * s_zz
        self.x[0] = max(self.x[0], MIN_FM_KG)


def estimate_body(
    profile: Profile,
    start: date,
    start_weight: float,
    as_of: date,
    intakes: Mapping[date, float],
    weights: Mapping[date, float],
    body_fat_readings: Mapping[date, float] | None = None,
    training: Mapping[date, float] | None = None,
    start_body_fat: float | None = None,
    start_body_fat_sd: float = START_BF_SD,
    experience: str = "beginner",
    intake_sds: Mapping[date, float] | None = None,
) -> BodyEstimate:
    """Run the filter from ``start`` through ``as_of`` (inclusive) over a person's logs."""
    f = BodyFilter(profile, start, start_weight, start_body_fat, start_body_fat_sd, experience)
    readings = body_fat_readings or {}
    training = training or {}
    sds = intake_sds or {}
    day = start
    while day <= as_of:
        f.advance(intakes.get(day), weights.get(day), readings.get(day), training.get(day, 0.0), sds.get(day))
        day += timedelta(days=1)
    return f.estimate()
