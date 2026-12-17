"""Weekly calorie policies for the roadmap evaluation (eval/ROADMAP_PROTOCOL.md): v3 and three baselines.

Every policy sees only logged data and returns a :class:`WeeklyTarget` through :func:`compute_target`, so the
calorie floor, rate caps and macro rules are identical for all of them.

* ``fixed``: formula estimate and the look's default rate, set once (B0).
* ``current``: today's adaptive coach with the look's default rate (B1). This is what Smarty does now when the
  training goal is synced to the eating goal.
* ``weight_only``: re-plans weekly towards a target weight worked out once at the start, assuming lean mass stays
  the same; calories from today's adaptive estimator (B2).
* ``v3``: the body filter (app/coach/body.py) and the roadmap planner (app/coach/roadmap.py).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date

from .body import BodyFilter, deurenberg_body_fat, energy_per_kg, formula_tdee
from .expenditure import ExpenditureEstimate, _confidence
from .policies import PolicyContext, adaptive_policy, profile_with_current_weight, static_formula_policy
from .profile import PRIOR_REL_SD, Profile
from .roadmap import BANDS, EXPECTED_TRAINING, BodyState, plan_roadmap
from .simulate_body import RoadmapContext, RoadmapPolicy
from .targets import MAX_GAIN_FRACTION_PER_WEEK, MAX_LOSS_FRACTION_PER_WEEK, Goal, WeeklyTarget, compute_target

# The eating goal Smarty sets today for each look: TRAINING_GOAL (roadmap.py) through DIET_FOR_GOAL
# (training/service.py). A test checks the two stay in step.
LOOK_DEFAULT_GOAL: dict[str, tuple[str, float]] = {
    "muscular": ("gain", 0.25),
    "fit": ("gain", 0.25),
    "slim": ("lose", 0.5),
    "strong": ("maintain", 0.0),
    "healthy": ("maintain", 0.0),
}
TRAINING_WINDOW_DAYS = 14


def _legacy_context(ctx: RoadmapContext, goal: Goal) -> PolicyContext:
    return PolicyContext(
        week=ctx.week,
        today=ctx.today,
        profile=ctx.user_profile,
        goal=goal,
        intakes=ctx.intakes,
        weights=ctx.weights,
        previous=ctx.previous,
    )


def _look_goal(look: str) -> Goal:
    kind, rate = LOOK_DEFAULT_GOAL[look]
    return Goal(kind, rate)  # type: ignore[arg-type]


def make_fixed_policy() -> RoadmapPolicy:
    def policy(ctx: RoadmapContext) -> WeeklyTarget:
        return static_formula_policy(_legacy_context(ctx, _look_goal(ctx.look)))

    return policy


def make_current_policy() -> RoadmapPolicy:
    def policy(ctx: RoadmapContext) -> WeeklyTarget:
        return adaptive_policy(_legacy_context(ctx, _look_goal(ctx.look)))

    return policy


def weight_only_target(profile: Profile, look: str) -> float:
    """Target weight from the band's middle, keeping today's estimated lean mass (Deurenberg start estimate)."""
    bf = deurenberg_body_fat(profile.sex, profile.age, profile.height_cm, profile.weight_kg)
    lean = (1.0 - bf) * profile.weight_kg
    if look in BANDS:
        lo, hi = BANDS[look][profile.sex]
        return lean / (1.0 - (lo + hi) / 2)
    if look == "strong":
        return profile.weight_kg * 1.02
    return profile.weight_kg


def make_weight_only_policy() -> RoadmapPolicy:
    target: dict[str, float] = {}

    def policy(ctx: RoadmapContext) -> WeeklyTarget:
        profile = ctx.user_profile
        if "kg" not in target:
            target["kg"] = weight_only_target(profile, ctx.look)
        current = profile_with_current_weight(profile, ctx.weights).weight_kg
        rate = (target["kg"] - current) / max(ctx.weeks_left, 1)
        rate = min(max(rate, -MAX_LOSS_FRACTION_PER_WEEK * current), MAX_GAIN_FRACTION_PER_WEEK * current)
        goal = Goal("lose", -rate) if rate < -0.01 else Goal("gain", rate) if rate > 0.01 else Goal("maintain", 0.0)
        return adaptive_policy(_legacy_context(ctx, goal))

    return policy


def body_expenditure(est, profile: Profile) -> ExpenditureEstimate:
    """The body filter's expenditure in the shape compute_target expects."""
    prior = float(formula_tdee(profile, est.weight))
    has_data = est.logged_days >= 7 and est.weigh_ins >= 3
    return ExpenditureEstimate(
        tdee=est.tdee,
        sd=est.tdee_sd,
        prior_tdee=prior,
        prior_sd=PRIOR_REL_SD * prior,
        data_tdee=est.tdee if has_data else None,
        data_sd=est.tdee_sd if has_data else None,
        weight_slope_kg_per_week=None,
        avg_logged_intake=None,
        logged_days=est.logged_days,
        weigh_ins=est.weigh_ins,
        window_days=0,
        confidence=_confidence(est.tdee_sd),
        explanation=[],
    )


def recent_training(training: Mapping[date, float], today: date, default: float = EXPECTED_TRAINING) -> float:
    values = [v for d, v in training.items() if 0 < (today - d).days <= TRAINING_WINDOW_DAYS]
    return sum(values) / len(values) if values else default


def make_v3_policy(on_plan: Callable | None = None) -> RoadmapPolicy:
    """Body filter fed day by day, a fresh roadmap every week, and only its first week used."""
    memory: dict = {}

    def policy(ctx: RoadmapContext) -> WeeklyTarget:
        profile0 = ctx.user_profile
        f: BodyFilter | None = memory.get("filter")
        if f is None:
            f = BodyFilter(profile0, ctx.start, profile0.weight_kg, experience=ctx.experience)
            memory["filter"] = f
            memory["start_bf"] = f.estimate().body_fat
        while f.day < ctx.today:
            day = f.day
            f.advance(
                ctx.intakes.get(day),
                ctx.weights.get(day),
                ctx.body_fat_readings.get(day),
                ctx.training.get(day, 0.0),
            )
        est = f.estimate()
        training = recent_training(ctx.training, ctx.today)
        rm = plan_roadmap(
            BodyState.from_estimate(est),
            profile0.sex,
            ctx.look,
            ctx.experience,
            weeks=ctx.weeks_left,
            training=training,
            start_weight=profile0.weight_kg,
            start_body_fat=memory["start_bf"],
            previous_rate=memory.get("rate"),
        )
        rate = rm.this_week.rate
        memory["rate"] = rate
        if on_plan is not None:
            on_plan(ctx, est, rm)
        kg = rate * est.weight
        goal = Goal("lose", -kg) if kg < 0 else Goal("gain", kg) if kg > 0 else Goal("maintain", 0.0)
        profile = replace(profile0, weight_kg=est.weight) if est.weigh_ins else profile0
        return compute_target(
            profile,
            goal,
            body_expenditure(est, profile),
            previous_calories=ctx.previous.calories if ctx.previous else None,
            kcal_per_kg=energy_per_kg(est.fm, kg, training),
        )

    return policy


POLICIES: dict[str, Callable[[], RoadmapPolicy]] = {
    "fixed": make_fixed_policy,
    "current": make_current_policy,
    "weight_only": make_weight_only_policy,
    "v3": make_v3_policy,
}
