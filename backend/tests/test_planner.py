import itertools

import pytest

from app.planner.foods import BREAKFAST, DINNER, LUNCH, MEALS, PLANNABLE, SNACK, guess_role
from app.planner.optimise import (
    LEVELS,
    Candidate,
    DayPlan,
    Problem,
    Targets,
    enumerate_meal,
    food_sets,
    meets_target,
    objective,
    solve_exact,
    solve_planner,
    totals,
)


def cand(key, role, kcal, protein, carbs, fat, **kw):
    return Candidate(key, key, "1 portion", 100.0, role, kcal, protein, carbs, fat, **kw)


ROTI = cand("roti", "staple", 150, 4, 30, 2, familiar=True)
RICE = cand("rice", "staple", 180, 4, 40, 0.5)
DAL = cand("dal", "main", 120, 7, 15, 3, familiar=True)
PANEER = cand("paneer", "main", 250, 14, 8, 18, repeat=True)
POHA = cand("poha", "onepot", 270, 7, 45, 8, familiar=True)
MILK = cand("milk", "drink", 150, 8, 12, 8)
CURD = cand("curd", "side", 90, 5, 7, 5, familiar=True)
BANANA = cand("banana", "fruit", 105, 1, 27, 0.3, max_level=1.0)

TINY = Problem(
    Targets(kcal=1800, protein=70, carbs=240, fat=50),
    {
        BREAKFAST: (POHA, MILK),
        LUNCH: (ROTI, DAL, CURD),
        SNACK: (BANANA, MILK),
        DINNER: (RICE, PANEER),
    },
)


def brute_force(problem: Problem) -> float:
    per_meal = {}
    for m in MEALS:
        cands = problem.candidates[m]
        options = []
        for s in food_sets(m, cands):
            ranges = [[lv for lv in LEVELS if lv <= cands[i].max_level] for i in s]
            for levels in itertools.product(*ranges):
                options.append(tuple((cands[i], lv) for i, lv in zip(s, levels, strict=True)))
        per_meal[m] = options
    best = float("inf")
    for combo in itertools.product(*(per_meal[m] for m in MEALS)):
        plan = DayPlan(meals=dict(zip(MEALS, combo, strict=True)))
        best = min(best, objective(TINY if problem is TINY else problem, plan))
    return best


def test_meal_rules():
    sets = food_sets(LUNCH, (ROTI, DAL, CURD, POHA, BANANA))
    as_names = [{(ROTI, DAL, CURD, POHA, BANANA)[i].key for i in s} for s in sets]
    assert {"roti"} not in as_names  # a staple needs a main at lunch
    assert {"roti", "curd"} not in as_names
    assert {"roti", "dal"} in as_names
    assert {"poha"} in as_names  # a one-pot dish stands alone
    assert {"roti", "poha"} not in as_names and {"roti", "poha", "dal"} not in as_names  # one base only
    assert not any("banana" in s for s in as_names)  # fruit isn't a lunch role
    assert not any("dal" in s and len(s) == 1 for s in as_names)  # a main alone has no base
    snack_sets = [{(BANANA, MILK, ROTI)[i].key for i in s} for s in food_sets(SNACK, (BANANA, MILK, ROTI))]
    assert all("roti" not in s for s in snack_sets) and {"banana", "milk"} in snack_sets


def test_enumeration_respects_portion_caps():
    combos = enumerate_meal(SNACK, (BANANA, MILK), TINY.targets)
    for n in range(len(combos.cost)):
        items = combos.items(n)
        for i, lv in items:
            assert lv <= (BANANA, MILK)[i].max_level
    # banana: 2 levels; milk: 4; both: 8 -> 14
    assert len(combos.cost) == 14


def test_both_solvers_find_the_brute_force_optimum():
    best = brute_force(TINY)
    planner = solve_planner(TINY)
    exact = solve_exact(TINY)
    assert objective(TINY, planner) == pytest.approx(best, abs=1e-6)
    assert objective(TINY, exact) == pytest.approx(best, abs=1e-6)


