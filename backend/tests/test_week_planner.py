from collections import Counter

import pytest

from app.planner.foods import BREAKFAST, DINNER, LUNCH, SNACK
from app.planner.optimise import Candidate, Problem, Targets, meets_target, solve_planner, totals
from app.planner.prices import PRICE_PER_PORTION, price_of
from app.planner.week import WeekSettings, day_cost, day_keys, solve_week


def cand(key, role, kcal, protein, carbs, fat, price, **kw):
    return Candidate(key, key, "1 portion", 100.0, role, kcal, protein, carbs, fat, familiar=True, price=price, **kw)


ROTI = cand("roti", "staple", 150, 4, 30, 2, 6)
RICE = cand("rice", "staple", 180, 4, 40, 0.5, 8)
POHA = cand("poha", "onepot", 270, 7, 45, 8, 15)
UPMA = cand("upma", "onepot", 260, 7, 42, 8, 15)
OATS = cand("oats", "onepot", 250, 9, 40, 6, 12)
DALS = [cand(f"dal{i}", "main", 120 + 5 * i, 7, 15, 3, 15) for i in range(4)]
PANEER = cand("paneer", "main", 250, 14, 8, 18, 40)
CHICKEN = cand("chicken", "main", 230, 26, 2, 12, 60)
MILK = cand("milk", "drink", 150, 8, 12, 8, 15)
CURD = cand("curd", "side", 90, 5, 7, 5, 12)
FRUITS = [cand(f"fruit{i}", "fruit", 100, 1, 25, 0.3, 10, max_level=1.0) for i in range(3)]
PEANUTS = cand("peanuts", "snack", 170, 7, 5, 14, 5, max_level=1.0)

PROBLEM = Problem(
    Targets(kcal=2000, protein=80, carbs=260, fat=60),
    {
        BREAKFAST: (POHA, UPMA, OATS, MILK, *FRUITS),
        LUNCH: (ROTI, RICE, *DALS, PANEER, CHICKEN, CURD),
        SNACK: (*FRUITS, PEANUTS, MILK),
        DINNER: (ROTI, RICE, *DALS, PANEER, CHICKEN, CURD),
    },
)


def test_every_plannable_food_has_a_price():
    assert price_of("ASC096", "staple") == PRICE_PER_PORTION["ASC096"]
    assert price_of("NOT-IN-TABLE", "main") > 0


def test_week_spreads_foods_and_keeps_targets():
    week = solve_week([PROBLEM] * 7, budget=None, settings=WeekSettings(w_var=3.0))
    assert week is not None and len(week.days) == 7
    uses = Counter(k for d in week.days for k in day_keys(d, varied_only=True))
    alone = [solve_planner(PROBLEM)] * 7  # the daily planner gives the same day every time
    alone_uses = Counter(k for d in alone for k in day_keys(d, varied_only=True))
    assert max(uses.values()) < max(alone_uses.values())
    assert len(uses) > len(alone_uses)
    assert sum(meets_target(PROBLEM.targets, totals(d)) for d in week.days) >= 5


def test_budget_pulls_the_week_cost_down():
    free = solve_week([PROBLEM] * 7, budget=None)
    tight = solve_week([PROBLEM] * 7, budget=0.7 * free.cost, settings=WeekSettings(w_budget=2.0))
    assert tight.cost < free.cost
    assert tight.cost == sum(day_cost(d) for d in tight.days)


def test_warm_start_never_makes_a_day_worse():
    from app.planner.optimise import objective

    first = solve_planner(PROBLEM)
    again = solve_planner(PROBLEM, warm=first.choice, combos=None)
    assert objective(PROBLEM, again) <= objective(PROBLEM, first) + 1e-9


def test_no_valid_day_means_no_week():
    empty = Problem(PROBLEM.targets, {**PROBLEM.candidates, LUNCH: (CURD,)})
    assert solve_week([empty] * 7, budget=None) is None


def test_week_api_flow_week(client, onboarded, request, monkeypatch):
    _week_flow(client, onboarded, request, monkeypatch, "week")


def test_week_api_flow_day(client, onboarded, request, monkeypatch):
    _week_flow(client, onboarded, request, monkeypatch, "day")


