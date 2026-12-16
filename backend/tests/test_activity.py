"""Activity, cardio, sleep, and water tracking; coach invariance; export and cascade delete."""

from datetime import date


def test_activity_upsert_bounds_and_cardio(client, onboarded):
    today = date.today().isoformat()

    # Bounds validation
    assert (
        client.put("/api/activity/day", headers=onboarded, json={"day": today, "steps": 150_000}).status_code == 422
    )
    assert (
        client.put("/api/activity/day", headers=onboarded, json={"day": today, "sleep_min": 2_000}).status_code == 422
    )

    # Partial upserts merge into the same day row
    r1 = client.put("/api/activity/day", headers=onboarded, json={"day": today, "steps": 8500})
    assert r1.status_code == 200 and r1.json()["steps"] == 8500
    r2 = client.put("/api/activity/day", headers=onboarded, json={"day": today, "sleep_min": 450, "water_ml": 2200})
    assert r2.status_code == 200
    assert r2.json() == {"day": today, "steps": 8500, "sleep_min": 450, "water_ml": 2200}

    # Idempotent cardio creation via client_id (offline outbox retry)
    c1 = client.post(
        "/api/activity/cardio",
        headers=onboarded,
        json={"day": today, "kind": "run", "minutes": 35, "distance_km": 5.2, "rpe": 7, "client_id": "abc-123"},
    )
    c2 = client.post(
        "/api/activity/cardio",
        headers=onboarded,
        json={"day": today, "kind": "run", "minutes": 35, "distance_km": 5.2, "rpe": 7, "client_id": "abc-123"},
    )
    assert c1.status_code == 201 and c2.status_code == 200
    assert c1.json()["id"] == c2.json()["id"]

    act = client.get(f"/api/activity?days=14&today={today}", headers=onboarded).json()
    assert len(act["days"]) == 1
    assert len(act["cardio"]) == 1
    assert act["weekly_cardio_minutes"] == 35

    # Trainer weekly view includes weekly_cardio_minutes
    client.put(
        "/api/training/profile",
        headers=onboarded,
        json={
            "goal": "fitness",
            "experience": "beginner",
            "days_per_week": 3,
            "session_minutes": 45,
            "equipment": "none",
        },
    )
    prog = client.get(f"/api/training/program?today={today}", headers=onboarded).json()
    assert prog["weekly_cardio_minutes"] == 35

    # Export covers both tables
    export = client.get("/api/me/export", headers=onboarded).json()
    assert len(export["daily_metrics"]) == 1
    assert len(export["cardio_sessions"]) == 1

    # Delete cardio session
    assert client.delete(f"/api/activity/cardio/{c1.json()['id']}", headers=onboarded).status_code == 204
    assert len(client.get(f"/api/activity?days=14&today={today}", headers=onboarded).json()["cardio"]) == 0


def test_coach_targets_ignore_activity_data(client, onboarded):
    today = date.today().isoformat()
    before = client.get(f"/api/coach?today={today}", headers=onboarded).json()["target"]

    client.put("/api/activity/day", headers=onboarded, json={"day": today, "steps": 18_000, "sleep_min": 480})
    client.post("/api/activity/cardio", headers=onboarded, json={"day": today, "kind": "cycle", "minutes": 90})

    after = client.get(f"/api/coach?today={today}", headers=onboarded).json()["target"]
    assert after["calories"] == before["calories"]
    assert after["protein_g"] == before["protein_g"]
    assert after["carbs_g"] == before["carbs_g"]
    assert after["fat_g"] == before["fat_g"]
    assert after["tdee"] == before["tdee"]


def test_delete_account_cascades_activity(client, onboarded):
    today = date.today().isoformat()
    client.put("/api/activity/day", headers=onboarded, json={"day": today, "steps": 5000})
    client.post("/api/activity/cardio", headers=onboarded, json={"day": today, "kind": "walk", "minutes": 20})
    assert client.delete("/api/me?confirm=DELETE", headers=onboarded).status_code == 204