def test_objective_prefers_familiar_food_at_equal_macros():
    twin = cand("roti2", "staple", 150, 4, 30, 2, familiar=False)
    problem = Problem(TINY.targets, {**TINY.candidates, LUNCH: (ROTI, twin, DAL, CURD)})
    plan = solve_planner(problem)
    lunch = {c.key for c, _ in plan.meals[LUNCH]}
    assert "roti2" not in lunch


def test_success_measure():
    t = Targets(2000, 100, 250, 60)
    assert meets_target(t, {"kcal": 2090, "protein": 90, "carbs": 0, "fat": 69})
    assert not meets_target(t, {"kcal": 2110, "protein": 100, "carbs": 0, "fat": 60})
    assert not meets_target(t, {"kcal": 2000, "protein": 89, "carbs": 0, "fat": 60})
    assert not meets_target(t, {"kcal": 2000, "protein": 100, "carbs": 0, "fat": 70})


def test_totals_add_levels():
    plan = DayPlan(meals={LUNCH: ((ROTI, 2.0), (DAL, 1.5))})
    assert totals(plan)["kcal"] == pytest.approx(300 + 180)


def test_plannable_list_is_consistent():
    codes = [p.code for p in PLANNABLE]
    assert len(codes) == len(set(codes))
    for p in PLANNABLE:
        assert p.meals and all(m in MEALS for m in p.meals)
        assert p.role in {"staple", "onepot", "main", "side", "drink", "fruit", "snack"}
        assert 0.5 <= p.max_level <= 2.0


def test_guess_role():
    assert guess_role("Chapati/Roti") == "staple"
    assert guess_role("Mixed vegetable pulao") == "onepot"
    assert guess_role("Hot tea (Garam Chai)") == "drink"
    assert guess_role("Kidney bean curry") == "main"


# ---------------------------------------------------------------------------------------------------------
# build_problem (pure) and adherence


def test_build_problem_adds_logged_foods_at_their_usual_portion():
    from app.nutrition.catalog import get_catalog
    from app.planner.service import MAX_HISTORY_FOODS, Logged, build_problem

    foods = get_catalog().foods  # tests have only the USDA staples
    t = Targets(2000, 100, 250, 55)
    history = [
        Logged(LUNCH, "USDA174924", 50),  # white bread: a staple by name
        Logged(LUNCH, "USDA174924", 70),
        Logged(LUNCH, "USDA174924", 64),
        Logged(LUNCH, "USDA170438", 150),  # boiled potato: guessed as a main
        Logged(SNACK, "USDA174683", 100),  # grapes: fruit
        Logged(LUNCH, "USDA174683", 100),  # fruit isn't a lunch role, so not offered at lunch
    ]
    p = build_problem(t, history, veg=False, yesterday={"USDA171477"}, foods=foods)
    bread = next(c for c in p.candidates[LUNCH] if c.key == "USDA174924")
    assert bread.role == "staple" and bread.grams == 60 and bread.familiar  # median 64 -> 60 g
    assert all(c.key != "USDA174683" for c in p.candidates[LUNCH])
    assert any(c.key == "USDA174683" for c in p.candidates[SNACK])
    chicken = next(c for c in p.candidates[LUNCH] if c.key == "USDA171477")
    assert chicken.repeat and not chicken.familiar
    veg = build_problem(t, history, veg=True, yesterday=set(), foods=foods)
    assert all(c.key != "USDA171477" for c in veg.candidates[LUNCH])
    many = [Logged(SNACK, code, 30) for code in foods for _ in range(2)]
    capped = build_problem(t, many, veg=False, yesterday=set(), foods=foods)
    plannable_snacks = {p.code for p in PLANNABLE if SNACK in p.meals}
    extra = [c for c in capped.candidates[SNACK] if c.key not in plannable_snacks]
    assert len(extra) <= MAX_HISTORY_FOODS


