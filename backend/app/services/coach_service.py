"""Glue between stored user data and the pure coach maths in app.coach.

Targets are set once per week (weeks start on Monday) from data logged up to the day before,
then stored, so the number a user sees doesn't jump around during the week.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.coach import Goal, Profile, compute_target, estimate_expenditure, prior_tdee, weight_trend
from app.coach.body import energy_per_kg
from app.coach.expenditure import estimate_expenditure_with_activity
from app.coach.forecast import ADHERENCE_DAYS, WeightForecast, forecast_weight
from app.coach.plateau import STALL_PROBABILITY, stall_probability
from app.coach.plateau import WINDOW_DAYS as PLATEAU_DAYS
from app.coach.roadmap_policies import body_expenditure
from app.coach.targets import life_stage_target
from app.her import life_stage as stages
from app.models import CardioSession, DailyMetric, LogEntry, User, WeeklyTarget, WeightEntry

WINDOW_DAYS = 28


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def daily_intakes(db: Session, user: User, start: date, end: date) -> dict[date, float]:
    rows = db.execute(
        select(LogEntry.eaten_on, func.sum(LogEntry.kcal))
        .where(LogEntry.user_id == user.id, LogEntry.eaten_on >= start, LogEntry.eaten_on <= end)
        .group_by(LogEntry.eaten_on)
    ).all()
    return {d: float(k) for d, k in rows}


def weights_between(db: Session, user: User, start: date, end: date) -> dict[date, float]:
    rows = db.scalars(
        select(WeightEntry).where(
            WeightEntry.user_id == user.id, WeightEntry.measured_on >= start, WeightEntry.measured_on <= end
        )
    ).all()
    return {w.measured_on: w.weight_kg for w in rows}


def current_weight(db: Session, user: User, as_of: date) -> float | None:
    weights = weights_between(db, user, as_of - timedelta(days=WINDOW_DAYS * 3), as_of)
    trend = weight_trend(weights)
    return trend[-1][1] if trend else None


def profile_for(user: User, weight_kg: float, on: date) -> Profile:
    return Profile(
        sex=user.sex,
        age=on.year - user.birth_year,
        height_cm=user.height_cm,
        weight_kg=weight_kg,
        activity=user.activity,
    )


def goal_for(user: User) -> Goal:
    rate = 0.0 if user.goal_kind == "maintain" else float(user.goal_rate_kg_per_week or 0.0)
    return Goal(kind=user.goal_kind, rate_kg_per_week=rate)


def _estimate(db: Session, user: User, as_of: date):
    start = as_of - timedelta(days=WINDOW_DAYS * 3)
    weights = weights_between(db, user, start, as_of)
    weight = current_weight(db, user, as_of)
    if weight is None:  # no weigh-ins before this week yet: fall back to the most recent one
        latest = db.scalars(
            select(WeightEntry).where(WeightEntry.user_id == user.id).order_by(WeightEntry.measured_on.desc()).limit(1)
        ).first()
        weight = latest.weight_kg if latest else 70.0
    profile = profile_for(user, weight, as_of)
    win_start = as_of - timedelta(days=WINDOW_DAYS)
    intakes = daily_intakes(db, user, win_start, as_of)
    steps_rows = db.scalars(
        select(DailyMetric).where(
            DailyMetric.user_id == user.id,
            DailyMetric.day >= win_start,
            DailyMetric.day <= as_of,
            DailyMetric.steps.is_not(None),
        )
    ).all()
    steps_by_day = {r.day: int(r.steps) for r in steps_rows if r.steps is not None}
    cardio_rows = db.execute(
        select(CardioSession.day, func.sum(CardioSession.minutes))
        .where(CardioSession.user_id == user.id, CardioSession.day >= win_start, CardioSession.day <= as_of)
        .group_by(CardioSession.day)
    ).all()
    cardio_by_day = {d: int(m) for d, m in cardio_rows}
    if steps_by_day or cardio_by_day:
        return profile, estimate_expenditure_with_activity(
            profile, intakes, weights, steps_by_day, cardio_by_day, as_of=as_of, window_days=WINDOW_DAYS
        )
    return profile, estimate_expenditure(profile, intakes, weights, as_of=as_of, window_days=WINDOW_DAYS)


def target_for_week(db: Session, user: User, start: date) -> WeeklyTarget:
    """Return the stored target for the week starting `start`, computing and saving it if needed."""
    existing = db.scalar(select(WeeklyTarget).where(WeeklyTarget.user_id == user.id, WeeklyTarget.week_start == start))
    if existing:
        return existing
    previous = db.scalar(
        select(WeeklyTarget)
        .where(WeeklyTarget.user_id == user.id, WeeklyTarget.week_start < start)
        .order_by(WeeklyTarget.week_start.desc())
        .limit(1)
    )
    profile, estimate = _estimate(db, user, start - timedelta(days=1))
    stage = stages.diet_stage(user, start)
    planned = None
    if stage and stage.active:
        weight, weight_note = _stage_weight(db, user, stage, profile.weight_kg)
        stage_profile = profile_for(user, weight, start)
        target = life_stage_target(
            stage_profile,
            prior_tdee(stage_profile)[0],
            stage.energy_kcal,
            stage.protein_g,
            stage.label,
            weight_note,
            stages.PROTEIN_RDA_G_PER_KG,
        )
    else:
        planned = roadmap_target(db, user, start, previous)
        if planned is not None:
            target, estimate, plan_reasons = planned
        else:
            target = compute_target(
                profile, goal_for(user), estimate, previous_calories=previous.calories if previous else None
            )
    if stage and stage.active:
        reasons = target.reasons
    elif planned is not None:
        reasons = [*plan_reasons, *target.reasons]
    else:
        reasons = [*estimate.explanation, *target.reasons[1:]]
    calories = target.calories
    if (
        not (stage and stage.active)
        and user.share_luteal_flag
        and user.late_luteal_week == start
        and previous is not None
        and calories < previous.calories
    ):
        calories = previous.calories
        reasons = [*reasons, "Late luteal week: holding calorie target steady for pre-period water retention."]
    row = WeeklyTarget(
        user_id=user.id,
        week_start=start,
        calories=calories,
        protein_g=target.protein_g,
        carbs_g=target.carbs_g,
        fat_g=target.fat_g,
        tdee=round(estimate.tdee, 1),
        tdee_sd=round(estimate.sd, 1),
        confidence=estimate.confidence,
        # target.reasons[0] restates the burn estimate, which estimate.explanation already ends with.
        explanation=reasons,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # Two requests made this week's target at once (Me and Home each load two endpoints that need it, right
        # after a profile change or at the start of a week): the other one saved first, so use its row.
        db.rollback()
        saved = db.scalar(select(WeeklyTarget).where(WeeklyTarget.user_id == user.id, WeeklyTarget.week_start == start))
        if saved is None:
            raise
        return saved
    return row


def roadmap_target(db: Session, user: User, start: date, previous: WeeklyTarget | None):
    """Calories from the body model and this week's roadmap rate, or None without an active goal."""
    from app.services.roadmap_service import plan_for_week, profile_on

    plan = plan_for_week(db, user, start)
    if plan is None:
        return None
    decision, est, training = plan
    week = decision.outputs["this_week"]
    kg = week["rate_kg_per_week"]
    goal = Goal("lose", -kg) if kg < 0 else Goal("gain", kg) if kg > 0 else Goal("maintain", 0.0)
    profile = profile_on(user, est.weight, start)
    estimate = body_expenditure(est, profile)
    target = compute_target(
        profile,
        goal,
        estimate,
        previous_calories=previous.calories if previous else None,
        kcal_per_kg=energy_per_kg(est.fm, kg, training),
        protein_g_per_kg=decision.outputs["protein_g_per_kg"],
    )
    reasons = [f"{week['label']} phase of your {decision.outputs['look_label'].lower()} roadmap.", *decision.reasons]
    return target, estimate, reasons


