from dataclasses import replace
from datetime import date
from types import SimpleNamespace

import pytest

from app.her import service
from app.her.reference import ADULT_WOMEN
from app.her.service import MIN_YEAR_GAP, eligibility
from app.nutrition.catalog import FoodRecord, get_catalog

MILK = "USDA171265"


def _profile(client, headers, **changes):
    body = {
        "name": "Asha",
        "sex": "female",
        "birth_year": 1998,
        "height_cm": 160,
        "weight_kg": 62,
        "activity": "light",
        "goal_kind": "maintain",
        "goal_rate_kg_per_week": 0,
    } | changes
    r = client.put("/api/me/profile", headers=headers, json=body)
    assert r.status_code == 200, r.text


def test_adult_woman_is_eligible(client, onboarded):
    assert client.get("/api/her/status", headers=onboarded).json() == {"eligible": True, "reason": None}


def test_men_and_unfinished_profiles_are_not_let_in(client, auth):
    status = client.get("/api/her/status", headers=auth).json()
    assert status["eligible"] is False and "profile" in status["reason"]
    _profile(client, auth, sex="male")
    status = client.get("/api/her/status", headers=auth).json()
    assert status["eligible"] is False
    r = client.get("/api/her/nutrients", headers=auth)
    assert r.status_code == 403 and r.json()["detail"] == status["reason"]


def test_minors_are_not_let_in(client, auth):
    _profile(client, auth, birth_year=2010)
    status = client.get("/api/her/status", headers=auth).json()
    assert status["eligible"] is False and "adults" in status["reason"]
    assert client.get("/api/her/nutrients", headers=auth).status_code == 403


@pytest.mark.parametrize(("birth_year", "eligible"), [(2007, True), (2008, False)])
def test_age_gate_only_admits_people_who_are_18_on_every_day_of_the_year(birth_year, eligible):
    today = date(2026, 1, 1)
    user = SimpleNamespace(onboarded=True, sex="female", birth_year=birth_year)
    assert today.year - 2007 == MIN_YEAR_GAP  # born on 31 Dec 2007, this person turned 18 the day before
    assert eligibility(user, today)[0] is eligible


def test_micronutrients_scale_with_grams_and_stay_unknown_when_missing():
    food = FoodRecord("X", "Palak", 23, 2.9, 3.6, 0.4, 2.2, None, None, "test", (), 2.7, 99.0, 194.0)
    assert food.micronutrients_for(50) == {"iron_mg": 1.35, "calcium_mg": 49.5, "folate_ug": 97.0}
    plain = FoodRecord("Y", "Ghee", 876, 0, 0, 99.5, 0, None, None, "test")
    assert plain.micronutrients_for(10) == {"iron_mg": None, "calcium_mg": None, "folate_ug": None}


def test_nutrient_summary_averages_logged_days_and_reports_coverage(client, onboarded, monkeypatch):
    # The test catalog has no INDB table and USDA staples carry no micronutrients yet, so give milk some.
    milk = replace(get_catalog().get(MILK), iron_mg_100g=0.0, calcium_mg_100g=120.0, folate_ug_100g=5.0)
    monkeypatch.setattr(
        service, "get_catalog", lambda: SimpleNamespace(get=lambda code: milk if code == MILK else None)
    )

    today = date.today()
    log = [
        {"food_code": MILK, "grams": 500},  # 305 kcal, 600 mg calcium
        {"grams": 100, "custom_name": "Ghar ka halwa", "custom_kcal": 305},  # custom: micronutrients unknown
    ]
    r = client.post("/api/log", headers=onboarded, json={"eaten_on": today.isoformat(), "meal": "lunch", "items": log})
    assert r.status_code == 201, r.text

    out = client.get("/api/her/nutrients?days=7", headers=onboarded).json()
    assert out["logged_days"] == 1
    assert out["coverage"] == 0.5  # half the calories came from a food with known micronutrients
    assert out["source"].startswith("ICMR-NIN 2020")
    by_key = {n["key"]: n for n in out["nutrients"]}
    assert [n["key"] for n in out["nutrients"]] == [r.key for r in ADULT_WOMEN]
    assert by_key["calcium_mg"]["average"] == 600.0
    assert by_key["calcium_mg"]["days_at_ear"] == 0  # EAR is 800 mg
    assert (by_key["iron_mg"]["ear"], by_key["iron_mg"]["rda"]) == (15, 29)
    assert out["daily"] == [
        {"date": today.isoformat(), "iron_mg": 0.0, "calcium_mg": 600.0, "folate_ug": 25.0, "kcal": 610.0}
    ]


def test_nutrient_summary_is_empty_without_logs(client, onboarded):
    out = client.get("/api/her/nutrients", headers=onboarded).json()
    assert out["logged_days"] == 0 and out["coverage"] is None and out["daily"] == []
    assert all(n["average"] is None and n["days_at_ear"] == 0 for n in out["nutrients"])
