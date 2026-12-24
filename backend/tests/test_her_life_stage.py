"""Life stages: ICMR-NIN 2020 additions, date checks, what they change in the coach, and the stages that don't."""

import math
from datetime import date, timedelta
from types import SimpleNamespace

from app.her.life_stage import describe, return_to_training, validate

TODAY = date(2026, 12, 16)


def test_pregnancy_weeks_trimesters_and_additions():
    due = TODAY + timedelta(days=280 - 7 * 21)  # 21 weeks done: week 22
    stage = describe("pregnant", due, TODAY)
    assert (stage.week, stage.trimester, stage.energy_kcal, stage.protein_g) == (22, 2, 350, 9.5)
    assert stage.label == "Week 22, 2nd trimester"
    early = describe("pregnant", TODAY + timedelta(days=280 - 7 * 5), TODAY)
    assert (early.trimester, early.energy_kcal, early.protein_g) == (1, 350, 0.0)
    late = describe("pregnant", TODAY + timedelta(days=20), TODAY)
    assert (late.trimester, late.protein_g) == (3, 22.0)


def test_breastfeeding_bands():
    assert describe("breastfeeding", TODAY - timedelta(days=60), TODAY).energy_kcal == 600
    assert describe("breastfeeding", TODAY - timedelta(days=60), TODAY).protein_g == 16.9
    later = describe("breastfeeding", TODAY - timedelta(days=250), TODAY)
    assert (later.energy_kcal, later.protein_g, later.months) == (520, 13.2, 8)
    assert describe("breastfeeding", TODAY - timedelta(days=400), TODAY).active is False


def test_overdue_pregnancy_needs_updating():
    stage = describe("pregnant", TODAY - timedelta(days=30), TODAY)
    assert stage.active is False and stage.energy_kcal == 0 and "passed" in stage.note


def test_impossible_dates():
    assert validate("pregnant", TODAY + timedelta(days=300), TODAY)
    assert validate("pregnant", TODAY - timedelta(days=30), TODAY)
    assert validate("pregnant", TODAY + timedelta(days=100), TODAY) is None
    assert validate("breastfeeding", TODAY + timedelta(days=1), TODAY)
    assert validate("breastfeeding", TODAY - timedelta(days=400), TODAY)


