"""Web push: the public key, a device's subscription, reminder switches and a test message."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import get_settings
from app.db import get_db
from app.models import PushSubscription, User
from app.ratelimit import rate_limit
from app.schemas import PushConfigOut, PushSubscriptionIn, ReminderPrefs
from app.services.reminders import Reminder, push_enabled, send_to_user

router = APIRouter(prefix="/api/push", tags=["push"])
test_limit = rate_limit("push-test", capacity=3, per_seconds=300)
MAX_DEVICES = 5


def _require_push() -> None:
    if not push_enabled():
        raise HTTPException(404, "Reminders aren't set up on this server")


def _prefs(user: User) -> ReminderPrefs:
    return ReminderPrefs(weigh_in=user.remind_weigh_in, meals=user.remind_meals, workout=user.remind_workout)


@router.get("/config", response_model=PushConfigOut)
def config(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    devices = db.scalars(select(PushSubscription.endpoint).where(PushSubscription.user_id == user.id)).all()
    return PushConfigOut(
        public_key=get_settings().vapid_public_key if push_enabled() else None,
        devices=len(devices),
        prefs=_prefs(user),
    )


@router.put("/subscription", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(_require_push)])
def subscribe(body: PushSubscriptionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_demo:
        raise HTTPException(403, "Demo accounts can't get reminders. Create an account to turn them on.")
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        count = len(db.scalars(select(PushSubscription.id).where(PushSubscription.user_id == user.id)).all())
        if count >= MAX_DEVICES:
            raise HTTPException(409, f"Reminders are on for {MAX_DEVICES} devices already. Turn one off first.")
        db.add(PushSubscription(user_id=user.id, endpoint=body.endpoint, p256dh=body.keys.p256dh, auth=body.keys.auth))
    else:  # the same browser signed in as someone else, or its keys changed
        sub.user_id, sub.p256dh, sub.auth = user.id, body.keys.p256dh, body.keys.auth
    db.commit()


@router.delete("/subscription", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(
    endpoint: str = Query(max_length=1000), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    sub = db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == endpoint, PushSubscription.user_id == user.id)
    )
    if sub is not None:
        db.delete(sub)
        db.commit()


@router.put("/prefs", response_model=ReminderPrefs)
def set_prefs(body: ReminderPrefs, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.remind_weigh_in, user.remind_meals, user.remind_workout = body.weigh_in, body.meals, body.workout
    db.commit()
    return _prefs(user)


@router.post("/test", dependencies=[Depends(_require_push), Depends(test_limit)])
def test(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sent = send_to_user(db, user, Reminder("meals", "Reminders are on", "This is how Smarty will nudge you.", "/me"))
    if sent == 0:
        raise HTTPException(409, "No device accepted the test. Turn reminders off and on again on this device.")
    return {"sent": sent}
