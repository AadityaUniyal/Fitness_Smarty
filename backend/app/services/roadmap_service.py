"""Glue between stored data and the body model and roadmap (app/coach/body.py, app/coach/roadmap.py).

Each week, for a user with an active goal: run the body filter over their logs up to the day before, plan the
roadmap to their deadline, store the decision with its inputs and reasons (``plan_decisions``), and write the
legacy goal fields from this week's phase so every older screen keeps working. ``target_for_week`` then turns the
week's rate into calories (app/services/coach_service.py). Held-out evaluation: eval/results/roadmap_eval_heldout.md.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import asdict
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.coach.body import (
    BODY_TYPE_SHIFT,
    START_BF_SD,
    BodyEstimate,
    deurenberg_body_fat,
    energy_per_kg,
    estimate_body,
    navy_body_fat,
)
from app.coach.profile import Profile
from app.coach.roadmap import LOOK_LABELS, BodyState, Roadmap, plan_roadmap
from app.coach.roadmap_policies import recent_training
from app.her import life_stage as stages
from app.models import BodyMeasurement, Goal, LogEntry, PlanDecision, TrainingProfile, User, WeightEntry, WorkoutSet
from app.training.program import SPLIT_STYLES, build_custom, build_program

MODEL_VERSION = "v3.0"
MAX_HISTORY_DAYS = 365
TAPE_BODY_FAT_SD = 0.035
TRAINING_WINDOW_DAYS = 7


def active_goal(db: Session, user: User) -> Goal | None:
    return db.scalar(select(Goal).where(Goal.user_id == user.id, Goal.active.is_(True)).order_by(Goal.id.desc()))


def latest_weight(db: Session, user: User, on_or_before: date | None = None) -> float | None:
    query = select(WeightEntry).where(WeightEntry.user_id == user.id)
    if on_or_before is not None:
        query = query.where(WeightEntry.measured_on <= on_or_before)
    row = db.scalars(query.order_by(WeightEntry.measured_on.desc()).limit(1)).first()
    return row.weight_kg if row else None


def profile_on(user: User, weight_kg: float, on: date) -> Profile:
    return Profile(
        sex=user.sex,
        age=on.year - user.birth_year,
        height_cm=user.height_cm,
        weight_kg=weight_kg,
        activity=user.activity,
    )


def starting_body_fat(user: User, weight: float, on: date, body_type: str | None, tape: float | None) -> float:
    if tape is not None:
        return tape
    bf = deurenberg_body_fat(user.sex, on.year - user.birth_year, user.height_cm, weight)
    return min(max(bf + BODY_TYPE_SHIFT.get(body_type or "average", 0.0), 0.05), 0.55)


def body_fat_readings(db: Session, user: User, start: date, end: date) -> dict[date, float]:
    rows = db.scalars(
        select(BodyMeasurement).where(
            BodyMeasurement.user_id == user.id, BodyMeasurement.measured_on >= start, BodyMeasurement.measured_on <= end
        )
    ).all()
    out: dict[date, float] = {}
    for r in rows:
        bf = navy_body_fat(user.sex, user.height_cm, r.waist_cm, r.neck_cm, r.hip_cm)
        if bf is not None:
            out[r.measured_on] = bf
    return out


def planned_weekly_sets(profile: TrainingProfile) -> int:
    if profile.split == "custom" and profile.custom_days:
        program = build_custom(
            profile.goal,
            profile.experience,
            list(profile.custom_days),
            profile.session_minutes,
            profile.equipment,
            set(profile.avoid or []),
            dict(profile.swaps or {}),
        )
    else:
        program = build_program(
            profile.goal,
            profile.experience,
            profile.days_per_week,
            profile.session_minutes,
            profile.equipment,
            set(profile.avoid or []),
            dict(profile.swaps or {}),
            profile.split if profile.split in SPLIT_STYLES else "auto",
        )
    return sum(p.sets for s in program.sessions for p in s.exercises)


def training_stimulus(db: Session, user: User, start: date, end: date) -> dict[date, float]:
    """Share of the program's weekly sets done in the 7 days up to each day (0-1); empty without a program."""
    profile = db.get(TrainingProfile, user.id)
    if profile is None:
        return {}
    planned = max(planned_weekly_sets(profile), 1)
    rows = db.execute(
        select(WorkoutSet.performed_on, func.count())
        .where(
            WorkoutSet.user_id == user.id,
            WorkoutSet.reps > 0,
            WorkoutSet.performed_on >= start - timedelta(days=TRAINING_WINDOW_DAYS),
            WorkoutSet.performed_on <= end,
        )
        .group_by(WorkoutSet.performed_on)
    ).all()
    by_day = defaultdict(int, {d: int(n) for d, n in rows})
    out: dict[date, float] = {}
    day = start
    while day <= end:
        done = sum(by_day[day - timedelta(days=i)] for i in range(TRAINING_WINDOW_DAYS))
        out[day] = min(done / planned, 1.0)
        day += timedelta(days=1)
    return out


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


