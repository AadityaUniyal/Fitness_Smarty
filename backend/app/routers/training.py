"""The trainer: a weekly program from the user's goal and kit, set logging, next loads and strength trend."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.her import life_stage as stages
from app.models import ExerciseFeedback, LightDay, TrainingProfile, User, WorkoutSet, WorkoutSetVersion
from app.routers.dates import client_today
from app.schemas import ExerciseFeedbackIn, SessionSetsIn, SwapIn, TrainingProfileIn, TrainingProfileOut
from app.services.coach_service import reset_current_target
from app.training.exercises import BY_KEY, EQUIPMENT_INCLUDES, EXERCISES
from app.training.service import (
    DIET_FOR_GOAL,
    _sessions,
    light_days,
    program_view,
    strength_trend,
    without_light_days,
    workout_log,
)
from app.versions import is_stale, recorded

router = APIRouter(prefix="/api/training", tags=["training"])


def _profile(db: Session, user: User) -> TrainingProfile:
    profile = db.get(TrainingProfile, user.id)
    if profile is None:
        raise HTTPException(404, "Set up your training first")
    return profile


@router.get("/profile", response_model=TrainingProfileOut)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _profile(db, user)


@router.put("/profile", response_model=TrainingProfileOut)
def put_profile(
    body: TrainingProfileIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    unknown = [k for k in body.avoid if k not in BY_KEY]
    if unknown:
        raise HTTPException(422, f"Unknown exercises: {', '.join(unknown)}")
    if body.custom_days:
        kit = EQUIPMENT_INCLUDES[body.equipment]
        keys = [k for d in body.custom_days for k in d.exercises]
        unknown = sorted({k for k in keys if k not in BY_KEY})
        if unknown:
            raise HTTPException(422, f"Unknown exercises: {', '.join(unknown)}")
        no_kit = sorted({BY_KEY[k].name for k in keys if BY_KEY[k].equipment not in kit})
        if no_kit:
            raise HTTPException(422, f"Your kit can't do: {', '.join(no_kit)}")
    profile = db.get(TrainingProfile, user.id)
    fields = body.model_dump(exclude={"sync_diet"})
    if profile is None:
        profile = TrainingProfile(user_id=user.id, swaps={}, **fields)
        db.add(profile)
    else:
        for name, value in fields.items():
            setattr(profile, name, value)
        if body.split == "custom":
            # Swaps on a custom split point at day and position; after an edit those may be other exercises.
            profile.swaps = {k: v for k, v in (profile.swaps or {}).items() if not k.startswith("custom")}
    if body.sync_diet and user.onboarded:
        stage = stages.diet_stage(user, today)
        if not (stage and stage.active):
            user.goal_kind, user.goal_rate_kg_per_week = DIET_FOR_GOAL[body.goal]
    db.commit()
    if body.sync_diet and user.onboarded:
        reset_current_target(db, user, today)
    return profile


@router.get("/program")
def program(today: date = Depends(client_today), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """This week's sessions, each exercise with its next load or reps, last session and strength estimate."""
    return program_view(db, user, _profile(db, user), today)