def test_day_adherence_counts_each_food_up_to_its_planned_amount():
    from app.planner.service import day_adherence

    items = [{"code": "a", "kcal": 300}, {"code": "b", "kcal": 100}, {"code": "a", "kcal": 100}]
    assert day_adherence(items, {}) == 0
    assert day_adherence(items, {"a": 1000}) == pytest.approx(400 / 500)  # extra "a" doesn't count
    assert day_adherence(items, {"a": 200, "b": 100, "c": 900}) == pytest.approx(300 / 500)


# ---------------------------------------------------------------------------------------------------------
# API


def _log(client, headers, day, meal, items):
    body = {"eaten_on": day.isoformat(), "meal": meal, "items": items}
    r = client.post("/api/log", headers=headers, json=body)
    assert r.status_code in (200, 201), r.text


def _history(client, headers, today):
    from datetime import timedelta

    for back in (1, 2):
        day = today - timedelta(days=back)
        _log(client, headers, day, "breakfast", [{"food_code": "USDA172688", "grams": 64}])
        bread_and = [{"food_code": "USDA174924", "grams": 60}, {"food_code": "USDA170438", "grams": 150}]
        _log(client, headers, day, "lunch", bread_and)
        _log(client, headers, day, "dinner", bread_and)
        _log(client, headers, day, "snack", [{"food_code": "USDA173944", "grams": 118}])


def test_plan_api_needs_onboarding(client, auth):
    from datetime import date

    r = client.post(f"/api/plan?day={date.today()}", headers=auth, json={"veg": True})
    assert r.status_code == 409


def test_plan_api_flow(client, onboarded):
    from datetime import date, timedelta

    today = date.today()
    assert client.get(f"/api/plan?day={today}", headers=onboarded).status_code == 404
    far = today + timedelta(days=3)
    assert client.post(f"/api/plan?day={far}&today={today}", headers=onboarded, json={}).status_code == 422
    _history(client, onboarded, today)

    r = client.post(f"/api/plan?day={today}&today={today}", headers=onboarded, json={"veg": True})
    assert r.status_code == 200, r.text
    plan = r.json()
    assert {i["meal"] for i in plan["items"]} == {"breakfast", "lunch", "snack", "dinner"}
    assert all(i["code"] != "USDA171477" for i in plan["items"])  # vegetarian: no chicken
    coach = client.get(f"/api/coach?today={today}", headers=onboarded).json()
    assert plan["targets"]["kcal"] == coach["target"]["calories"]
    assert plan["totals"]["kcal"] == sum(i["kcal"] for i in plan["items"])
    assert plan["notes"][-1].endswith("logged in the last 30 days.")
    assert client.get(f"/api/plan?day={today}", headers=onboarded).json() == plan

    again = client.post(f"/api/plan?day={today}&today={today}", headers=onboarded, json={"veg": False}).json()
    assert again["veg"] is False  # remaking replaces the day's plan
    assert client.get(f"/api/plan?day={today}", headers=onboarded).json()["veg"] is False

    # Eat exactly what was planned, then look back from tomorrow.
    for meal in ("breakfast", "lunch", "snack", "dinner"):
        items = [{"food_code": i["code"], "grams": i["grams"]} for i in again["items"] if i["meal"] == meal]
        _log(client, onboarded, today, meal, items)
    tomorrow = today + timedelta(days=1)
    adh = client.get(f"/api/plan/adherence?today={tomorrow}", headers=onboarded).json()
    assert adh["planned_days"] == 1 and adh["mean"] == pytest.approx(1.0, abs=0.02)
    assert client.get(f"/api/plan/adherence?today={today}", headers=onboarded).json()["planned_days"] == 0

    export = client.get("/api/me/export", headers=onboarded).json()
    assert len(export["meal_plans"]) == 1 and export["meal_plans"][0]["day"] == today.isoformat()

    # Deleting the account takes the plans with it, on SQLite too (no foreign-key cascade there).
    from app.db import SessionLocal
    from app.models import MealPlan

    user_id = client.get("/api/me", headers=onboarded).json()["id"]
    assert client.delete("/api/me?confirm=DELETE", headers=onboarded).status_code == 204
    with SessionLocal() as db:
        assert db.query(MealPlan).filter(MealPlan.user_id == user_id).count() == 0


