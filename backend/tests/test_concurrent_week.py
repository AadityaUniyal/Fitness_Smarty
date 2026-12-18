"""Two requests making this week's target or roadmap decision at once: the second uses the first one's row.

Me and Home each load /api/today and /api/goal together; right after a profile change (or at the start of a
week) both found no row for the week, both made one, and the second insert failed with a unique-key error (500).
Here a second session saves the row in the gap between the first one's check and its insert.
"""

from datetime import date

from app.db import SessionLocal
from app.models import PlanDecision, User, WeeklyTarget
from app.services import coach_service, roadmap_service
from app.services.coach_service import target_for_week, week_start


def _fresh_week(client, headers) -> tuple[int, date]:
    """A user with a roadmap and no target or decision saved yet for this week."""
    assert client.put("/api/goal", headers=headers, json={"look": "slim"}).status_code == 200
    uid = client.get("/api/me", headers=headers).json()["id"]
    start = week_start(date.today())
    with SessionLocal() as db:
        db.query(WeeklyTarget).filter(WeeklyTarget.user_id == uid, WeeklyTarget.week_start == start).delete()
        db.query(PlanDecision).filter(PlanDecision.user_id == uid, PlanDecision.week_start == start).delete()
        db.commit()
    return uid, start


def test_a_target_made_at_the_same_time_elsewhere_is_used(client, onboarded, monkeypatch):
    uid, start = _fresh_week(client, onboarded)
    real_estimate = coach_service._estimate
    raced = []

    def estimate_then_lose_the_race(db, user, as_of):
        if not raced:  # the other request computes and saves this week's target first
            raced.append(True)
            with SessionLocal() as other:
                raced.append(target_for_week(other, other.get(User, uid), start).calories)
        return real_estimate(db, user, as_of)

    monkeypatch.setattr(coach_service, "_estimate", estimate_then_lose_the_race)
    with SessionLocal() as db:
        row = target_for_week(db, db.get(User, uid), start)
        assert row.calories == raced[1]
        assert db.query(WeeklyTarget).filter(WeeklyTarget.user_id == uid, WeeklyTarget.week_start == start).count() == 1


def test_a_roadmap_decision_made_at_the_same_time_elsewhere_is_used(client, onboarded, monkeypatch):
    uid, start = _fresh_week(client, onboarded)
    real_make_plan = roadmap_service.make_plan
    raced = []

    def plan_then_lose_the_race(db, user, goal, week, est, training):
        if not raced:
            raced.append(True)
            with SessionLocal() as other:
                decision, _, _ = roadmap_service.plan_for_week(other, other.get(User, uid), start)
                raced.append(decision.id)
        return real_make_plan(db, user, goal, week, est, training)

    monkeypatch.setattr(roadmap_service, "make_plan", plan_then_lose_the_race)
    with SessionLocal() as db:
        decision, _, _ = roadmap_service.plan_for_week(db, db.get(User, uid), start)
        assert decision.id == raced[1]
        assert db.query(PlanDecision).filter(PlanDecision.user_id == uid, PlanDecision.week_start == start).count() == 1
