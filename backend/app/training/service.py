"""The trainer's view of a user: their program with next loads, logged sets, strength trend and the diet link."""

from __future__ import annotations

import bisect
import math
from collections import OrderedDict, defaultdict
from datetime import date, timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.coach.day_split import split_week
from app.her import life_stage as stages
from app.models import CardioSession, LightDay, TrainingProfile, User, WeightEntry, WorkoutSet

from . import performance
from .exercises import BY_KEY, EQUIPMENT_INCLUDES, EXERCISES
from .prefs import keep_scores
from .program import (
    LEVEL,
    SCHEMES,
    SPLIT_LABELS,
    SPLIT_STYLES,
    WORK_SECONDS_PER_SET,
    build_custom,
    build_program,
    weekdays_for,
)
from .strength import SetLog, autoregulate, round_to, track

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


def light_days(db: Session, user: User) -> set[date]:
    return set(db.scalars(select(LightDay.day).where(LightDay.user_id == user.id)))


def without_light_days(rows: list[WorkoutSet], light: set[date]) -> list[WorkoutSet]:
    """The sets progression reads: everything except days marked lighter."""
    return [r for r in rows if r.performed_on not in light] if light else rows


# A lighter day: about a tenth off the load, one set fewer and two more reps in reserve. Enough to feel easier on a
# low day without turning the session into nothing; the sets logged are kept out of progression.
LIGHT_LOAD = 0.9
LIGHT_EXTRA_RIR = 2
MAX_RIR = 5


def lighter(item: dict) -> dict:
    """The same exercise, eased for a lighter day."""
    item = dict(item)
    item["sets"] = max(1, item["sets"] - 1)
    item["rir"] = min(item["rir"] + LIGHT_EXTRA_RIR, MAX_RIR)
    p = dict(item["prescription"])
    p["rir"] = min(p["rir"] + LIGHT_EXTRA_RIR, MAX_RIR)
    if p.get("weight_kg"):
        p["weight_kg"] = round_to(p["weight_kg"] * LIGHT_LOAD, item["increment_kg"] or 1.0)
        change = "about 10% less weight, "
    else:
        change = ""
    p["basis"] = "light_day"
    p["reason"] = (
        f"Lighter day: {change}one set fewer and {LIGHT_EXTRA_RIR} more reps in reserve. "
        "Today's sets won't change your next loads."
    )
    item["prescription"] = p
    return item


def after_birth(item: dict, rows: list[WorkoutSet], back: stages.Return) -> dict:
    """The same exercise while getting back to training after birth (see app.her.life_stage).

    While easing: one set fewer, with the reserve already raised in the prescription. An exercise last done before
    the birth starts at about 70% of that weight; once there is a session after the birth, the load rule works
    from it, so the easing doesn't compound."""
    item = dict(item)
    p = dict(item["prescription"])
    notes = []
    last = max((r.performed_on for r in rows if r.weight_kg), default=None)
    if p.get("weight_kg") and last is not None and last < back.birth:
        p["weight_kg"] = round_to(p["weight_kg"] * stages.FIRST_LOAD_AFTER_BIRTH, item["increment_kg"] or 1.0)
        notes.append("Your last session was before your baby was born, so start at about 70% of that weight.")
    if back.easing:
        item["sets"] = max(1, item["sets"] - 1)
        item["rir"] = p["rir"]
        notes.append(
            f"Easing back in after birth: one set fewer and {LIGHT_EXTRA_RIR} more reps in reserve"
            + (f" (week {back.week} of 6)." if back.week else " until your postnatal check, then for 6 weeks.")
        )
    if notes:
        p["basis"] = "after_birth"
        p["reason"] = " ".join([*notes, p["reason"]])
    item["prescription"] = p
    return item


def _after_birth_out(back: stages.Return | None, today: date) -> dict | None:
    if back is None:
        return None
    return {
        "phase": back.phase,
        "week": back.week,
        "weeks_since_birth": back.weeks_since_birth,
        "cleared_on": back.cleared_on,
        "running_from": back.running_from,
        "running_ok": today >= back.running_from,
    }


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
    lifts = tuple(
        performance.Lift(r.performed_on, r.exercise_key, r.weight_kg, r.reps, r.rir)
        for rows in sets.values()
        for r in rows
        if r.performed_on < today
    )
    key = (today, tuple(sorted(high_rep.items())), lifts)
    cached = _FORECAST_CACHE.get(key)
    if cached is not None:
        _FORECAST_CACHE.move_to_end(key)
    else:
        cached = _fit_forecasts(list(lifts), high_rep, today)
        _FORECAST_CACHE[key] = cached
        if len(_FORECAST_CACHE) > _FORECAST_CACHE_SIZE:
            _FORECAST_CACHE.popitem(last=False)
    return {k: dict(v) for k, v in cached.items()}


