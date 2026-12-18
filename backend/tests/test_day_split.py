"""Training-day carbohydrate: the week's totals never change and rest days stay inside the safety limits."""

from hypothesis import given
from hypothesis import strategies as st

from app.coach.day_split import MAX_SHIFT_SHARE, MIN_REST_CARB_SHARE, split_week
from app.coach.targets import MIN_CALORIES


def test_three_training_days():
    days = split_week(2400, 300, {0, 2, 4}, "male")
    assert [days[d].kind for d in range(7)] == ["training", "rest"] * 3 + ["rest"]
    assert days[0].calories == 2400 + 240 and days[0].carbs_g == 360
    assert sum(t.calories for t in days.values()) == 7 * 2400
    assert sum(t.carbs_g for t in days.values()) == 7 * 300


def test_nothing_moves_without_training_or_every_day():
    for chosen in (set(), set(range(7))):
        assert all(t.kind == "even" and t.delta_kcal == 0 for t in split_week(2000, 250, chosen, "female").values())


def test_floor_limits_the_cut():
    days = split_week(1260, 120, {0, 1, 2, 3, 4}, "female")
    assert min(t.calories for t in days.values()) >= MIN_CALORIES["female"]
    assert sum(t.calories for t in days.values()) == 7 * 1260


@given(
    calories=st.integers(1200, 4500),
    carb_share=st.floats(0.2, 0.6),
    chosen=st.sets(st.integers(0, 6)),
    sex=st.sampled_from(["male", "female"]),
)
def test_week_totals_and_limits_hold(calories, carb_share, chosen, sex):
    carbs = int(calories * carb_share / 4)
    days = split_week(calories, carbs, chosen, sex)
    assert sum(t.calories for t in days.values()) == 7 * calories
    assert sum(t.carbs_g for t in days.values()) == 7 * carbs
    for d, t in days.items():
        assert t.calories - calories == t.delta_kcal == 4 * (t.carbs_g - carbs)
        assert abs(t.delta_kcal) <= MAX_SHIFT_SHARE * calories
        if t.kind == "rest":
            assert t.carbs_g >= MIN_REST_CARB_SHARE * carbs
            assert t.calories >= min(calories, MIN_CALORIES[sex])
        assert (t.kind == "training") == (d in chosen and t.delta_kcal > 0)


def test_today_and_plan_use_the_day_target(client, onboarded):
    from datetime import date, timedelta

    # Train today and two days after tomorrow, so today is a training day and tomorrow a rest day.
    today = date.today()
    weekdays = sorted({today.weekday(), (today.weekday() + 2) % 7, (today.weekday() + 4) % 7})
    r = client.put(
        "/api/training/profile",
        headers=onboarded,
        json={
            "goal": "muscle",
            "experience": "beginner",
            "days_per_week": 3,
            "session_minutes": 45,
            "equipment": "none",
            "weekdays": weekdays,
        },
    )
    assert r.status_code == 200, r.text
    for offset, kind in ((0, "training"), (1, "rest")):
        day = today + timedelta(days=offset)
        t = client.get(f"/api/today?today={day}", headers=onboarded).json()
        assert t["day_target"]["kind"] == kind
        assert t["day_target"]["calories"] - t["target"]["calories"] == t["day_target"]["delta_kcal"]
        assert t["day_target"]["protein_g"] == t["target"]["protein_g"]
    # Switched off: no split.
    r = client.put(
        "/api/training/profile",
        headers=onboarded,
        json={
            "goal": "muscle",
            "experience": "beginner",
            "days_per_week": 3,
            "session_minutes": 45,
            "equipment": "none",
            "weekdays": weekdays,
            "day_carbs": False,
        },
    )
    assert r.json()["day_carbs"] is False
    assert client.get(f"/api/today?today={today}", headers=onboarded).json()["day_target"] is None