def test_protein_note_never_suggests_meat_to_a_vegetarian():
    from datetime import date
    from types import SimpleNamespace

    from app.routers.planner import plan_out

    item = {"kcal": 2000, "protein_g": 60, "carbs_g": 300, "fat_g": 50, "familiar": True}
    targets = {"kcal": 2000, "protein": 150, "carbs": 250, "fat": 60}
    for veg in (True, False):
        row = SimpleNamespace(
            day=date(2026, 12, 17), veg=veg, menu=None, method="planner", targets=targets, items=[item]
        )
        note = plan_out(row)["notes"][0]
        assert note.startswith("Protein comes to 60 g of your 150 g target")
        assert ("chicken" in note) is not veg and ("eggs" in note) is not veg


def test_swap_dish_keeps_the_rest_of_the_meal_and_the_day():
    from app.planner.optimise import swap_dish

    sabzi = cand("sabzi", "main", 110, 3, 12, 6, familiar=True)
    fixed = {"kcal": 1200, "protein": 45, "carbs": 160, "fat": 35}
    # Lunch was roti + dal; dropping dal must keep roti and bring in another main.
    new = swap_dish(TINY.targets, LUNCH, (ROTI, CURD, sabzi, PANEER), {"roti"}, fixed)
    keys = {c.key for c, _ in new}
    assert "roti" in keys and "dal" not in keys and keys & {"sabzi", "paneer"}
    # Nothing valid left: a staple without any main can't make a lunch.
    assert swap_dish(TINY.targets, LUNCH, (ROTI,), {"roti"}, fixed) is None


def test_plan_swap_api(client, onboarded):
    from datetime import date

    today = date.today()
    _history(client, onboarded, today)
    plan = client.post(f"/api/plan?day={today}&today={today}", headers=onboarded, json={"veg": True}).json()
    lunch = [i for i in plan["items"] if i["meal"] == "lunch"]
    target = next((i for i in lunch if i["code"] not in ("ASC096", "ASC113", "BFP134")), lunch[0])
    r = client.post(f"/api/plan/swap?day={today}", headers=onboarded, json={"meal": "lunch", "code": target["code"]})
    assert r.status_code == 200, r.text
    swapped = r.json()
    new_lunch = [i for i in swapped["items"] if i["meal"] == "lunch"]
    assert target["code"] not in {i["code"] for i in new_lunch}
    assert [i for i in swapped["items"] if i["meal"] != "lunch"] == [i for i in plan["items"] if i["meal"] != "lunch"]
    kept = {i["code"] for i in lunch} - {target["code"]}
    assert kept <= {i["code"] for i in new_lunch}  # the meal's other foods stay
    assert client.get(f"/api/plan?day={today}", headers=onboarded).json() == swapped
    bad = client.post(f"/api/plan/swap?day={today}", headers=onboarded, json={"meal": "lunch", "code": "NOPE"})
    assert bad.status_code == 422


def test_protein_uses_the_bmi_25_weight_for_heavier_people():
    from app.coach.targets import _macros, reference_weight

    assert reference_weight(60, 170) == 60  # BMI 20.8: own weight
    assert reference_weight(100, 170) == pytest.approx(72.25)  # BMI 34.6: weight at BMI 25
    assert reference_weight(100, None) == 100
    assert _macros(2400, 100, 170)[0] == round(1.6 * 72.25)
    assert _macros(2400, 100)[0] == 160


