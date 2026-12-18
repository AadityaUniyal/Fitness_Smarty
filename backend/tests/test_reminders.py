"""Push reminders: only for habits people already have, at most two a day, never twice per slot, and the
subscription API is scoped to the signed-in user."""

from datetime import date, timedelta

import pytest

import app.services.reminders as reminders
from app.config import get_settings
from app.db import SessionLocal
from app.models import LogEntry, PushLog, User, WeightEntry
from app.routers.jobs import reminder_slot

DAY = date.today()
SUB = {"endpoint": "https://push.example.com/send/abc123456789", "keys": {"p256dh": "p" * 40, "auth": "a" * 16}}


@pytest.fixture
def push_on(monkeypatch):
    sent: list[tuple[int, str]] = []
    monkeypatch.setattr(get_settings(), "vapid_public_key", "B" + "k" * 80)
    monkeypatch.setattr(get_settings(), "vapid_private_key", "secret-private-key")
    monkeypatch.setattr(reminders, "send_to_user", lambda db, user, r: sent.append((user.id, r.kind)) or 1)
    import app.routers.push as push_router

    monkeypatch.setattr(push_router, "send_to_user", lambda db, user, r: sent.append((user.id, r.kind)) or 1)
    return sent


def _user_id(client, headers) -> int:
    return client.get("/api/me", headers=headers).json()["id"]


def _weigh(db, user_id, days):
    # Onboarding saved today's weight; these tests start from "not weighed today".
    db.query(WeightEntry).filter_by(user_id=user_id, measured_on=DAY).delete()
    for d in days:
        db.add(WeightEntry(user_id=user_id, measured_on=DAY - timedelta(days=d), weight_kg=62))


def test_slots():
    assert [reminder_slot(h) for h in (8, 13, 19)] == ["morning", "lunch", "evening"]


def test_hidden_without_keys(client, auth):
    cfg = client.get("/api/push/config", headers=auth).json()
    assert cfg["public_key"] is None
    assert client.put("/api/push/subscription", headers=auth, json=SUB).status_code == 404


def test_weigh_in_only_for_people_who_weigh(client, onboarded, push_on):
    uid = _user_id(client, onboarded)
    with SessionLocal() as db:
        user = db.get(User, uid)
        _weigh(db, uid, [1, 3])
        db.commit()
        assert reminders.choose(db, user, DAY, "morning") is None  # 2 weigh-ins in 14 days: not a habit yet
        _weigh(db, uid, [5])
        db.commit()
        assert reminders.choose(db, user, DAY, "morning").kind == "weigh_in"
        db.add(WeightEntry(user_id=uid, measured_on=DAY, weight_kg=62))  # already weighed today
        db.commit()
        assert reminders.choose(db, user, DAY, "morning") is None
        user.remind_weigh_in = False
        db.query(WeightEntry).filter_by(user_id=uid, measured_on=DAY).delete()
        db.commit()
        assert reminders.choose(db, user, DAY, "morning") is None


def test_meal_reminder_needs_a_logging_habit(client, onboarded, push_on):
    uid = _user_id(client, onboarded)
    with SessionLocal() as db:
        user = db.get(User, uid)
        assert reminders.choose(db, user, DAY, "lunch") is None
        for d in (1, 2, 4):
            db.add(
                LogEntry(
                    user_id=uid,
                    eaten_on=DAY - timedelta(days=d),
                    meal="lunch",
                    food_code="x",
                    name="Dal",
                    portion_text="1 katori",
                    grams=100,
                    kcal=100,
                    protein_g=5,
                    carbs_g=10,
                    fat_g=3,
                )
            )
        db.commit()
        assert reminders.choose(db, user, DAY, "lunch").kind == "meals"


def test_subscribe_send_and_limits(client, onboarded, push_on):
    uid = _user_id(client, onboarded)
    assert client.put("/api/push/subscription", headers=onboarded, json=SUB).status_code == 204
    cfg = client.get("/api/push/config", headers=onboarded).json()
    assert cfg["devices"] == 1 and cfg["public_key"]
    assert client.post("/api/push/test", headers=onboarded).json() == {"sent": 1}
    with SessionLocal() as db:
        _weigh(db, uid, [1, 2, 3])
        db.commit()
        assert reminders.run_slot(db, DAY, "morning") == (1, 0)
        assert reminders.run_slot(db, DAY, "morning") == (0, 0)  # never twice in a slot
        db.add(PushLog(user_id=uid, day=DAY, slot="lunch", kind="meals", sent=1))
        db.commit()
        assert reminders.run_slot(db, DAY, "evening") == (0, 0)  # two today already
    r = client.put("/api/push/prefs", headers=onboarded, json={"weigh_in": False, "meals": True, "workout": True})
    assert r.json()["weigh_in"] is False
    client.delete("/api/push/subscription", headers=onboarded, params={"endpoint": SUB["endpoint"]})
    assert client.get("/api/push/config", headers=onboarded).json()["devices"] == 0


def test_demo_accounts_cannot_subscribe(client, push_on):
    demo = client.post(f"/api/auth/demo?today={DAY}").json()["access_token"]
    r = client.put("/api/push/subscription", headers={"Authorization": f"Bearer {demo}"}, json=SUB)
    assert r.status_code == 403