# Fitting the model is the slowest part of the program view: ~0.1 s on a laptop, over a second on a small shared
# CPU. It depends only on today's date and the sets logged before today, which change at most once a day per lift,
# so the fit is kept in memory under exactly those inputs. Any edit to past sets changes the key and refits.
_FORECAST_CACHE: OrderedDict[tuple, dict[str, dict]] = OrderedDict()
_FORECAST_CACHE_SIZE = 256


def _fit_forecasts(lifts: list[performance.Lift], high_rep: dict[str, bool], today: date) -> dict[str, dict]:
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


def day_target(db: Session, user: User, weekly, day: date) -> dict | None:
    """``day``'s calories and macros from the week's even target ``weekly`` (a WeeklyTarget row): more carbs on
    training days, fewer on rest days, same weekly total. None when there is nothing to move: no training
    program, the user switched it off, or pregnancy or breastfeeding (whose targets stay as set)."""
    profile = db.get(TrainingProfile, user.id)
    if profile is None or not profile.day_carbs or not user.sex:
        return None
    stage = stages.diet_stage(user, day)
    if stage and stage.active:
        return None
    training = set(weekdays_for(profile.days_per_week, profile.weekdays))
    t = split_week(weekly.calories, weekly.carbs_g, training, user.sex)[day.weekday()]
    if t.kind == "even":
        return None
    grams = abs(t.delta_kcal) // 4
    note = (
        f"Training day: {grams} g more carbs ({t.delta_kcal:+d} kcal) to fuel and refill after your session."
        if t.kind == "training"
        else f"Rest day: {grams} g fewer carbs ({t.delta_kcal:+d} kcal). Your week's total stays the same."
    )
    return {
        "kind": t.kind,
        "calories": t.calories,
        "protein_g": weekly.protein_g,
        "carbs_g": t.carbs_g,
        "fat_g": weekly.fat_g,
        "delta_kcal": t.delta_kcal,
        "note": note,
    }


def diet_link(user: User, profile: TrainingProfile, today: date) -> dict:
    kind, rate = DIET_FOR_GOAL[profile.goal]
    stage = stages.diet_stage(user, today)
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
        moved: set[tuple[int, str]] = set()
    else:
        args = (
            profile.goal,
            profile.experience,
            profile.days_per_week,
            profile.session_minutes,
            profile.equipment,
            set(profile.avoid or []),
            dict(profile.swaps or {}),
            profile.split if profile.split in SPLIT_STYLES else "auto",
        )
        program = build_program(*args, pref=keep_scores(db, user.id, today))
        # Slots whose exercise differs from the fixed order because of the user's ratings, to say so on the card.
        fixed = {
            (s.day, slot): p.exercise.key
            for s in build_program(*args).sessions
            for slot, p in zip(s.slots, s.exercises, strict=True)
        }
        moved = {
            (s.day, slot)
            for s in program.sessions
            for slot, p in zip(s.slots, s.exercises, strict=True)
            if slot not in (profile.swaps or {}) and fixed.get((s.day, slot)) != p.exercise.key
        }
    sets = _sets_by_exercise(db, user)
    light = light_days(db, user)
    # Progression, trends and forecasts read every set except those from lighter days.
    progress_sets = {k: without_light_days(rows, light) for k, rows in sets.items()}
    light_today = today in light
    back = stages.return_to_training(user, today)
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
    forecasts = performance_forecasts(progress_sets, high_rep, today)
    sessions = []
    for s in program.sessions:
        items = []
        for slot, p in zip(s.slots, s.exercises, strict=True):
            ex = p.exercise
            rows = sets.get(ex.key, [])
            progress_rows = progress_sets.get(ex.key, [])
            target_rir = min(p.rir + LIGHT_EXTRA_RIR, MAX_RIR) if back and back.easing else p.rir
            history = _sessions(rows)
            trend = strength_trend(progress_rows) if ex.loaded else []
            item = {
                "slot": slot,
                "key": ex.key,
                "name": ex.name,
                "primary": ex.primary,
                "secondary": list(ex.secondary),
                "equipment": ex.equipment,
                "loaded": ex.loaded,
                "increment_kg": ex.increment_kg,
                "cue": ex.cue,
                "sets": p.sets,
                "reps_low": p.reps_low,
                "reps_high": p.reps_high,
                "rir": p.rir,
                "rest_s": p.rest_s,
                "prescription": prescription(ex.key, progress_rows, profile.goal, today, target_rir),
                "last": history[-1] if history else None,
                "logged_today": next((h for h in history if h["date"] == today), None),
                "kcal_per_set": round(set_kcal(kg, p.rest_s), 1) if kg else None,
                "e1rm": trend[-1] if trend else None,
                "forecast": forecasts.get(ex.key),
                "from_ratings": (s.day, slot) in moved,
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
            if back:
                item = after_birth(item, progress_rows, back)
            items.append(lighter(item) if light_today else item)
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
        "light_today": light_today,
        "after_birth": _after_birth_out(back, today),
    }


