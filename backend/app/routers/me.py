from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.age import is_adult, latest_adult_birth_year
from app.auth import (
    SignedIn,
    current_session,
    get_current_user,
    hash_password,
    require_recent_sign_in,
    revoke_sessions,
    verify_password,
)
from app.db import get_db
from app.models import (
    CardioSession,
    DailyMetric,
    ExerciseFeedback,
    HerVault,
    LabelledMeal,
    LightDay,
    LogEntry,
    MatchFeedback,
    MealPlan,
    ProductEvent,
    TrainingProfile,
    User,
    WeeklyTarget,
    WeightEntry,
    WorkoutSet,
)
from app.ratelimit import rate_limit
from app.routers.dates import client_today
from app.schemas import (
    CardioSessionOut,
    DailyMetricOut,
    HerVaultOut,
    LogEntryOut,
    PasswordChangeIn,
    ProfileIn,
    TokenOut,
    TrainingProfileOut,
    UserOut,
    WeightOut,
)
from app.services.coach_service import reset_current_target
from app.services.roadmap_service import active_goal

router = APIRouter(prefix="/api/me", tags=["account"])
password_limit = rate_limit("password", capacity=5, per_seconds=300)


@router.get("", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.put("/profile", response_model=UserOut)
def update_profile(
    body: ProfileIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not is_adult(body.birth_year, today):
        raise HTTPException(422, f"Smarty is for adults: born in {latest_adult_birth_year(today)} or earlier.")
    was_onboarded = user.onboarded
    for field in ("name", "sex", "birth_year", "height_cm", "activity"):
        setattr(user, field, getattr(body, field))
    # With a roadmap the weekly pace comes from it and the goal fields follow it each week (roadmap_service), so a
    # goal sent here would only show the wrong thing until then.
    if active_goal(db, user) is None:
        if body.goal_kind is None:
            if user.goal_kind is None:
                raise HTTPException(422, "Choose a goal: lose, keep or gain weight.")
        elif body.goal_kind == "maintain":
            user.goal_kind, user.goal_rate_kg_per_week = "maintain", 0.0
        elif body.goal_rate_kg_per_week is None:
            raise HTTPException(422, "Choose how fast.")
        else:
            user.goal_kind, user.goal_rate_kg_per_week = body.goal_kind, body.goal_rate_kg_per_week
    weight = db.scalar(select(WeightEntry).where(WeightEntry.user_id == user.id, WeightEntry.measured_on == today))
    if weight is None:
        db.add(WeightEntry(user_id=user.id, measured_on=today, weight_kg=body.weight_kg))
    else:
        weight.weight_kg = body.weight_kg
    if user.onboarded and not was_onboarded:
        # The first complete profile opens the app (the look comes after and is optional): setup is finished.
        events.record(db, user, events.SETUP_FINISHED)
    db.commit()
    reset_current_target(db, user, today)
    return user


@router.get("/export")
def export_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything stored about the user, as JSON."""
    entries = db.scalars(select(LogEntry).where(LogEntry.user_id == user.id).order_by(LogEntry.eaten_on)).all()
    weights = db.scalars(
        select(WeightEntry).where(WeightEntry.user_id == user.id).order_by(WeightEntry.measured_on)
    ).all()
    targets = db.scalars(
        select(WeeklyTarget).where(WeeklyTarget.user_id == user.id).order_by(WeeklyTarget.week_start)
    ).all()
    feedback = db.scalars(select(MatchFeedback).where(MatchFeedback.user_id == user.id).order_by(MatchFeedback.id))
    labels = db.scalars(select(LabelledMeal).where(LabelledMeal.labeller_id == user.id).order_by(LabelledMeal.id))
    vault = db.get(HerVault, user.id)
    training = db.get(TrainingProfile, user.id)
    sets = db.scalars(
        select(WorkoutSet).where(WorkoutSet.user_id == user.id).order_by(WorkoutSet.performed_on, WorkoutSet.id)
    )
    ex_feedback = db.scalars(
        select(ExerciseFeedback)
        .where(ExerciseFeedback.user_id == user.id)
        .order_by(ExerciseFeedback.rated_on, ExerciseFeedback.id)
    )
    daily_metrics = db.scalars(select(DailyMetric).where(DailyMetric.user_id == user.id).order_by(DailyMetric.day))
    cardio_sessions = db.scalars(
        select(CardioSession).where(CardioSession.user_id == user.id).order_by(CardioSession.day, CardioSession.id)
    )
    meal_plans = db.scalars(select(MealPlan).where(MealPlan.user_id == user.id).order_by(MealPlan.day))
    product_events = db.scalars(
        select(ProductEvent).where(ProductEvent.user_id == user.id).order_by(ProductEvent.day, ProductEvent.id)
    )
    return {
        "profile": UserOut.model_validate(user).model_dump(),
        "food_log": [LogEntryOut.model_validate(e).model_dump(mode="json") for e in entries],
        "weights": [WeightOut.model_validate(w).model_dump(mode="json") for w in weights],
        "weekly_targets": [
            {
                "week_start": t.week_start.isoformat(),
                "calories": t.calories,
                "tdee": t.tdee,
                "confidence": t.confidence,
                "explanation": t.explanation,
            }
            for t in targets
        ],
        # Suggestion vs. choice for items logged from a typed meal (used to measure food matching).
        "match_feedback": [
            {
                "said": f.said,
                "suggested_code": f.suggested_code,
                "candidates": f.candidates,
                "chosen_code": f.chosen_code,
                "parsed_grams": f.parsed_grams,
                "final_grams": f.final_grams,
                "created_at": f.created_at.isoformat(),
            }
            for f in feedback
        ],
        "labelled_meals": [{"author": m.author, "text": m.text, "status": m.status, "items": m.items} for m in labels],
        # Still encrypted: only the passphrase, which the server never had, can open it.
        "her_vault": HerVaultOut.model_validate(vault).model_dump(mode="json") if vault else None,
        "training_profile": TrainingProfileOut.model_validate(training).model_dump() if training else None,
        "workout_sets": [
            {
                "performed_on": s.performed_on.isoformat(),
                "exercise": s.exercise_key,
                "weight_kg": s.weight_kg,
                "reps": s.reps,
                "rir": s.rir,
            }
            for s in sets
        ],
        "exercise_feedback": [
            {
                "rated_on": f.rated_on.isoformat(),
                "exercise": f.exercise_key,
                "slot": f.slot,
                "rating": f.rating,
            }
            for f in ex_feedback
        ],
        # Days marked as lighter training days (dates only; no reason is ever stored).
        "light_days": [
            d.isoformat()
            for d in db.scalars(select(LightDay.day).where(LightDay.user_id == user.id).order_by(LightDay.day))
        ],
        "daily_metrics": [DailyMetricOut.model_validate(m).model_dump(mode="json") for m in daily_metrics],
        "cardio_sessions": [CardioSessionOut.model_validate(c).model_dump(mode="json") for c in cardio_sessions],
        "meal_plans": [
            {"day": p.day.isoformat(), "veg": p.veg, "method": p.method, "targets": p.targets, "items": p.items}
            for p in meal_plans
        ],
        # Sign-up funnel steps (app/events.py): the event and its day only, never anything about what was logged.
        "product_events": [{"event": e.event, "day": e.day.isoformat()} for e in product_events],
        "last_seen_on": user.last_seen_on.isoformat() if user.last_seen_on else None,
    }


@router.put("/password", response_model=TokenOut, dependencies=[Depends(password_limit)])
def change_password(
    body: PasswordChangeIn, session: SignedIn = Depends(current_session), db: Session = Depends(get_db)
):
    """Change the password and sign out every other device. Returns a new token for this one.

    The current password proves who is asking. An account without one (signed up with Google) proves it with a
    recent sign-in instead, or anyone holding a copied token could set a password and keep the account for good.
    Both refusals are a 403, not a 401: a 401 tells the app the session itself has ended.
    """
    user = session.user
    if user.is_demo:
        raise HTTPException(403, "Demo accounts have no password. Create an account to set one.")
    if user.has_password:
        if not verify_password(body.current_password, user.password_hash):
            raise HTTPException(403, "Your current password is wrong")
    else:
        require_recent_sign_in(session)
    if body.new_password == body.current_password:
        raise HTTPException(422, "Choose a new password that differs from the current one")
    user.password_hash = hash_password(body.new_password)
    token = revoke_sessions(user)
    db.commit()
    return TokenOut(access_token=token)


@router.post("/sessions/revoke", response_model=TokenOut)
def sign_out_everywhere(session: SignedIn = Depends(current_session), db: Session = Depends(get_db)):
    """Sign out every device, including ones you no longer have. Returns a new token for this one.

    Needs a recent sign-in: otherwise a copied token could sign the owner out and keep a fresh token for itself."""
    require_recent_sign_in(session)
    token = revoke_sessions(session.user)
    db.commit()
    return TokenOut(access_token=token)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    confirm: str = Query(..., description='Must be "DELETE"'),
    session: SignedIn = Depends(current_session),
    db: Session = Depends(get_db),
):
    """Needs a recent sign-in, except for demo accounts: they can't sign in again and are deleted after 24 hours
    anyway. No password alternative here: it would have to travel in the query string or a DELETE body, and
    query strings end up in proxy logs while some proxies drop DELETE bodies."""
    if confirm != "DELETE":
        raise HTTPException(422, "Pass confirm=DELETE to delete your account and all its data")
    if not session.user.is_demo:
        require_recent_sign_in(session)
    db.delete(session.user)
    db.commit()