def _stage_weight(db: Session, user: User, stage, current_kg: float) -> tuple[float, str]:
    """Pregnancy: the last weigh-in before it began, if there is one; otherwise (and after birth) the latest."""
    if stage.kind == "pregnant":
        began = stage.on - timedelta(days=stages.PREGNANCY_DAYS)
        before = db.scalars(
            select(WeightEntry)
            .where(WeightEntry.user_id == user.id, WeightEntry.measured_on <= began)
            .order_by(WeightEntry.measured_on.desc())
            .limit(1)
        ).first()
        if before:
            return before.weight_kg, f"at your pre-pregnancy weight of {before.weight_kg:.1f} kg"
    return current_kg, f"at your latest weight of {current_kg:.1f} kg"


def weight_forecast(db: Session, user: User, today: date, target_calories: int, history) -> WeightForecast | None:
    """Eight-week weight forecast if the user keeps this week's target (see app.coach.forecast).

    Uses data up to yesterday, as the evaluation did: today's log is usually unfinished, and a half-logged day
    would look like eating under target.
    """
    stage = stages.diet_stage(user, today)
    if stage and stage.active:
        return None  # pregnancy and postpartum weight changes aren't energy balance
    as_of = today - timedelta(days=1)
    weights = weights_between(db, user, as_of - timedelta(days=WINDOW_DAYS * 3), as_of)
    intakes = daily_intakes(db, user, as_of - timedelta(days=WINDOW_DAYS), as_of)
    profile, estimate = _estimate(db, user, as_of)
    daily_targets: dict[date, float] = {}
    for row in history:
        for i in range(7):
            day = row.week_start + timedelta(days=i)
            if as_of - timedelta(days=ADHERENCE_DAYS) < day <= as_of:
                daily_targets[day] = float(row.calories)
    return forecast_weight(profile, estimate, target_calories, intakes, weights, daily_targets, as_of)


