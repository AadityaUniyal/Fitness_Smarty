"""Turn an expenditure estimate and a goal into a weekly calorie and macro target.

Every rule below is a conservative app default drawn from common coaching guidance, not
medical advice and not a clinical standard:

* **Rate caps.** Weight loss is capped at 1% of body weight per week and gain at 0.5%,
  because faster rates make muscle loss (or fat gain) and burnout more likely.
* **Calorie floor.** Never below ``max(1200 women / 1500 men, 75% of estimated expenditure)``,
  i.e. the deficit is at most 25% of what the user burns. Both terms are in the same units
  as the user's logging (the estimate is calibrated to their logs), unlike a resting-burn
  (BMR) floor, which mixes true and logged calories. An earlier BMR floor blocked progress
  for most simulated loss-goal users (see eval/results/coach_eval.md).
* **Smoothing.** Week-to-week changes are limited to ``max_weekly_change`` kcal so the
  target does not chase noise and stays easy to follow. The floor overrides smoothing.
* **Macros.** Protein 1.6 g per kg of a reference weight (within the 1.6-2.2 g/kg range often
  recommended for preserving muscle, so no extra cap is applied), fat 25% of calories,
  carbohydrate fills the remainder. The reference weight is the person's weight, or the weight
  at BMI 25 for their height if that is lower: protein needs follow lean mass more than total
  weight, so per kg of total weight they overstate it for heavier people. This is an app
  default, not a clinical rule. Protein is also capped at 35% of calories so that carbohydrate
  never goes negative near the calorie floor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from .expenditure import ExpenditureEstimate
from .profile import Profile

GoalKind = Literal["lose", "maintain", "gain"]

MAX_LOSS_FRACTION_PER_WEEK = 0.01
MAX_GAIN_FRACTION_PER_WEEK = 0.005
MIN_CALORIES = {"female": 1200, "male": 1500}
PROTEIN_G_PER_KG = 1.6
REFERENCE_BMI = 25.0
FAT_CALORIE_SHARE = 0.25
MAX_DEFICIT_SHARE = 0.25
MAX_PROTEIN_CALORIE_SHARE = 0.35
KCAL_PER_G_PROTEIN = 4
KCAL_PER_G_CARB = 4
KCAL_PER_G_FAT = 9


@dataclass(frozen=True)
class Goal:
    """``rate_kg_per_week`` is a non-negative magnitude; ignored when kind is 'maintain'."""

    kind: GoalKind
    rate_kg_per_week: float


@dataclass
class WeeklyTarget:
    """A week's daily targets.

    Rates are *signed* (negative = losing weight). ``was_clamped`` means the requested rate
    exceeded the safety cap; ``hit_floor`` means the calorie floor raised the target (an
    addition to the original spec, needed to report how often the floor binds).
    """

    calories: int
    protein_g: int
    carbs_g: int
    fat_g: int
    goal_rate_kg_per_week: float
    applied_rate_kg_per_week: float
    was_clamped: bool
    was_smoothed: bool
    hit_floor: bool
    reasons: list[str]


def compute_target(
    profile: Profile,
    goal: Goal,
    estimate: ExpenditureEstimate,
    previous_calories: int | None = None,
    max_weekly_change: int = 150,
    kcal_per_kg: float = 7700.0,
    protein_g_per_kg: float = PROTEIN_G_PER_KG,
) -> WeeklyTarget:
    """Daily calorie and macro targets for the coming week, with plain-English reasons."""
    if goal.rate_kg_per_week < 0:
        raise ValueError("Goal.rate_kg_per_week must be a non-negative magnitude")
    reasons = [_expenditure_reason(estimate)]

    goal_rate = _signed_rate(goal)
    applied_rate, was_clamped = _cap_rate(goal_rate, profile.weight_kg)
    if was_clamped:
        reasons.append(_clamp_reason(goal, applied_rate, profile.weight_kg))

    daily_delta = applied_rate * kcal_per_kg / 7.0
    reasons.append(_delta_reason(goal.kind, applied_rate, daily_delta, kcal_per_kg))
    calories = estimate.tdee + daily_delta

    was_smoothed = False
    if previous_calories is not None and abs(calories - previous_calories) > max_weekly_change:
        calories = previous_calories + math.copysign(max_weekly_change, calories - previous_calories)
        was_smoothed = True
        reasons.append(
            f"We limited the change from last week's {previous_calories:,} kcal to "
            f"{max_weekly_change} kcal so adjustments stay gradual."
        )

    rounded = int(round(calories, -1))
    floor = max(MIN_CALORIES[profile.sex], (1 - MAX_DEFICIT_SHARE) * estimate.tdee)
    hit_floor = rounded < floor
    if hit_floor:
        rounded = int(math.ceil(floor / 10.0) * 10)
        reasons.append(
            f"We raised the target to {rounded:,} kcal: we never go below "
            f"{MIN_CALORIES[profile.sex]:,} kcal or cut more than {MAX_DEFICIT_SHARE:.0%} "
            f"below what you burn, so progress may be slower than requested."
        )

    protein_g, carbs_g, fat_g = _macros(rounded, profile.weight_kg, profile.height_cm, protein_g_per_kg)
    reference = reference_weight(profile.weight_kg, profile.height_cm)
    per = (
        "of body weight"
        if reference >= profile.weight_kg
        else f"of {reference:.0f} kg, the weight at BMI {REFERENCE_BMI:g} for your height, since protein needs "
        "follow lean mass more than total weight"
    )
    reasons.append(
        f"Protein is {protein_g} g ({protein_g_per_kg:g} g per kg {per}), fat is "
        f"{fat_g} g (~{FAT_CALORIE_SHARE:.0%} of calories), and carbs fill the rest "
        f"({carbs_g} g)."
    )
    return WeeklyTarget(
        calories=rounded,
        protein_g=protein_g,
        carbs_g=carbs_g,
        fat_g=fat_g,
        goal_rate_kg_per_week=goal_rate,
        applied_rate_kg_per_week=applied_rate,
        was_clamped=was_clamped,
        was_smoothed=was_smoothed,
        hit_floor=hit_floor,
        reasons=reasons,
    )


def life_stage_target(
    profile: Profile,
    formula_tdee: float,
    energy_kcal: int,
    protein_extra_g: float,
    stage_label: str,
    weight_note: str,
    protein_rda_g_per_kg: float = 0.83,
) -> WeeklyTarget:
    """Pregnancy or breastfeeding (see app.her.life_stage): the formula estimate plus ICMR-NIN's addition.

    No deficit or surplus, no adaptive estimate, no smoothing or floor (the target is never below the formula).
    Protein is ICMR-NIN's RDA (0.83 g/kg) plus the stage's addition. The app's usual 1.6 g/kg is meant to protect
    muscle during a deficit, and there is no deficit here."""
    calories = int(round(formula_tdee + energy_kcal, -1))
    protein_g = int(math.ceil(protein_rda_g_per_kg * profile.weight_kg + protein_extra_g))
    fat_g = int(round(FAT_CALORIE_SHARE * calories / KCAL_PER_G_FAT))
    carbs_g = max(0, int(round((calories - protein_g * KCAL_PER_G_PROTEIN - fat_g * KCAL_PER_G_FAT) / KCAL_PER_G_CARB)))
    reasons = [
        f"{stage_label}: Smarty doesn't set a weight-loss or weight-gain target now.",
        f"Your formula estimate is {formula_tdee:,.0f} kcal a day ({weight_note}); ICMR-NIN 2020 adds "
        f"{energy_kcal} kcal a day at this stage, so your target is {calories:,} kcal.",
        "Your logged weight isn't used to adjust this, because weight changes in pregnancy and after birth "
        "aren't a simple calorie balance. Your doctor's advice on weight gain comes first.",
        f"Protein is {protein_g} g: ICMR-NIN's {protein_rda_g_per_kg} g per kg plus {protein_extra_g:g} g "
        f"for this stage. Fat is {fat_g} g and carbs fill the rest ({carbs_g} g).",
    ]
    return WeeklyTarget(
        calories=calories,
        protein_g=protein_g,
        carbs_g=carbs_g,
        fat_g=fat_g,
        goal_rate_kg_per_week=0.0,
        applied_rate_kg_per_week=0.0,
        was_clamped=False,
        was_smoothed=False,
        hit_floor=False,
        reasons=reasons,
    )


def _signed_rate(goal: Goal) -> float:
    if goal.kind == "lose":
        return -goal.rate_kg_per_week
    if goal.kind == "gain":
        return goal.rate_kg_per_week
    return 0.0


def _cap_rate(rate: float, weight_kg: float) -> tuple[float, bool]:
    """Apply the loss/gain rate caps; returns (applied rate, whether it was clamped)."""
    if rate < 0:
        cap = MAX_LOSS_FRACTION_PER_WEEK * weight_kg
        return (-cap, True) if -rate > cap else (rate, False)
    cap = MAX_GAIN_FRACTION_PER_WEEK * weight_kg
    return (cap, True) if rate > cap else (rate, False)


def reference_weight(weight_kg: float, height_cm: float | None) -> float:
    """Weight that protein is based on: the person's weight, or the weight at BMI 25 for their height if lower."""
    if not height_cm:
        return weight_kg
    return min(weight_kg, REFERENCE_BMI * (height_cm / 100) ** 2)