def week_streak(session_days: set[date], planned: int, today: date) -> int:
    """Weeks in a row (Monday to Sunday) with at least `planned` training days, counting back from this week.

    This week counts once it reaches the plan; until then it doesn't break the streak, so the count starts from
    last week."""

    def monday(d: date) -> date:
        return d - timedelta(days=d.weekday())

    per_week: dict[date, int] = defaultdict(int)
    for d in session_days:
        if d <= today:
            per_week[monday(d)] += 1
    week = monday(today)
    streak = 0
    if per_week.get(week, 0) >= planned:
        streak = 1
    week -= timedelta(days=7)
    while per_week.get(week, 0) >= planned:
        streak += 1
        week -= timedelta(days=7)
    return streak


def workout_log(db: Session, user: User, profile: TrainingProfile, today: date, weeks: int) -> dict:
    """The last `weeks` weeks of training: each day's exercises and volume, weekly sets per muscle, the streak.

    A set counts when it has reps. Volume is weight x reps over loaded sets. Secondary muscles count half a set,
    as in the program's weekly sets. Calories use the latest weigh-in on or before each day."""
    first_week = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)
    rows = db.scalars(
        select(WorkoutSet)
        .where(WorkoutSet.user_id == user.id, WorkoutSet.reps > 0, WorkoutSet.performed_on <= today)
        .order_by(WorkoutSet.performed_on, WorkoutSet.exercise_key, WorkoutSet.set_index)
    ).all()
    all_days = {r.performed_on for r in rows}
    weights = db.execute(
        select(WeightEntry.measured_on, WeightEntry.weight_kg)
        .where(WeightEntry.user_id == user.id)
        .order_by(WeightEntry.measured_on)
    ).all()
    weigh_days = [w[0] for w in weights]
    rest_s = SCHEMES[profile.goal].rest_s

    def kg_on(d: date) -> float | None:
        i = bisect.bisect_right(weigh_days, d)
        return weights[i - 1][1] if i else None

    by_day: dict[date, list[WorkoutSet]] = defaultdict(list)
    for r in rows:
        if r.performed_on >= first_week:
            by_day[r.performed_on].append(r)

    days = []
    week_rows: dict[date, dict] = {
        first_week + timedelta(weeks=i): {"sessions": 0, "sets": 0, "volume_kg": 0.0, "muscles": defaultdict(float)}
        for i in range(weeks)
    }
    for d in sorted(by_day, reverse=True):
        sets = by_day[d]
        exercises: dict[str, list[WorkoutSet]] = defaultdict(list)
        for r in sets:
            exercises[r.exercise_key].append(r)
        volume = sum((r.weight_kg or 0) * r.reps for r in sets)
        kg = kg_on(d)
        items = []
        week = week_rows[d - timedelta(days=d.weekday())]
        for key, ex_sets in exercises.items():
            ex = BY_KEY.get(key)
            best = max(ex_sets, key=lambda r: ((r.weight_kg or 0), r.reps))
            items.append(
                {
                    "key": key,
                    "name": ex.name if ex else key,
                    "primary": ex.primary if ex else None,
                    "sets": len(ex_sets),
                    "best": {"weight_kg": best.weight_kg, "reps": best.reps},
                    "volume_kg": round(sum((r.weight_kg or 0) * r.reps for r in ex_sets)),
                }
            )
            if ex:
                week["muscles"][ex.primary] += len(ex_sets)
                for m in ex.secondary:
                    week["muscles"][m] += len(ex_sets) / 2
        week["sessions"] += 1
        week["sets"] += len(sets)
        week["volume_kg"] += volume
        days.append(
            {
                "date": d,
                "sets": len(sets),
                "volume_kg": round(volume),
                "kcal": round(len(sets) * set_kcal(kg, rest_s)) if kg else None,
                "exercises": items,
            }
        )
    return {
        "weeks": [
            {
                "start": start,
                "sessions": w["sessions"],
                "sets": w["sets"],
                "volume_kg": round(w["volume_kg"]),
                "muscles": {m: round(v, 1) for m, v in sorted(w["muscles"].items())},
            }
            for start, w in sorted(week_rows.items())
        ],
        "days": days,
        "planned_per_week": profile.days_per_week,
        "streak_weeks": week_streak(all_days, profile.days_per_week, today),
        "total_sessions": len(all_days),
    }