# Tests run on the USDA staples only (no INDB), so the "mess" serves bread, tofu and potato.
MESS_MENU = {
    "breakfast": ["USDA172688", "USDA173904"],  # brown bread, oats
    "lunch": ["USDA174924", "USDA172475", "USDA170438"],  # white bread, tofu, boiled potato
    "dinner": ["USDA174924", "USDA172475", "USDA168409"],  # white bread, tofu, cucumber
}


def test_mess_problem_uses_served_dishes_and_addons_only():
    from app.nutrition.catalog import get_catalog
    from app.planner.service import MenuError, build_mess_problem

    t = Targets(2200, 90, 280, 60)
    from dataclasses import replace

    foods = dict(get_catalog().foods)
    foods["BAD1"] = replace(foods["USDA170438"], code="BAD1", name="Bad dish", quality_flags=("energy",))
    menu = {**MESS_MENU, "lunch": [*MESS_MENU["lunch"], "BAD1"]}
    problem, skipped = build_mess_problem(t, menu, True, foods, [])
    assert skipped == ["Bad dish"]
    for meal, codes in MESS_MENU.items():
        served = [c for c in problem.candidates[meal] if not c.addon]
        assert {c.key for c in served} == set(codes)
        assert all(c.familiar for c in served)
    assert problem.candidates["snack"] and all(c.addon for c in problem.candidates["snack"])
    assert "USDA173424" not in {c.key for m in problem.candidates.values() for c in m}  # no eggs for vegetarians
    non_veg, _ = build_mess_problem(t, MESS_MENU, False, foods, [])
    assert "USDA173424" in {c.key for c in non_veg.candidates["breakfast"]}
    addon_meals = [c.key for m in non_veg.candidates.values() for c in m if c.addon]
    assert len(addon_meals) == len(set(addon_meals))  # each add-on at one meal only
    snack_only, _ = build_mess_problem(t, MESS_MENU, True, foods, [], addons_at_meals=False)
    assert not any(c.addon for c in snack_only.candidates["lunch"])
    with pytest.raises(MenuError):
        build_mess_problem(t, {"lunch": ["USDA172475"]}, True, foods, [])  # tofu only: no staple
    plan = solve_planner(problem)
    assert plan is not None


def test_mess_mode_api(client, onboarded):
    from datetime import date

    today = date.today()
    url = f"/api/plan?day={today}&today={today}"
    r = client.post(url, headers=onboarded, json={"veg": True, "menu": MESS_MENU})
    assert r.status_code == 200, r.text
    plan = r.json()
    assert plan["menu"] == MESS_MENU
    for i in plan["items"]:
        if i["meal"] == "snack":
            assert i["addon"]
        else:
            assert i["addon"] or i["code"] in MESS_MENU[i["meal"]]
    lunch = [i for i in plan["items"] if i["meal"] == "lunch" and not i["addon"]]
    target = next((i for i in lunch if i["code"] != "USDA174924"), lunch[0])
    swapped = client.post(
        f"/api/plan/swap?day={today}", headers=onboarded, json={"meal": "lunch", "code": target["code"]}
    )
    if swapped.status_code == 200:  # the swap stays within the mess menu and add-ons
        for i in swapped.json()["items"]:
            if i["meal"] == "lunch":
                assert i["addon"] or i["code"] in MESS_MENU["lunch"]
                assert i["code"] != target["code"]
    else:
        assert swapped.status_code == 422
    no_base = client.post(url, headers=onboarded, json={"veg": True, "menu": {"lunch": ["USDA172475"]}})
    assert no_base.status_code == 422 and "lunch" in no_base.json()["detail"]
    snack = client.post(url, headers=onboarded, json={"menu": {"snack": ["USDA173944"]}})
    assert snack.status_code == 422
    unknown = client.post(url, headers=onboarded, json={"menu": {"lunch": ["NOPE1"]}})
    assert unknown.status_code == 422
    _history(client, onboarded, today)  # the test food table has no lunch staple without logged foods
    everyday = client.post(url, headers=onboarded, json={"veg": True})
    assert everyday.status_code == 200, everyday.text
    assert everyday.json()["menu"] is None
