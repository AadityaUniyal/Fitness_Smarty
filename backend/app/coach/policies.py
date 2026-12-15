"""Weekly target-setting policies: the adaptive coach, two formula-only baselines and a weight-only controller.

A policy sees only what the user has *logged* so far (never the simulator's hidden
truth) and returns next week's :class:`WeeklyTarget`. They are shared by the simulator's
demo history and by the offline evaluation in ``eval/run_coach_eval.py``.

The coach and the formula baselines go through :func:`compute_target`, so rate caps, the calorie floor and
macro rules are identical; they differ only in which expenditure estimate they feed it. The weight-only
controller (:func:`make_weight_feedback_policy`) is a different kind of baseline: it never reads the food log.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta

from .expenditure import ExpenditureEstimate, estimate_expenditure
from .profile import Profile
from .targets import MAX_DEFICIT_SHARE, MIN_CALORIES, Goal, WeeklyTarget, compute_target
from .trend import weight_trend


@dataclass(frozen=True)
class PolicyContext:
    """Information available when setting the target at the start of a week."""

    week: int
    today: date
    profile: Profile
    goal: Goal
    intakes: Mapping[date, float]
    weights: Mapping[date, float]
    previous: WeeklyTarget | None


Policy = Callable[[PolicyContext], WeeklyTarget]
Estimator = Callable[..., ExpenditureEstimate]


def profile_with_current_weight(profile: Profile, weights: Mapping[date, float]) -> Profile:
    """Profile updated to the latest trend weight (or unchanged if there are no weigh-ins)."""
    trend = weight_trend(weights)
    return replace(profile, weight_kg=trend[-1][1]) if trend else profile


def static_formula_policy(ctx: PolicyContext) -> WeeklyTarget:
    """Baseline A: formula target computed once at sign-up and never changed."""
    if ctx.previous is not None:
        return ctx.previous
    estimate = estimate_expenditure(ctx.profile, {}, {}, as_of=ctx.today)
    return compute_target(ctx.profile, ctx.goal, estimate)


def weekly_formula_policy(ctx: PolicyContext) -> WeeklyTarget:
    """Baseline B: formula target recomputed weekly from the current trend weight."""
    profile = profile_with_current_weight(ctx.profile, ctx.weights)
    estimate = estimate_expenditure(profile, {}, {}, as_of=ctx.today)
    return compute_target(profile, ctx.goal, estimate, previous_calories=_previous(ctx))


def make_adaptive_policy(window_days: int = 28, estimator: Estimator = estimate_expenditure) -> Policy:
    """The adaptive coach: data-driven expenditure estimate, then the same target rules.

    ``window_days`` trades responsiveness (short) against noise (long); the evaluation
    reports both the 28-day default and a 42-day variant. ``estimator`` is any function with
    the signature of :func:`estimate_expenditure` (the evaluation compares the regression
    estimator with the Kalman filter in :mod:`app.coach.kalman`).
    """

    def policy(ctx: PolicyContext) -> WeeklyTarget:
        profile = profile_with_current_weight(ctx.profile, ctx.weights)
        estimate = estimator(
            profile,
            ctx.intakes,
            ctx.weights,
            as_of=ctx.today - timedelta(days=1),
            window_days=window_days,
        )
        return compute_target(profile, ctx.goal, estimate, previous_calories=_previous(ctx))

    return policy


adaptive_policy: Policy = make_adaptive_policy()


def make_weight_feedback_policy(gain: float = 0.5, window_days: int = 21, deficit_floor: bool = False) -> Policy:
    """Baseline C: a proportional controller that sees only weigh-ins, never the food log.

    It starts from the static formula target and, from week 2, moves last week's calories by
    ``gain * (goal rate - observed rate) * 7700 / 7`` kcal a day, where the observed rate is the least-squares
    slope of the last ``window_days`` of weigh-ins. The change is capped at the coach's 150 kcal a week. The floor
    is 1,200 / 1,500 kcal, plus, with ``deficit_floor``, the coach's 25%-deficit rule applied to the formula burn.

    It exists to test whether the coach's food-log regression beats plain feedback on weight. ``gain=0.5`` was
    taken as a textbook half-correction, not tuned.
    """

    def policy(ctx: PolicyContext) -> WeeklyTarget:
        if ctx.previous is None:
            return static_formula_policy(ctx)
        observed = _weekly_slope(ctx.weights, ctx.today, window_days)
        if ctx.week < 2 or observed is None:
            return ctx.previous
        goal_rate = {"lose": -1.0, "maintain": 0.0, "gain": 1.0}[ctx.goal.kind] * ctx.goal.rate_kg_per_week
        step = max(-150.0, min(150.0, gain * (goal_rate - observed) * 7700 / 7))
        floor = float(MIN_CALORIES[ctx.profile.sex])
        if deficit_floor:
            profile = profile_with_current_weight(ctx.profile, ctx.weights)
            burn = estimate_expenditure(profile, {}, {}, as_of=ctx.today).tdee
            floor = max(floor, (1 - MAX_DEFICIT_SHARE) * burn)
        calories = round(ctx.previous.calories + step, -1)
        return replace(ctx.previous, calories=int(max(calories, floor)), hit_floor=calories < floor)

    return policy


def _weekly_slope(weights: Mapping[date, float], today: date, window_days: int) -> float | None:
    """Least-squares slope of the recent weigh-ins, in kg per week (None with fewer than 3 points)."""
    points = [((d - today).days, w) for d, w in weights.items() if 0 < (today - d).days <= window_days]
    if len(points) < 3:
        return None
    mean_x = sum(x for x, _ in points) / len(points)
    mean_y = sum(y for _, y in points) / len(points)
    sxx = sum((x - mean_x) ** 2 for x, _ in points)
    if sxx == 0:
        return None
    return 7 * sum((x - mean_x) * (y - mean_y) for x, y in points) / sxx


def _previous(ctx: PolicyContext) -> int | None:
    return ctx.previous.calories if ctx.previous is not None else None