def _coach(client, headers):
    r = client.get("/api/coach", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_setting_pregnancy_changes_the_target(client, onboarded):
    before = _coach(client, onboarded)
    assert before["target"]["calories"] < before["formula_tdee"]  # the onboarded fixture is losing weight
    due = (date.today() + timedelta(days=150)).isoformat()
    r = client.put("/api/her/life-stage", headers=onboarded, json={"stage": "pregnant", "on": due})
    assert r.status_code == 200, r.text
    stage = r.json()["life_stage"]
    assert stage["active"] and stage["trimester"] == 2 and stage["energy_kcal"] == 350
    after = _coach(client, onboarded)
    assert abs(after["target"]["calories"] - (after["formula_tdee"] + 350)) <= 5
    assert after["forecast"] is None
    assert after["target"]["protein_g"] == math.ceil(0.83 * 62 + 9.5)  # ICMR-NIN RDA + 2nd trimester
    assert any("doesn't set a weight-loss" in line for line in after["target"]["explanation"])
    assert client.get("/api/me/export", headers=onboarded).json()["profile"]["life_stage"] == "pregnant"

    sugg = client.get("/api/her/suggestions", headers=onboarded).json()
    assert sugg["status"] == "life_stage"

    r = client.put("/api/her/life-stage", headers=onboarded, json={"stage": None})
    assert r.status_code == 200 and r.json()["life_stage"] is None
    assert _coach(client, onboarded)["target"]["calories"] < after["target"]["calories"]


def test_life_stage_needs_a_valid_date_and_eligibility(client, onboarded):
    r = client.put("/api/her/life-stage", headers=onboarded, json={"stage": "breastfeeding"})
    assert r.status_code == 422
    future = (date.today() + timedelta(days=3)).isoformat()
    r = client.put("/api/her/life-stage", headers=onboarded, json={"stage": "breastfeeding", "on": future})
    assert r.status_code == 422 and "future" in r.json()["detail"]
    r = client.post(
        "/api/auth/register", json={"email": "stage-new@example.com", "password": "correct horse", "name": "N"}
    )
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.put("/api/her/life-stage", headers=fresh, json={"stage": None}).status_code == 403


def test_meal_patterns_describe_without_targets(client, onboarded):
    today = date.today().isoformat()
    r = client.post(
        "/api/log",
        headers=onboarded,
        json={
            "client_id": "3f1c2c56-1b1a-4a8e-9a54-7a0f0f6c0b11",
            "eaten_on": today,
            "meal": "breakfast",
            "items": [
                {
                    "grams": 50,
                    "portion_text": "1 bowl",
                    "custom_name": "Oats",
                    "custom_kcal": 190,
                    "custom_protein_g": 6.5,
                    "custom_carbs_g": 33,
                    "custom_fat_g": 3.5,
                }
            ],
        },
    )
    assert r.status_code in (200, 201), r.text
    out = client.get("/api/her/meals?days=7", headers=onboarded).json()
    assert out["logged_days"] == 1 and out["days_with"]["breakfast"] == 1
    meal = out["by_day"][0]["meals"][0]
    assert meal["meal"] == "breakfast" and meal["protein_g"] == 6.5
    assert out["fibre_coverage"] == 0  # a custom food: fibre unknown, and said so
    assert "target" not in str(out).lower()


def test_stages_without_diet_changes():
    after = describe("postpartum", TODAY - timedelta(days=50), TODAY)
    assert (after.active, after.energy_kcal, after.protein_g, after.months) == (True, 0, 0.0, 1)
    assert describe("postpartum", TODAY - timedelta(days=400), TODAY).active is False
    for kind in ("perimenopause", "postmenopause"):
        stage = describe(kind, None, TODAY)
        assert stage.active and stage.on is None and stage.energy_kcal == 0
        assert validate(kind, None, TODAY) is None
    assert validate("postpartum", None, TODAY) == "Pick your baby's birth date."
    assert validate("postpartum", TODAY - timedelta(days=400), TODAY)


def _user(kind, on, cleared=None):
    return SimpleNamespace(sex="female", life_stage=kind, life_stage_date=on, life_stage_cleared_on=cleared)


def test_return_to_training_phases():
    birth = TODAY - timedelta(days=40)
    waiting = return_to_training(_user("postpartum", birth), TODAY)
    assert waiting.phase == "recovery" and waiting.easing and waiting.weeks_since_birth == 5
    assert waiting.running_from == birth + timedelta(days=84)
    week2 = return_to_training(_user("breastfeeding", birth, TODAY - timedelta(days=9)), TODAY)
    assert (week2.phase, week2.week) == ("rebuild", 2)
    done = return_to_training(_user("postpartum", TODAY - timedelta(days=100), TODAY - timedelta(days=50)), TODAY)
    assert done.phase == "done" and not done.easing
    assert return_to_training(_user("pregnant", TODAY + timedelta(days=100)), TODAY) is None
    assert return_to_training(_user("postmenopause", None), TODAY) is None
    assert return_to_training(_user("postpartum", TODAY - timedelta(days=400)), TODAY) is None


def test_menopause_and_after_birth_leave_the_diet_alone(client, onboarded):
    before = _coach(client, onboarded)["target"]["calories"]
    for body in (
        {"stage": "perimenopause"},
        {"stage": "postmenopause", "on": "2020-01-01"},  # a date is ignored for these
        {"stage": "postpartum", "on": (date.today() - timedelta(days=30)).isoformat()},
    ):
        r = client.put("/api/her/life-stage", headers=onboarded, json=body)
        assert r.status_code == 200, r.text
        stage = r.json()["life_stage"]
        assert stage["kind"] == body["stage"] and stage["energy_kcal"] == 0
        if body["stage"] != "postpartum":
            assert stage["on"] is None
        coach = _coach(client, onboarded)
        assert coach["target"]["calories"] == before  # still the weight-loss target
        assert client.get("/api/her/suggestions", headers=onboarded).json()["status"] != "life_stage"


def test_clearance_after_birth(client, onboarded):
    today = date.today()
    assert (
        client.put("/api/her/life-stage/cleared", headers=onboarded, json={"on": today.isoformat()}).status_code == 409
    )
    birth = (today - timedelta(days=45)).isoformat()
    client.put("/api/her/life-stage", headers=onboarded, json={"stage": "breastfeeding", "on": birth})
    early = (today - timedelta(days=50)).isoformat()
    assert client.put("/api/her/life-stage/cleared", headers=onboarded, json={"on": early}).status_code == 422
    r = client.put("/api/her/life-stage/cleared", headers=onboarded, json={"on": today.isoformat()})
    assert r.status_code == 200 and r.json()["life_stage"]["cleared_on"] == today.isoformat()
    # Switching between breastfeeding and not keeps it (same birth); a different stage drops it.
    r = client.put("/api/her/life-stage", headers=onboarded, json={"stage": "postpartum", "on": birth})
    assert r.json()["life_stage"]["cleared_on"] == today.isoformat()
    assert client.get("/api/me/export", headers=onboarded).json()["profile"]["life_stage_cleared_on"]
    client.put("/api/her/life-stage", headers=onboarded, json={"stage": "perimenopause"})
    r = client.put("/api/her/life-stage", headers=onboarded, json={"stage": "postpartum", "on": birth})
    assert r.json()["life_stage"]["cleared_on"] is None