def _week_flow(client, onboarded, request, monkeypatch, method):
    from app.planner import service

    monkeypatch.setattr(service, "WEEK_METHOD", method)
    from datetime import date, timedelta

    from app.db import SessionLocal
    from app.models import FoodPreference, MealPlan, User
    from tests.test_planner import _history

    today = date.today()
    _history(client, onboarded, today)
    r = client.post(f"/api/plan/week?start={today}&today={today}", headers=onboarded, json={"veg": True, "budget": 900})
    assert r.status_code == 200, r.text
    week = r.json()
    assert [d["day"] for d in week["days"]] == [(today + timedelta(days=i)).isoformat() for i in range(7)]
    assert week["method"] == method
    assert week["budget"] == 900 and week["cost"] == sum(d["cost"] for d in week["days"])
    assert all(i["price"] >= 0 for d in week["days"] for i in d["items"])
    assert client.get(f"/api/plan/week?start={today}", headers=onboarded).json()["days"] == week["days"]

    first = next(i for i in week["days"][1]["items"] if i["meal"] == "lunch" and i["code"])
    day = week["days"][1]["day"]
    swap = client.post(f"/api/plan/swap?day={day}", headers=onboarded, json={"meal": "lunch", "code": first["code"]})
    assert swap.status_code in (200, 422)
    email = f"{request.node.name[:40]}@example.com"
    with SessionLocal() as db:
        uid = db.query(User).filter_by(email=email).one().id
        if swap.status_code == 200:
            pref = db.query(FoodPreference).filter_by(user_id=uid, code=first["code"]).one()
            assert pref.swapped == 1
        # Planning again a day later counts yesterday's dishes as kept, once.
        rows_before = db.query(MealPlan).filter_by(user_id=uid, day=today).count()
        assert rows_before >= 1
    later = today + timedelta(days=1)
    again = client.post(f"/api/plan/week?start={later}&today={later}", headers=onboarded, json={"veg": True})
    assert again.status_code == 200
    with SessionLocal() as db:
        today_plan = db.query(MealPlan).filter_by(user_id=uid, day=today).all()
        assert all(p.learned for p in today_plan)
        kept = db.query(FoodPreference).filter(FoodPreference.user_id == uid, FoodPreference.kept > 0).count()
        assert kept >= 1


def test_week_api_rejects_far_starts_and_bad_menus(client, onboarded):
    from datetime import date, timedelta

    today = date.today()
    far = today + timedelta(days=5)
    assert client.post(f"/api/plan/week?start={far}&today={today}", headers=onboarded, json={}).status_code == 422
    bad = {"menus": {"0": {"menu": {"lunch": ["NOPE"]}}}}
    assert client.post(f"/api/plan/week?start={today}&today={today}", headers=onboarded, json=bad).status_code == 422


def test_daily_plan_weighs_swapped_and_kept_dishes(client, onboarded, request, monkeypatch):
    from datetime import date

    from app.db import SessionLocal
    from app.models import User
    from app.planner import optimise, service
    from tests.test_planner import _history

    today = date.today()
    _history(client, onboarded, today)
    with SessionLocal() as db:
        user = db.query(User).filter_by(email=f"{request.node.name[:40]}@example.com").one()
        for _ in range(5):
            service.record_swap(db, user, "USDA170438")  # dropped five times
        service._preference(db, user, "USDA174924").kept += 5  # kept five times
        db.commit()

    seen = {}
    real = optimise.solve_planner

    def spy(problem, *args, **kwargs):
        extra = kwargs.get("extra")
        for meal, cands in problem.candidates.items():
            for i, c in enumerate(cands):
                seen[c.key] = float(extra[meal][i]) if extra is not None else 0.0
        return real(problem, *args, **kwargs)

    monkeypatch.setattr(service, "solve_planner", spy)
    r = client.post(f"/api/plan?day={today}&today={today}", headers=onboarded, json={"veg": True})
    assert r.status_code == 200, r.text
    assert service.PREF_METHOD == "greedy" and service.W_PREF == 4.0
    assert seen["USDA170438"] == pytest.approx(4.0 * (0.5 - 1 / 7))  # posterior mean 1/7: a cost
    assert seen["USDA174924"] == pytest.approx(4.0 * (0.5 - 6 / 7))  # posterior mean 6/7: a bonus
