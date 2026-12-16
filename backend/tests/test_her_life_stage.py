"""Pregnancy and breastfeeding: ICMR-NIN 2020 additions, date checks and what they change in the coach."""

import math
from datetime import date, timedelta

from app.her.life_stage import describe, validate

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
