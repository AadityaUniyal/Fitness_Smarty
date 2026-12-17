"""The trainer's view of a user: their program with next loads, logged sets, strength trend and the diet link."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.her import life_stage as stages
from app.models import CardioSession, TrainingProfile, User, WeightEntry, WorkoutSet

from . import performance
from .exercises import BY_KEY, EQUIPMENT_INCLUDES, EXERCISES
from .program import LEVEL, SCHEMES, SPLIT_LABELS, WORK_SECONDS_PER_SET, build_program, weekdays_for
from .strength import SetLog, autoregulate, track

# Rep target inside each goal's range: the reps the load is prescribed for.
TARGET_REPS = {"strength": 5, "muscle": 10, "fat_loss": 12, "fitness": 10}

# Eating goal that suits each training goal (app defaults; a slow gain limits fat gained while building muscle).
DIET_FOR_GOAL = {
    "muscle": ("gain", 0.25),
    "strength": ("maintain", 0.0),
    "fat_loss": ("lose", 0.5),
    "fitness": ("maintain", 0.0),
}
GOAL_WORDS = {"lose": "losing weight", "maintain": "keeping your weight", "gain": "gaining weight"}

# Energy of lifting: the Compendium of Physical Activities lists resistance training (multiple exercises, 8-15
# reps) at about 3.5 METs. Smarty counts the net cost, 2.5 METs above rest, over each set and its rest, because
# resting energy is already in the daily target. A rough estimate, shown as "about".
RESISTANCE_MET = 3.5


def set_kcal(body_kg: float, rest_s: int) -> float:
    """Net calories for one working set and the rest after it."""
    return (RESISTANCE_MET - 1.0) * body_kg * (WORK_SECONDS_PER_SET + rest_s) / 3600.0


def body_weight(db: Session, user: User, today: date) -> float | None:
    """The latest weigh-in on or before today, for the calorie estimate."""
    return db.scalar(
        select(WeightEntry.weight_kg)
        .where(WeightEntry.user_id == user.id, WeightEntry.measured_on <= today)
        .order_by(WeightEntry.measured_on.desc())
        .limit(1)
    )


def training_kcal_on(db: Session, user: User, day: date) -> int | None:
    """About how many calories the user's logged lifting burned on a day (net of rest), or None without a
    training profile, a weigh-in or any sets that day."""
    profile = db.get(TrainingProfile, user.id)
    kg = body_weight(db, user, day)
    if profile is None or kg is None:
        return None
    done = db.scalar(
        select(func.count()).where(WorkoutSet.user_id == user.id, WorkoutSet.performed_on == day, WorkoutSet.reps > 0)
    )
    if not done:
        return None
    return round(done * set_kcal(kg, SCHEMES[profile.goal].rest_s))


def _sets_by_exercise(db: Session, user: User) -> dict[str, list[WorkoutSet]]:
    rows = db.scalars(
        select(WorkoutSet)
        .where(WorkoutSet.user_id == user.id)
        .order_by(WorkoutSet.performed_on, WorkoutSet.exercise_key, WorkoutSet.set_index)
    ).all()
    out: dict[str, list[WorkoutSet]] = defaultdict(list)
    for r in rows:
        out[r.exercise_key].append(r)
    return out


def _sessions(rows: list[WorkoutSet]) -> list[dict]:
    by_day: dict[date, list[WorkoutSet]] = defaultdict(list)
    for r in rows:
        by_day[r.performed_on].append(r)
    return [
        {
            "date": d,
            "sets": [
                {"weight_kg": s.weight_kg, "reps": s.reps, "rir": s.rir} for s in sorted(v, key=lambda s: s.set_index)
            ],
        }
        for d, v in sorted(by_day.items())
    ]


def _history(rows: list[WorkoutSet]) -> list[SetLog]:
    return [SetLog(r.performed_on, r.weight_kg, r.reps, r.rir) for r in rows if r.weight_kg]


def prescription(
    exercise_key: str, rows: list[WorkoutSet], goal: str, today: date, target_rir: int | None = None
) -> dict:
    """What to do next time: load (from the RIR rule) or reps, and why.

    `target_rir` is the planned reserve (beginners get one more than the goal's scheme).
    """
    ex = BY_KEY[exercise_key]
    target = SCHEMES[goal].rir if target_rir is None else target_rir
    reps = TARGET_REPS[goal]
    past = [s for s in _sessions(rows) if s["date"] < today] or _sessions(rows)
    if not past:
        return {
            "weight_kg": None,
            "reps": reps,
            "rir": target,
            "basis": "first_time",
            "reason": "First time: pick a weight you could lift about "
            f"{reps + target} times, do {reps}, and log how many more you could have done."
            if ex.loaded
            else f"First time: do {reps} reps if you can and log how many more you could have done.",
        }
    first = past[-1]["sets"][0]
    if ex.loaded and first["weight_kg"]:
        weight = autoregulate(first["weight_kg"], first["rir"], target, ex.increment_kg)
        change = weight - first["weight_kg"]
        how = "the same weight" if abs(change) < 1e-9 else f"{abs(change):g} kg {'more' if change > 0 else 'less'}"
        return {
            "weight_kg": weight,
            "reps": reps,
            "rir": target,
            "basis": "rir_rule",
            "reason": f"Last time your first set was {first['weight_kg']:g} kg x {first['reps']} with {first['rir']} "
            f"in reserve (target {target}), so {how}.",
        }
    # Bodyweight: add reps while there is reserve to spare.
    next_reps = first["reps"] + (2 if first["rir"] >= target + 2 else 0)
    if first["rir"] == 0 and first["reps"] < reps:
        next_reps = first["reps"]
    note = " Past about 20 easy reps, switch to a harder variation." if next_reps >= 20 else ""
    return {
        "weight_kg": None,
        "reps": next_reps,
        "rir": target,
        "basis": "reps",
        "reason": f"Last time {first['reps']} reps with {first['rir']} in reserve.{note}",
    }


def strength_trend(rows: list[WorkoutSet]) -> list[dict]:
    """Estimated one-rep max after each session (Kalman tracker), with its 80% range."""
    return [
        {
            "date": s.day,
            "e1rm": round(s.e1rm, 1),
            "low": round(math.exp(s.level - 1.2816 * math.sqrt(s.p11)), 1),
            "high": round(math.exp(s.level + 1.2816 * math.sqrt(s.p11)), 1),
        }
        for s in track(_history(rows))
    ]


# The evaluation (eval/PERFORMANCE_PROTOCOL.md) scored forecasts from a person's sixth session on, for lifts
# logged at least once before; forecasts are shown under the same condition.
FORECAST_MIN_SESSIONS = 5


def performance_forecasts(sets: dict[str, list[WorkoutSet]], high_rep: dict[str, bool], today: date) -> dict[str, dict]:
    """Today's forecast of each known lift's one-rep max (median and 80% range, kg) from sessions before today."""
    lifts = [
        performance.Lift(r.performed_on, r.exercise_key, r.weight_kg, r.reps, r.rir)
        for rows in sets.values()
        for r in rows
        if r.performed_on < today
    ]
    model = performance.fit(lifts, high_rep)
    if model.sessions < FORECAST_MIN_SESSIONS:
        return {}
    out = {}
    for key in high_rep:
        if not model.knows(key):
            continue
        low, mid, high = (math.exp(v) for v in model.forecast(key, today).quantiles(np.array([0.1, 0.5, 0.9])))
        out[key] = {"date": today, "e1rm": round(mid, 1), "low": round(low, 1), "high": round(high, 1)}
    return out


def diet_link(user: User, profile: TrainingProfile, today: date) -> dict:
    kind, rate = DIET_FOR_GOAL[profile.goal]
    stage = stages.current(user, today)
    paused = bool(stage and stage.active)
    matches = user.goal_kind == kind
    if paused:
        message = "Your eating targets follow pregnancy or breastfeeding needs, so they aren't tied to training now."
    elif matches:
        message = f"Your eating goal ({GOAL_WORDS[kind]}) already suits this training goal."
    else:
        message = (
            f"Your eating goal is {GOAL_WORDS.get(user.goal_kind or '', 'not set')}. For this training goal Smarty "
            f"suggests {GOAL_WORDS[kind]}" + (f" at about {rate:g} kg a week." if rate else ".")
        )
    return {
        "current": user.goal_kind,
        "suggested": kind,
        "rate_kg_per_week": rate,
        "matches": matches,
        "paused": paused,
        "message": message,
    }


def program_view(db: Session, user: User, profile: TrainingProfile, today: date) -> dict:
    program = build_program(
        profile.goal,
        profile.experience,
        profile.days_per_week,
        profile.session_minutes,
        profile.equipment,
        set(profile.avoid or []),
        dict(profile.swaps or {}),
        profile.split or "auto",
    )
    sets = _sets_by_exercise(db, user)
    kg = body_weight(db, user, today)
    weekdays = weekdays_for(profile.days_per_week, profile.weekdays)
    logged_days = sorted({r.performed_on for rows in sets.values() for r in rows})
    done_before_today = len([d for d in logged_days if d < today])
    kit = EQUIPMENT_INCLUDES[profile.equipment]
    reps = TARGET_REPS[profile.goal]
    high_rep = {
        p.exercise.key: reps + p.rir > performance.HIGH_REPS
        for s in program.sessions
        for p in s.exercises
        if p.exercise.loaded
    }
    forecasts = performance_forecasts(sets, high_rep, today)
    sessions = []
    for s in program.sessions:
        items = []
        for slot, p in zip(s.slots, s.exercises, strict=True):
            ex = p.exercise
            rows = sets.get(ex.key, [])
            history = _sessions(rows)
            trend = strength_trend(rows) if ex.loaded else []
            items.append(
                {
                    "slot": slot,
                    "key": ex.key,
                    "name": ex.name,
                    "primary": ex.primary,
                    "secondary": list(ex.secondary),
                    "equipment": ex.equipment,
                    "loaded": ex.loaded,
                    "cue": ex.cue,
                    "sets": p.sets,
                    "reps_low": p.reps_low,
                    "reps_high": p.reps_high,
                    "rir": p.rir,
                    "rest_s": p.rest_s,
                    "prescription": prescription(ex.key, rows, profile.goal, today, p.rir),
                    "last": history[-1] if history else None,
                    "logged_today": next((h for h in history if h["date"] == today), None),
                    "kcal_per_set": round(set_kcal(kg, p.rest_s), 1) if kg else None,
                    "e1rm": trend[-1] if trend else None,
                    "forecast": forecasts.get(ex.key),
                    "alternatives": [
                        {"key": e.key, "name": e.name}
                        for e in EXERCISES
                        if e.pattern == ex.pattern
                        and e.key != ex.key
                        and e.equipment in kit
                        and e.level <= LEVEL[profile.experience]
                        and e.key not in (profile.avoid or [])
                    ],
                }
            )
        kcal = round(sum(p.sets * set_kcal(kg, p.rest_s) for p in s.exercises)) if kg else None
        sessions.append(
            {
                "day": s.day,
                "weekday": weekdays[s.day - 1],
                "template": s.template,
                "name": s.name,
                "minutes": s.minutes,
                "kcal": kcal,
                "exercises": items,
            }
        )
    week_start = today - timedelta(days=today.weekday())
    weekly_cardio_minutes = int(
        db.scalar(
            select(func.coalesce(func.sum(CardioSession.minutes), 0)).where(
                CardioSession.user_id == user.id,
                CardioSession.day >= week_start,
                CardioSession.day <= today,
            )
        )
        or 0
    )
    return {
        "sessions": sessions,
        "weekly_sets": {k: round(v, 1) for k, v in sorted(program.weekly_sets.items())},
        "notes": program.notes,
        # Rotate through the week's sessions in order; a session started today stays the suggestion today.
        "next_day": done_before_today % len(sessions) + 1,
        "trained_days_total": len(logged_days),
        # For the Train ring: days with logged sets this week (Monday on), against the sessions planned.
        "week_sessions_done": len([d for d in logged_days if week_start <= d <= today]),
        "week_sessions_planned": len(sessions),
        "weekly_cardio_minutes": weekly_cardio_minutes,
        "diet": diet_link(user, profile, today),
        "split": profile.split or "auto",
        "split_label": SPLIT_LABELS[profile.split or "auto"],
        # The session planned for today's weekday, or null on a rest day.
        "today_day": next((s["day"] for s in sessions if s["weekday"] == today.weekday()), None),
        "kcal_today": training_kcal_on(db, user, today),
    }