def _macros(
    calories: int, weight_kg: float, height_cm: float | None = None, protein_g_per_kg: float = PROTEIN_G_PER_KG
) -> tuple[int, int, int]:
    """Protein, carbs, fat in grams. Carbs absorb rounding so the 4/4/9 sum stays close."""
    reference = reference_weight(weight_kg, height_cm)
    protein_g = round(min(protein_g_per_kg * reference, MAX_PROTEIN_CALORIE_SHARE * calories / KCAL_PER_G_PROTEIN))
    fat_g = round(FAT_CALORIE_SHARE * calories / KCAL_PER_G_FAT)
    remaining = calories - protein_g * KCAL_PER_G_PROTEIN - fat_g * KCAL_PER_G_FAT
    carbs_g = max(0, round(remaining / KCAL_PER_G_CARB))
    return protein_g, carbs_g, fat_g


def _expenditure_reason(estimate: ExpenditureEstimate) -> str:
    source = (
        "from your food logs and weigh-ins"
        if estimate.data_tdee is not None
        else "from the standard formula, until you have more logs and weigh-ins"
    )
    return f"We estimate you burn about {round(estimate.tdee, -1):,.0f} kcal/day ({source})."


def _clamp_reason(goal: Goal, applied_rate: float, weight_kg: float) -> str:
    share = MAX_LOSS_FRACTION_PER_WEEK if goal.kind == "lose" else MAX_GAIN_FRACTION_PER_WEEK
    verb = "loss" if goal.kind == "lose" else "gain"
    return (
        f"You asked for {goal.rate_kg_per_week:.2f} kg/week, but we cap weight {verb} at "
        f"{share:.1%} of body weight ({abs(applied_rate):.2f} kg/week at {weight_kg:.1f} kg) "
        "to keep it sustainable."
    )


def _delta_reason(kind: GoalKind, rate: float, daily_delta: float, kcal_per_kg: float) -> str:
    if kind == "maintain" or rate == 0:
        return "To maintain your weight, the target matches your estimated burn."
    verb, gap = ("lose", "deficit") if rate < 0 else ("gain", "surplus")
    return (
        f"To {verb} {abs(rate):.2f} kg/week you need a {gap} of about "
        f"{abs(daily_delta):,.0f} kcal/day ({abs(rate):.2f} kg x {kcal_per_kg:,.0f} kcal/kg "
        "/ 7 days; kcal per kg is a rule of thumb, so we keep checking against your weigh-ins)."
    )