def experience_of(db: Session, user: User) -> str:
    profile = db.get(TrainingProfile, user.id)
    return profile.experience if profile else "beginner"


def body_estimate(db: Session, user: User, goal: Goal, as_of: date) -> tuple[BodyEstimate, dict[date, float]]:
    """The body filter from the goal's start (at most a year back) through ``as_of``."""
    start = max(goal.start_date, as_of - timedelta(days=MAX_HISTORY_DAYS))
    start_weight = latest_weight(db, user, start) or goal.start_weight
    start_bf = goal.start_body_fat
    if start_bf is None:
        start_bf = starting_body_fat(user, start_weight, start, goal.body_type, None)
    start_sd = TAPE_BODY_FAT_SD if goal.start_body_fat is not None and goal.body_type == "tape" else START_BF_SD
    end = max(as_of, start - timedelta(days=1))
    training = training_stimulus(db, user, start, end)
    est = estimate_body(
        profile_on(user, start_weight, as_of),
        start,
        start_weight,
        end,
        daily_intakes(db, user, start, end),
        weights_between(db, user, start, end),
        body_fat_readings(db, user, start, end),
        training,
        start_body_fat=start_bf,
        start_body_fat_sd=start_sd,
        experience=experience_of(db, user),
    )
    return est, training


def no_deficit(user: User, on: date) -> bool:
    stage = stages.diet_stage(user, on)
    return bool(stage and stage.active)


def weeks_until(deadline: date | None, start: date) -> int | None:
    if deadline is None or deadline <= start:
        return None
    return max(1, math.ceil((deadline - start).days / 7))


def make_plan(
    db: Session, user: User, goal: Goal, start: date, est: BodyEstimate, training: dict[date, float]
) -> tuple[Roadmap, dict]:
    previous = db.scalar(
        select(PlanDecision)
        .where(PlanDecision.user_id == user.id, PlanDecision.goal_id == goal.id, PlanDecision.week_start < start)
        .order_by(PlanDecision.week_start.desc())
        .limit(1)
    )
    previous_rate = previous.outputs["this_week"]["rate"] if previous else None
    recent = recent_training(training, start) if training else 0.0
    weeks = weeks_until(goal.deadline, start)
    blocked = no_deficit(user, start)
    rm = plan_roadmap(
        BodyState.from_estimate(est),
        user.sex,
        goal.look,
        experience_of(db, user),
        weeks=weeks,
        training=recent,
        start_weight=goal.start_weight,
        start_body_fat=goal.start_body_fat
        if goal.start_body_fat is not None
        else starting_body_fat(user, goal.start_weight, goal.start_date, goal.body_type, None),
        no_deficit=blocked,
        previous_rate=previous_rate,
    )
    inputs = {
        "as_of": est.as_of.isoformat(),
        "fm": round(est.fm, 3),
        "ffm": round(est.ffm, 3),
        "b": round(est.b, 1),
        "cov": [[round(v, 5) for v in row] for row in est.cov],
        "weigh_ins": est.weigh_ins,
        "logged_days": est.logged_days,
        "measurements": est.measurements,
        "training": round(recent, 3),
        "weeks_left": weeks,
        "previous_rate": previous_rate,
        "no_deficit": blocked,
    }
    return rm, inputs


def roadmap_outputs(rm: Roadmap, est: BodyEstimate, training: float) -> dict:
    rate = rm.this_week.rate
    kg = rate * est.weight
    return {
        "look": rm.look,
        "look_label": LOOK_LABELS[rm.look],
        "band": list(rm.band) if rm.band else None,
        "weeks": rm.weeks,
        "phases": [asdict(p) | {"label": p.label} for p in rm.phases],
        "path": [asdict(p) for p in rm.path],
        "reaches_target": rm.reaches_target,
        "earliest_weeks": rm.earliest_weeks,
        "training_goal": rm.training_goal,
        "protein_g_per_kg": rm.protein_g_per_kg(0),
        "this_week": {
            "kind": rm.this_week.kind,
            "label": rm.this_week.label,
            "rate": rate,
            "rate_kg_per_week": round(kg, 2),
            "weeks_left_in_phase": rm.this_week.weeks,
        },
        "estimate": {
            "weight": round(est.weight, 2),
            "fat_kg": round(est.fm, 2),
            "lean_kg": round(est.ffm, 2),
            "body_fat": round(est.body_fat, 4),
            "body_fat_sd": round(est.body_fat_sd, 4),
            "tdee": round(est.tdee, 1),
            "tdee_sd": round(est.tdee_sd, 1),
            "kcal_per_kg": round(energy_per_kg(est.fm, kg, training), 1),
        },
    }


