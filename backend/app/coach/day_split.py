"""Training-day and rest-day targets: carbohydrate moves to the days you train, and the week's total stays the same.

Why: glycogen used in a session is refilled from carbohydrate, so more of it on training days and less on rest
days supports training without changing the weekly energy balance that drives weight change. Protein and fat
stay the same every day. The size is an app default, not a clinical rule:

* Training days get up to 10% more calories, all as carbohydrate.
* Rest days give back exactly what training days got, so the week's calories and carbohydrate are unchanged
  (to the gram).
* A rest day never drops more than 10% of calories, never below the calorie floor (1200 women / 1500 men), and
  keeps at least half of its carbohydrate. If any of these binds, the training-day boost shrinks to match.
* With 0 or 7 training days there is nothing to move.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .targets import KCAL_PER_G_CARB, MIN_CALORIES

MAX_SHIFT_SHARE = 0.10
MIN_REST_CARB_SHARE = 0.5

DayKind = Literal["training", "rest", "even"]


@dataclass(frozen=True)
class DayTarget:
    kind: DayKind
    calories: int
    carbs_g: int
    delta_kcal: int  # versus the week's even daily target


def split_week(calories: int, carbs_g: int, training_weekdays: set[int], sex: str) -> dict[int, DayTarget]:
    """Targets for each weekday (0 = Monday) from the week's even daily ``calories`` and ``carbs_g``."""
    n = len({d for d in training_weekdays if 0 <= d <= 6})
    even = {d: DayTarget("even", calories, carbs_g, 0) for d in range(7)}
    if n in (0, 7) or carbs_g <= 0:
        return even
    rest_days = 7 - n
    # Largest carbohydrate cut one rest day may take, in grams.
    floor = MIN_CALORIES.get(sex, 1500)
    cut_cap = int(
        min(
            MAX_SHIFT_SHARE * calories / KCAL_PER_G_CARB,
            (1 - MIN_REST_CARB_SHARE) * carbs_g,
            max(calories - floor, 0) / KCAL_PER_G_CARB,
        )
    )
    # up * n <= cut_cap * rest_days, so no rest day's whole-gram cut goes past cut_cap.
    up = min(int(MAX_SHIFT_SHARE * calories / KCAL_PER_G_CARB), cut_cap * rest_days // n)
    if up <= 0:
        return even
    # Hand the n * up grams back across rest days in whole grams; earlier rest days take any remainder.
    total = up * n
    base, extra = divmod(total, rest_days)
    out: dict[int, DayTarget] = {}
    rest_seen = 0
    for d in range(7):
        if d in training_weekdays:
            out[d] = DayTarget("training", calories + up * KCAL_PER_G_CARB, carbs_g + up, up * KCAL_PER_G_CARB)
        else:
            cut = base + (1 if rest_seen < extra else 0)
            rest_seen += 1
            out[d] = DayTarget("rest", calories - cut * KCAL_PER_G_CARB, carbs_g - cut, -cut * KCAL_PER_G_CARB)
    return out
