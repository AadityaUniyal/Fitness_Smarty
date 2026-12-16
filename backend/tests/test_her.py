from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.age import MIN_YEAR_GAP
from app.her.reference import ADULT_WOMEN
from app.her.service import eligibility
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
    assert client.get("/api/her/status", headers=onboarded).json() == {
        "eligible": True,
        "reason": None,
        "life_stage": None,
    }


def test_men_and_unfinished_profiles_are_not_let_in(client, auth):
    status = client.get("/api/her/status", headers=auth).json()
    assert status["eligible"] is False and "profile" in status["reason"]
    _profile(client, auth, sex="male")
    status = client.get("/api/her/status", headers=auth).json()
    assert status["eligible"] is False
    r = client.get("/api/her/nutrients", headers=auth)
    assert r.status_code == 403 and r.json()["detail"] == status["reason"]


def test_profiles_can_only_be_saved_by_adults(client, auth):
    youngest = date.today().year - MIN_YEAR_GAP
    r = client.put(
        "/api/me/profile",
        headers=auth,
        json={
            "name": "Asha",
            "sex": "female",
            "birth_year": youngest + 1,
            "height_cm": 160,
            "weight_kg": 62,
            "activity": "light",
            "goal_kind": "maintain",
            "goal_rate_kg_per_week": 0,
        },
    )
    assert r.status_code == 422 and r.json()["detail"] == f"Smarty is for adults: born in {youngest} or earlier."
    assert client.get("/api/me", headers=auth).json()["onboarded"] is False  # nothing was saved
    _profile(client, auth, birth_year=youngest)
    assert client.get("/api/her/status", headers=auth).json()["eligible"] is True


def test_accounts_saved_before_the_age_rule_still_cannot_open_sakhi():
    today = date(2026, 6, 1)
    ok, reason = eligibility(SimpleNamespace(onboarded=True, sex="female", birth_year=2010), today)
    assert not ok and reason == "Sakhi is for adults: born in 2007 or earlier."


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


def test_nutrient_summary_averages_logged_days_and_reports_coverage(client, onboarded):
    milk = get_catalog().get(MILK)  # USDA: 61 kcal, 113 mg calcium and 5 ug food folate per 100 g
    assert (milk.calcium_mg_100g, milk.folate_ug_100g) == (113.0, 5.0)

    today = date.today()
    log = [
        {"food_code": MILK, "grams": 500},  # 305 kcal, 565 mg calcium, 25 ug folate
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
    assert by_key["calcium_mg"]["average"] == 565.0
    assert by_key["calcium_mg"]["days_at_ear"] == 0  # EAR is 800 mg
    assert (by_key["iron_mg"]["ear"], by_key["iron_mg"]["rda"]) == (15, 29)
    [day] = out["daily"]
    assert (day["date"], day["calcium_mg"], day["folate_ug"], day["kcal"]) == (today.isoformat(), 565.0, 25.0, 610.0)


def test_us_enriched_staples_have_food_folate_but_unknown_iron_and_calcium():
    bread = next(f for f in get_catalog().foods.values() if f.name == "White bread")
    assert bread.folate_ug_100g == 25.0  # food folate only; USDA's total adds 86 ug of folic acid
    assert bread.iron_mg_100g is None and bread.calcium_mg_100g is None


def test_nutrient_summary_is_empty_without_logs(client, onboarded):
    out = client.get("/api/her/nutrients", headers=onboarded).json()
    assert out["logged_days"] == 0 and out["coverage"] is None and out["daily"] == []
    assert all(n["average"] is None and n["days_at_ear"] == 0 for n in out["nutrients"])


ALMONDS, BANANA, EGG = "USDA170567", "USDA173944", "USDA173424"


def _log_days(client, headers, items, days):
    today = date.today()
    for d in range(days):
        day = (today - timedelta(days=d)).isoformat()
        r = client.post("/api/log", headers=headers, json={"eaten_on": day, "meal": "lunch", "items": items})
        assert r.status_code == 201, r.text


def test_suggestions_need_a_few_logged_days(client, onboarded):
    _log_days(client, onboarded, [{"food_code": BANANA, "grams": 120}], 2)
    out = client.get("/api/her/suggestions", headers=onboarded).json()
    assert out["status"] == "not_enough_logs" and out["items"] == []


def test_suggestions_stay_in_budget_and_respect_vegetarian(client, onboarded):
    # Only bananas: every gap is open. The test catalog has USDA staples only, so dairy, nuts and fruit compete.
    _log_days(client, onboarded, [{"food_code": BANANA, "grams": 120}], 3)
    out = client.get("/api/her/suggestions?budget=250", headers=onboarded).json()
    assert out["method"] == "greedy" and out["logged_days"] == 3
    assert out["status"] in {"closed", "partial"} and 1 <= len(out["items"]) <= 3
    assert out["added_kcal"] <= 250 and sum(i["kcal"] for i in out["items"]) == pytest.approx(out["added_kcal"], abs=2)
    assert EGG not in {i["code"] for i in out["items"]}
    calcium = next(g for g in out["gaps"] if g["key"] == "calcium_mg")
    assert calcium["added"] == pytest.approx(sum(i["calcium_mg"] for i in out["items"]), abs=0.5)
    assert all(not i["familiar"] for i in out["items"])  # bananas aren't on the suggestable list

    wide = client.get("/api/her/suggestions?budget=500&veg=false", headers=onboarded).json()
    assert wide["added_kcal"] <= 500


def test_no_suggestions_when_every_ear_is_met(client, onboarded):
    _log_days(client, onboarded, [{"food_code": ALMONDS, "grams": 500}], 3)  # 18.6 mg iron, 1,345 mg calcium
    out = client.get("/api/her/suggestions", headers=onboarded).json()
    assert out["status"] == "no_gap" and out["items"] == []