def plan_for_week(db: Session, user: User, start: date) -> tuple[PlanDecision, BodyEstimate, float] | None:
    """This week's stored roadmap decision (made and saved if missing), the body estimate and recent training."""
    goal = active_goal(db, user)
    if goal is None:
        return None
    est, training = body_estimate(db, user, goal, start - timedelta(days=1))
    recent = recent_training(training, start) if training else 0.0
    existing = db.scalar(select(PlanDecision).where(PlanDecision.user_id == user.id, PlanDecision.week_start == start))
    if existing is not None and existing.goal_id == goal.id:
        return existing, est, recent
    if existing is not None:
        db.delete(existing)
        db.flush()
    rm, inputs = make_plan(db, user, goal, start, est, training)
    decision = PlanDecision(
        user_id=user.id,
        goal_id=goal.id,
        week_start=start,
        model_version=MODEL_VERSION,
        inputs=inputs,
        outputs=roadmap_outputs(rm, est, recent),
        reasons=rm.reasons,
    )
    db.add(decision)
    _sync_legacy_fields(db, user, decision)
    try:
        db.commit()
    except IntegrityError:
        # Another request made this week's decision at the same moment and saved first: use it.
        db.rollback()
        saved = db.scalar(select(PlanDecision).where(PlanDecision.user_id == user.id, PlanDecision.week_start == start))
        if saved is None or saved.goal_id != goal.id:
            raise
        return saved, est, recent
    return decision, est, recent


def preview_roadmap(db: Session, user: User, look: str, deadline: date | None, start_bf: float, today: date) -> dict:
    """A roadmap for a look and deadline without saving anything (onboarding and the goal picker)."""
    weight = latest_weight(db, user, today) or 70.0
    goal = active_goal(db, user)
    if goal is not None:
        est, training = body_estimate(db, user, goal, today - timedelta(days=1))
        state = BodyState.from_estimate(est)
        recent = recent_training(training, today) if training else 0.0
    else:
        s2 = (START_BF_SD * weight) ** 2
        v = 0.04
        state = BodyState(start_bf * weight, (1 - start_bf) * weight, s2 + v, s2 + v, -s2 + v)
        recent = 0.75 if db.get(TrainingProfile, user.id) else 0.0
        est = None
    rm = plan_roadmap(
        state,
        user.sex,
        look,
        experience_of(db, user),
        weeks=weeks_until(deadline, today),
        training=recent,
        start_weight=weight,
        start_body_fat=state.body_fat,
        no_deficit=no_deficit(user, today),
    )
    shown = est or _state_estimate(state, today)
    return roadmap_outputs(rm, shown, recent) | {"reasons": rm.reasons}


def _state_estimate(state: BodyState, today: date) -> BodyEstimate:
    return BodyEstimate(
        as_of=today,
        fm=state.fm,
        ffm=state.ffm,
        b=0.0,
        cov=(
            (state.var_fm, state.cov_fm_ffm, 0.0, 0.0),
            (state.cov_fm_ffm, state.var_ffm, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
        ),
        tdee=0.0,
        tdee_sd=0.0,
        weigh_ins=0,
        logged_days=0,
        measurements=0,
    )


def _sync_legacy_fields(db: Session, user: User, decision: PlanDecision) -> None:
    """Older screens read goal_kind / goal_rate and the training goal: keep them in step with this week's phase."""
    kg = decision.outputs["this_week"]["rate_kg_per_week"]
    if kg < -0.005:
        user.goal_kind, user.goal_rate_kg_per_week = "lose", round(-kg, 2)
    elif kg > 0.005:
        user.goal_kind, user.goal_rate_kg_per_week = "gain", round(kg, 2)
    else:
        user.goal_kind, user.goal_rate_kg_per_week = "maintain", 0.0
    profile = db.get(TrainingProfile, user.id)
    if profile is not None:
        profile.goal = decision.outputs["training_goal"]


def clear_from(db: Session, user: User, week: date) -> None:
    """Goal changed: forget this week's (and any later) decisions so they are made again."""
    db.execute(delete(PlanDecision).where(PlanDecision.user_id == user.id, PlanDecision.week_start >= week))
