"""User profile and the formula-based ("prior") estimate of daily energy expenditure.

The formula estimate is only a starting point. Mifflin-St Jeor predicts *resting*
expenditure from body size, and multiplying by an activity factor turns that into
total daily expenditure (TDEE). Both steps carry real error for an individual:

* resting expenditure varies between people of identical age, height and weight
  (body composition, genetics), so any population equation is off for many users;
* activity level is self-reported and coarse (five buckets), and people commonly
  misjudge how active they are.

We therefore attach an explicit uncertainty to the formula (see ``PRIOR_REL_SD``) so the
adaptive estimator in :mod:`app.coach.expenditure` knows how much to trust it relative
to the user's own data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Sex = Literal["male", "female"]
ActivityLevel = Literal["sedentary", "light", "moderate", "active", "very_active"]

ACTIVITY_FACTORS: dict[str, float] = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "very_active": 1.9,
}

# Relative standard deviation of the formula TDEE for one individual. 12% is a deliberate
# judgement call inside the commonly quoted 10-15% band: the resting-rate equation alone
# is typically within about +/-10% for most adults, and the self-reported activity factor
# adds error on top (adjacent buckets differ by ~11-13%). Too small a value would make the
# coach ignore a user's real data; too large would let a few noisy weigh-ins dominate.
PRIOR_REL_SD = 0.12


@dataclass(frozen=True)
class Profile:
    """What the user tells us about themselves. ``weight_kg`` should be their current weight."""

    sex: Sex
    age: int
    height_cm: float
    weight_kg: float
    activity: ActivityLevel


def bmr_mifflin_st_jeor(p: Profile) -> float:
    """Resting energy expenditure in kcal/day (Mifflin-St Jeor, 1990).

    ``10*weight_kg + 6.25*height_cm - 5*age + 5`` for men, ``... - 161`` for women.
    """
    sex_offset = 5.0 if p.sex == "male" else -161.0
    return 10.0 * p.weight_kg + 6.25 * p.height_cm - 5.0 * p.age + sex_offset


def prior_tdee(p: Profile) -> tuple[float, float]:
    """Formula TDEE (BMR x activity factor) and its standard deviation, both in kcal/day."""
    mean = bmr_mifflin_st_jeor(p) * ACTIVITY_FACTORS[p.activity]
    return mean, PRIOR_REL_SD * mean
