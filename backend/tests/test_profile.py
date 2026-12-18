"""Saving the profile on Me: the goal fields are optional, and a roadmap's pace is kept."""

from app.db import SessionLocal
from app.models import User

DETAILS = {"name": "Asha", "sex": "female", "birth_year": 1998, "height_cm": 160, "weight_kg": 62, "activity": "light"}


def _me(client, headers):
    return client.get("/api/me", headers=headers).json()


def _set_pace(client, headers, kind: str, rate: float):
    """Stores a pace directly, as the roadmap does each week (it can pass 1 kg: its cap is 1% of body weight)."""
    with SessionLocal() as db:
        user = db.get(User, _me(client, headers)["id"])
        user.goal_kind, user.goal_rate_kg_per_week = kind, rate
        db.commit()


def test_details_save_without_goal_fields_and_keep_the_goal(client, onboarded):
    r = client.put("/api/me/profile", headers=onboarded, json={**DETAILS, "name": "Asha R"})
    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["goal_kind"], r.json()["goal_rate_kg_per_week"]) == ("Asha R", "lose", 0.4)


def test_a_first_profile_needs_a_goal(client, auth):
    r = client.put("/api/me/profile", headers=auth, json=DETAILS)
    assert r.status_code == 422
    assert "goal" in r.json()["detail"]
    assert _me(client, auth)["onboarded"] is False


def test_a_goal_to_lose_or_gain_needs_a_pace(client, onboarded):
    r = client.put("/api/me/profile", headers=onboarded, json={**DETAILS, "goal_kind": "gain"})
    assert r.status_code == 422
    ok = client.put("/api/me/profile", headers=onboarded, json={**DETAILS, "goal_kind": "maintain"})
    assert (ok.json()["goal_kind"], ok.json()["goal_rate_kg_per_week"]) == ("maintain", 0.0)


def test_a_pace_picked_by_hand_is_still_capped_at_1_kg(client, onboarded):
    r = client.put(
        "/api/me/profile", headers=onboarded, json={**DETAILS, "goal_kind": "lose", "goal_rate_kg_per_week": 1.07}
    )
    assert r.status_code == 422


def test_with_a_roadmap_the_profile_saves_and_keeps_its_pace(client, onboarded):
    assert client.put("/api/goal", headers=onboarded, json={"look": "slim"}).status_code == 200
    _set_pace(client, onboarded, "lose", 1.07)

    r = client.put("/api/me/profile", headers=onboarded, json={**DETAILS, "height_cm": 161})
    assert r.status_code == 200, r.text
    assert (r.json()["height_cm"], r.json()["goal_kind"], r.json()["goal_rate_kg_per_week"]) == (161, "lose", 1.07)

    # A goal sent by an older app is ignored while the roadmap runs.
    r = client.put(
        "/api/me/profile", headers=onboarded, json={**DETAILS, "goal_kind": "gain", "goal_rate_kg_per_week": 0.25}
    )
    assert r.status_code == 200, r.text
    assert (r.json()["goal_kind"], r.json()["goal_rate_kg_per_week"]) == ("lose", 1.07)
    target = client.get("/api/today", headers=onboarded).json()["target"]
    assert any("roadmap" in line for line in target["explanation"])
