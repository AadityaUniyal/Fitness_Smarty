"""Adaptive calorie coach: estimate real energy expenditure from a user's own logs.

Pure standard-library Python. Typical use::

    estimate = estimate_expenditure(profile, intakes, weights, as_of=yesterday)
    target = compute_target(profile, goal, estimate, previous_calories=last_week)
"""

from .expenditure import ExpenditureEstimate, estimate_expenditure
from .kalman import estimate_expenditure_kalman
from .policies import (
    Policy,
    PolicyContext,
    adaptive_policy,
    make_adaptive_policy,
    profile_with_current_weight,
    static_formula_policy,
    weekly_formula_policy,
)
from .profile import ACTIVITY_FACTORS, Profile, bmr_mifflin_st_jeor, prior_tdee
from .simulate import SimResult, SimUser, demo_history, sample_user, simulate_user
from .targets import Goal, WeeklyTarget, compute_target
from .trend import weight_trend

__all__ = [
    "ACTIVITY_FACTORS",
    "ExpenditureEstimate",
    "Goal",
    "Policy",
    "PolicyContext",
    "Profile",
    "SimResult",
    "SimUser",
    "WeeklyTarget",
    "adaptive_policy",
    "bmr_mifflin_st_jeor",
    "compute_target",
    "demo_history",
    "estimate_expenditure",
    "estimate_expenditure_kalman",
    "make_adaptive_policy",
    "profile_with_current_weight",
    "prior_tdee",
    "sample_user",
    "simulate_user",
    "static_formula_policy",
    "weekly_formula_policy",
    "weight_trend",
]