@router.put("/swap")
def swap(body: SwapIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = _profile(db, user)
    swaps = dict(profile.swaps or {})
    if body.exercise_key is None:
        swaps.pop(body.slot, None)
    else:
        ex = BY_KEY.get(body.exercise_key)
        if ex is None or body.slot.split(":")[-1] != ex.pattern:
            raise HTTPException(422, "That exercise doesn't fit this slot")
        swaps[body.slot] = body.exercise_key
    profile.swaps = swaps
    db.commit()
    return {"swaps": swaps}


@router.post("/feedback")
def feedback(body: ExerciseFeedbackIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Record per-day feedback for an exercise (idempotent per user, exercise, day).

    'pain' adds the exercise to `avoid` at once.
    """
    if body.exercise_key not in BY_KEY:
        raise HTTPException(422, "Unknown exercise")
    existing = (
        db.query(ExerciseFeedback)
        .filter(
            ExerciseFeedback.user_id == user.id,
            ExerciseFeedback.exercise_key == body.exercise_key,
            ExerciseFeedback.rated_on == body.rated_on,
        )
        .one_or_none()
    )
    if existing is None:
        db.add(
            ExerciseFeedback(
                user_id=user.id,
                exercise_key=body.exercise_key,
                slot=body.slot,
                rated_on=body.rated_on,
                rating=body.rating,
            )
        )
    else:
        existing.slot = body.slot
        existing.rating = body.rating

    avoided = False
    message = None
    if body.rating == "pain":
        profile = db.get(TrainingProfile, user.id)
        if profile is not None:
            avoid = list(profile.avoid or [])
            if body.exercise_key not in avoid:
                avoid.append(body.exercise_key)
                profile.avoid = avoid
            avoided = True
        message = "Removed from your plan. If the pain persists, see a qualified professional."

    db.commit()
    return {"saved": True, "rating": body.rating, "avoided": avoided, "message": message}


@router.get("/exercises")
def exercises():
    return [
        {
            "key": e.key,
            "name": e.name,
            "pattern": e.pattern,
            "primary": e.primary,
            "equipment": e.equipment,
            "level": e.level,
            "loaded": e.loaded,
        }
        for e in EXERCISES
    ]


@router.put("/sets")
def put_sets(body: SessionSetsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Replace one exercise's sets for one day (idempotent, so the client can simply resend).

    A save recorded on a device earlier than the one already stored gets 409 with the stored sets: two phones, or
    an offline queue that catches up late, cannot overwrite a newer workout with an older one."""
    ex = BY_KEY.get(body.exercise_key)
    if ex is None:
        raise HTTPException(422, "Unknown exercise")
    if ex.loaded and any(s.weight_kg is None and s.reps > 0 for s in body.sets):
        raise HTTPException(422, f"{ex.name} needs a weight for each set")
    when = recorded(body.recorded_at)
    version = db.scalar(
        select(WorkoutSetVersion).where(
            WorkoutSetVersion.user_id == user.id,
            WorkoutSetVersion.exercise_key == body.exercise_key,
            WorkoutSetVersion.performed_on == body.performed_on,
        )
    )
    if version is not None and is_stale(when, version.recorded_at):
        stored = db.scalars(
            select(WorkoutSet)
            .where(
                WorkoutSet.user_id == user.id,
                WorkoutSet.exercise_key == body.exercise_key,
                WorkoutSet.performed_on == body.performed_on,
            )
            .order_by(WorkoutSet.set_index)
        ).all()
        raise HTTPException(
            409,
            {
                "message": "A newer save of this exercise is already stored",
                "sets": [{"weight_kg": s.weight_kg, "reps": s.reps, "rir": s.rir} for s in stored],
            },
        )
    if version is None:
        db.add(
            WorkoutSetVersion(
                user_id=user.id, exercise_key=body.exercise_key, performed_on=body.performed_on, recorded_at=when
            )
        )
    else:
        version.recorded_at = when
    db.execute(
        delete(WorkoutSet).where(
            WorkoutSet.user_id == user.id,
            WorkoutSet.exercise_key == body.exercise_key,
            WorkoutSet.performed_on == body.performed_on,
        )
    )
    for i, s in enumerate(body.sets):
        db.add(
            WorkoutSet(
                user_id=user.id,
                performed_on=body.performed_on,
                exercise_key=body.exercise_key,
                set_index=i,
                weight_kg=s.weight_kg if ex.loaded else None,
                reps=s.reps,
                rir=s.rir,
            )
        )
    db.commit()
    return {"saved": len(body.sets)}


@router.get("/history")
def history(
    exercise: str = Query(max_length=40), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if exercise not in BY_KEY:
        raise HTTPException(422, "Unknown exercise")
    rows = list(
        db.query(WorkoutSet)
        .filter(WorkoutSet.user_id == user.id, WorkoutSet.exercise_key == exercise)
        .order_by(WorkoutSet.performed_on, WorkoutSet.set_index)
    )
    return {
        "exercise": exercise,
        "name": BY_KEY[exercise].name,
        "sessions": _sessions(rows),
        "trend": strength_trend(without_light_days(rows, light_days(db, user))) if BY_KEY[exercise].loaded else [],
    }


@router.put("/light-day")
def mark_light_day(
    today: date = Depends(client_today), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Make today a lighter day: an eased plan, and today's sets kept out of progression. Anyone can choose one."""
    _profile(db, user)
    if db.get(LightDay, (user.id, today)) is None:
        db.add(LightDay(user_id=user.id, day=today))
        db.commit()
    return {"day": today, "light": True}


@router.delete("/light-day")
def clear_light_day(
    today: date = Depends(client_today), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Back to the normal plan for today; today's sets count toward progression again."""
    db.execute(delete(LightDay).where(LightDay.user_id == user.id, LightDay.day == today))
    db.commit()
    return {"day": today, "light": False}


@router.get("/log")
def log(
    weeks: int = Query(12, ge=1, le=52),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Workout history: each training day, weekly sets per muscle and volume, and the week streak."""
    return workout_log(db, user, _profile(db, user), today, weeks)


@router.delete("/profile", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove the training setup and every logged set."""
    db.execute(delete(WorkoutSet).where(WorkoutSet.user_id == user.id))
    db.execute(delete(LightDay).where(LightDay.user_id == user.id))
    profile = db.get(TrainingProfile, user.id)
    if profile:
        db.delete(profile)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
