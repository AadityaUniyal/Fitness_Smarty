"""The look a person is working towards, their roadmap, and optional tape measurements (Smarty v3)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.coach.body import navy_body_fat
from app.db import get_db
from app.models import BodyMeasurement, Goal, User
from app.routers.dates import client_today
from app.schemas import GoalIn, GoalOut, GoalPreviewIn, MeasurementIn, MeasurementOut, RoadmapOut, TapeIn
from app.services.coach_service import reset_current_target, target_for_week, week_start
from app.services.roadmap_service import (
    active_goal,
    clear_from,
    latest_weight,
    plan_for_week,
    preview_roadmap,
    starting_body_fat,
)

router = APIRouter(prefix="/api", tags=["goal"])


def _require_onboarded(user: User) -> None:
    if not user.onboarded:
        raise HTTPException(409, "Finish setting up your profile first")


def _tape_body_fat(user: User, tape: TapeIn | None) -> float | None:
    if tape is None:
        return None
    if user.sex == "female" and tape.hip_cm is None:
        raise HTTPException(422, "Add your hip measurement too: the formula for women uses waist, neck and hip")
    bf = navy_body_fat(user.sex, user.height_cm, tape.waist_cm, tape.neck_cm, tape.hip_cm)
    if bf is None:
        raise HTTPException(422, "Those measurements don't give a sensible reading; check them and try again")
    return bf


def _check_deadline(deadline: date | None, today: date) -> None:
    if deadline is not None and (deadline - today).days < 28:
        raise HTTPException(422, "Pick a date at least 4 weeks away, or leave it as whenever is realistic")


def _view(db: Session, user: User, today: date) -> RoadmapOut:
    goal = active_goal(db, user)
    if goal is None:
        return RoadmapOut(goal=None)
    start = week_start(today)
    target_for_week(db, user, start)  # makes this week's decision and target together
    plan = plan_for_week(db, user, start)
    decision = plan[0] if plan else None
    return RoadmapOut(
        goal=GoalOut.model_validate(goal),
        roadmap=decision.outputs if decision else None,
        reasons=decision.reasons if decision else [],
        week_start=start,
    )


@router.get("/goal", response_model=RoadmapOut)
def get_goal(
    today: date = Depends(client_today), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_onboarded(user)
    return _view(db, user, today)


@router.put("/goal", response_model=RoadmapOut)
def set_goal(
    body: GoalIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_onboarded(user)
    _check_deadline(body.deadline, today)
    weight = latest_weight(db, user, today)
    if weight is None:
        raise HTTPException(409, "Log your weight first")
    tape = _tape_body_fat(user, body.tape)
    if body.tape is not None:
        _save_measurement(db, user, today, body.tape)
    db.execute(update(Goal).where(Goal.user_id == user.id, Goal.active.is_(True)).values(active=False))
    db.add(
        Goal(
            user_id=user.id,
            look=body.look,
            start_date=today,
            start_weight=weight,
            start_body_fat=starting_body_fat(user, weight, today, body.body_type, tape),
            body_type="tape" if tape is not None else body.body_type,
            deadline=body.deadline,
        )
    )
    clear_from(db, user, week_start(today))
    db.commit()
    reset_current_target(db, user, today)
    return _view(db, user, today)


@router.post("/goal/preview")
def preview_goal(
    body: GoalPreviewIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_onboarded(user)
    _check_deadline(body.deadline, today)
    weight = latest_weight(db, user, today) or 70.0
    start_bf = starting_body_fat(user, weight, today, body.body_type, _tape_body_fat(user, body.tape))
    return preview_roadmap(db, user, body.look, body.deadline, start_bf, today)


def _save_measurement(db: Session, user: User, on: date, tape: TapeIn) -> BodyMeasurement:
    row = db.scalar(
        select(BodyMeasurement).where(BodyMeasurement.user_id == user.id, BodyMeasurement.measured_on == on)
    )
    if row is None:
        row = BodyMeasurement(user_id=user.id, measured_on=on, waist_cm=tape.waist_cm, neck_cm=tape.neck_cm)
        db.add(row)
    row.waist_cm, row.neck_cm, row.hip_cm = tape.waist_cm, tape.neck_cm, tape.hip_cm
    return row


def _measurement_out(user: User, row: BodyMeasurement) -> MeasurementOut:
    out = MeasurementOut.model_validate(row)
    out.body_fat = navy_body_fat(user.sex, user.height_cm, row.waist_cm, row.neck_cm, row.hip_cm)
    return out


@router.get("/body/measurements", response_model=list[MeasurementOut])
def list_measurements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(BodyMeasurement).where(BodyMeasurement.user_id == user.id).order_by(BodyMeasurement.measured_on)
    ).all()
    return [_measurement_out(user, r) for r in rows]


@router.put("/body/measurements", response_model=MeasurementOut)
def put_measurement(
    body: MeasurementIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_onboarded(user)
    if body.measured_on > today:
        raise HTTPException(422, "That date is in the future")
    _tape_body_fat(user, body)
    row = _save_measurement(db, user, body.measured_on, body)
    db.commit()
    return _measurement_out(user, row)