def _forecast_out(forecast: WeightForecast | None) -> dict | None:
    if forecast is None:
        return None
    return {
        "as_of": forecast.as_of,
        "level_kg": round(forecast.level.level_kg, 2),
        "target_calories": forecast.target_calories,
        "burn": round(forecast.burn, 1),
        "points": [
            {
                "date": p.day,
                "mean_kg": round(p.mean_kg, 2),
                "low80_kg": round(p.low80, 2),
                "high80_kg": round(p.high80, 2),
            }
            for p in forecast.points
        ],
        "explanation": forecast.explanation,
    }


def coach_summary(db: Session, user: User, today: date) -> dict:
    target = target_for_week(db, user, week_start(today))
    profile, estimate = _estimate(db, user, week_start(today) - timedelta(days=1))
    history = db.scalars(
        select(WeeklyTarget).where(WeeklyTarget.user_id == user.id).order_by(WeeklyTarget.week_start)
    ).all()
    forecast = weight_forecast(db, user, today, target.calories, history)
    return {
        "target": target,
        "formula_tdee": round(prior_tdee(profile)[0], 1),
        "data_tdee": None if estimate.data_tdee is None else round(estimate.data_tdee, 1),
        "weight_slope_kg_per_week": estimate.weight_slope_kg_per_week,
        "avg_logged_intake": estimate.avg_logged_intake,
        "logged_days": estimate.logged_days,
        "weigh_ins": estimate.weigh_ins,
        "window_days": estimate.window_days,
        "history": history,
        "forecast": _forecast_out(forecast),
        "plateau": plateau_status(db, user, today),
    }


def plateau_status(db: Session, user: User, today: date) -> dict | None:
    """Has weight loss stalled? Only asked while the goal is to lose weight, outside pregnancy and breastfeeding.
    A notice, never a calorie change: the weekly re-plan already uses the same weigh-ins (app.coach.plateau)."""
    stage = stages.diet_stage(user, today)
    if user.goal_kind != "lose" or (stage and stage.active):
        return None
    fit = stall_probability(weights_between(db, user, today - timedelta(days=PLATEAU_DAYS), today), today)
    if fit is None:
        return None
    stalled = fit.probability > STALL_PROBABILITY
    days = (today - fit.bend).days
    return {
        "stalled": stalled,
        "probability": round(fit.probability, 3),
        "since": fit.bend,
        "weeks": round(days / 7, 1),
        "slope_kg_per_week": round(fit.slope_kg_per_week, 2),
        "slope_sd": round(fit.slope_sd, 2),
        "before_kg_per_week": round(fit.before_kg_per_week, 2),
        "checks": PLATEAU_CHECKS if stalled else [],
    }


PLATEAU_CHECKS = [
    "Log everything for a week, weighing oil, ghee and snacks: small untracked extras are the most common cause.",
    "Keep your steps up. Daily movement often drops without you noticing during a long diet.",
    "If you have been losing for 8 weeks or more, a week at maintenance (a diet break) can help you keep going.",
    "Water can hide fat loss for a week or two, especially around a period, after salty food or a hard week.",
]


def reset_current_target(db: Session, user: User, today: date) -> None:
    """Profile or goal changed: drop this week's target so it is recomputed with the new inputs."""
    db.query(WeeklyTarget).filter(
        WeeklyTarget.user_id == user.id, WeeklyTarget.week_start == week_start(today)
    ).delete()
    db.commit()


def trend_series(db: Session, user: User, start: date, end: date) -> list[dict]:
    weights = weights_between(db, user, start - timedelta(days=WINDOW_DAYS), end)
    by_day = defaultdict(lambda: None, weights)
    return [
        {"date": d, "weight_kg": by_day[d], "trend_kg": round(t, 2)} for d, t in weight_trend(weights) if d >= start
    ]
