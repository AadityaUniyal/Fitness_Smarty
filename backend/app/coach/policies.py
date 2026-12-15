"""Weekly target-setting policies: the adaptive coach and two formula-only baselines.

A policy sees only what the user has *logged* so far (never the simulator's hidden
truth) and returns next week's :class:`WeeklyTarget`. They are shared by the simulator's
demo history and by the offline evaluation in ``eval/run_coach_eval.py``.

All three go through :func:`compute_target`, so rate caps, the calorie floor and macro
rules are identical; they differ only in which expenditure estimate they feed it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta

from .expenditure import ExpenditureEstimate, estimate_expenditure
from .profile import Profile
from .targets import Goal, WeeklyTarget, compute_target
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


def _previous(ctx: PolicyContext) -> int | None:
    return ctx.previous.calories if ctx.previous is not None else None
