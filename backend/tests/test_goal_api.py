"""Goal, roadmap, tape measurements and scheduled jobs through the API (Smarty v3)."""

from datetime import date, timedelta

from app.config import get_settings
from app.db import SessionLocal
from app.models import JobRun, PlanDecision
from app.services.roadmap_service import MODEL_VERSION


def _today(client, headers):
    return date.fromisoformat(client.get("/api/today", headers=headers).json()["date"])


def test_goal_needs_onboarding_and_starts_empty(client, auth, onboarded):
    assert client.get("/api/goal", headers=onboarded).json()["goal"] is None


def test_setting_a_look_makes_a_roadmap_and_drives_the_weekly_target(client, onboarded):
    r = client.put("/api/goal", headers=onboarded, json={"look": "slim", "body_type": "average"})
    assert r.status_code == 200, r.text
    body = r.json()
    rm = body["roadmap"]
    assert body["goal"]["look"] == "slim"
    assert rm["phases"] and rm["path"] and rm["band"] == [0.21, 0.27]
    # A 62 kg, 160 cm woman starts around 30% body fat by the BMI estimate, so the plan leans out first.
    assert rm["this_week"]["kind"] == "lean_out"
    assert body["reasons"]

    today = client.get("/api/today", headers=onboarded).json()
    target = today["target"]
    # Lean-out protein is 2.0 g per kg (124 g), above the old flat 1.6 (99 g); the 35%-of-calories cap may trim it.
    assert round(1.6 * 62) < target["protein_g"] <= round(2.0 * 62)
    assert any("roadmap" in line for line in target["explanation"])
    me = client.get("/api/me", headers=onboarded).json()
    assert me["goal_kind"] == "lose"

    with SessionLocal() as db:
        rows = db.query(PlanDecision).all()
        assert any(d.model_version == MODEL_VERSION and "cov" in d.inputs for d in rows)


def test_changing_the_look_replans_this_week(client, onboarded):
    client.put("/api/goal", headers=onboarded, json={"look": "slim"})
    first = client.get("/api/today", headers=onboarded).json()["target"]
    r = client.put("/api/goal", headers=onboarded, json={"look": "healthy"})
    assert r.json()["roadmap"]["this_week"]["kind"] == "maintain"
    second = client.get("/api/today", headers=onboarded).json()["target"]
    assert second["calories"] != first["calories"] or second["protein_g"] != first["protein_g"]


def test_preview_saves_nothing(client, onboarded):
    r = client.post("/api/goal/preview", headers=onboarded, json={"look": "muscular"})
    assert r.status_code == 200, r.text
    assert r.json()["look"] == "muscular" and r.json()["reasons"]
    assert client.get("/api/goal", headers=onboarded).json()["goal"] is None


def test_deadline_must_be_four_weeks_away(client, onboarded):
    today = _today(client, onboarded)
    soon = (today + timedelta(days=10)).isoformat()
    assert client.put("/api/goal", headers=onboarded, json={"look": "fit", "deadline": soon}).status_code == 422
    later = (today + timedelta(days=120)).isoformat()
    r = client.put("/api/goal", headers=onboarded, json={"look": "fit", "deadline": later})
    assert r.status_code == 200 and r.json()["goal"]["deadline"] == later


def test_tape_measurements_for_women_need_hip(client, onboarded):
    tape = {"waist_cm": 74, "neck_cm": 32}
    assert client.put("/api/goal", headers=onboarded, json={"look": "fit", "tape": tape}).status_code == 422
    r = client.put("/api/goal", headers=onboarded, json={"look": "fit", "tape": tape | {"hip_cm": 98}})
    assert r.status_code == 200, r.text
    assert r.json()["goal"]["body_type"] == "tape"
    listed = client.get("/api/body/measurements", headers=onboarded).json()
    assert len(listed) == 1 and 0.15 < listed[0]["body_fat"] < 0.40


def test_measurements_can_be_added_and_refuse_nonsense(client, onboarded):
    today = _today(client, onboarded)
    ok = {"measured_on": today.isoformat(), "waist_cm": 75, "neck_cm": 32, "hip_cm": 97}
    assert client.put("/api/body/measurements", headers=onboarded, json=ok).status_code == 200
    future = ok | {"measured_on": (today + timedelta(days=2)).isoformat()}
    assert client.put("/api/body/measurements", headers=onboarded, json=future).status_code == 422
    silly = ok | {"waist_cm": 40, "neck_cm": 60, "hip_cm": 50}
    assert client.put("/api/body/measurements", headers=onboarded, json=silly).status_code == 422


def test_demo_account_has_a_roadmap(client):
    token = client.post("/api/auth/demo").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    body = client.get("/api/goal", headers=headers).json()
    assert body["goal"]["look"] == "slim"
    assert body["roadmap"]["estimate"]["body_fat_sd"] > 0


def test_jobs_are_off_without_a_token_and_idempotent_with_one(client, onboarded):
    settings = get_settings()
    assert client.post("/api/jobs/weekly-replan").status_code == 404
    client.put("/api/goal", headers=onboarded, json={"look": "slim"})
    settings.job_token = "job-secret-for-tests"
    try:
        assert client.post("/api/jobs/weekly-replan", headers={"X-Job-Token": "wrong"}).status_code == 401
        good = {"X-Job-Token": "job-secret-for-tests"}
        first = client.post("/api/jobs/weekly-replan", headers=good)
        assert first.status_code == 200, first.text
        assert first.json()["status"] == "done" and first.json()["processed"] >= 1
        again = client.post("/api/jobs/weekly-replan", headers=good).json()
        assert again["skipped"] is True
        assert client.post("/api/jobs/cleanup", headers=good).json()["status"] == "done"
        assert client.post("/api/jobs/nope", headers=good).status_code == 404
        with SessionLocal() as db:
            assert db.query(JobRun).filter(JobRun.job == "weekly-replan").count() == 1
    finally:
        settings.job_token = ""
