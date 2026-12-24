"""The trainer: program builder, the shipped load rule, the strength tracker and the API."""

import math
from datetime import date, timedelta

import pytest

from app.training.exercises import BY_KEY, EXERCISES
from app.training.program import SPLITS, build_program
from app.training.strength import SetLog, autoregulate, epley, load_for, prescribe, round_to, track


def test_library_is_consistent():
    assert len({e.key for e in EXERCISES}) == len(EXERCISES)
    for e in EXERCISES:
        assert (e.increment_kg > 0) == e.loaded


@pytest.mark.parametrize("days", sorted(SPLITS))
def test_programs_fit_the_week_the_kit_and_the_time(days):
    p = build_program("muscle", "intermediate", days, 60, "dumbbells")
    assert len(p.sessions) == days
    for s in p.sessions:
        assert s.minutes <= 60 and s.exercises
        assert all(x.exercise.equipment in {"none", "dumbbells"} for x in s.exercises)
        assert len({x.exercise.key for x in s.exercises}) == len(s.exercises)


def test_beginners_get_easier_exercises_and_more_reserve():
    p = build_program("strength", "beginner", 3, 75, "gym")
    assert all(x.exercise.level == 1 for s in p.sessions for x in s.exercises)
    assert all(x.rir == 3 for s in p.sessions for x in s.exercises)  # strength RIR 2, +1 for beginners
    assert any("Beginners" in n for n in p.notes)


def test_short_sessions_drop_accessories_and_flag_low_volume():
    short = build_program("muscle", "intermediate", 2, 25, "none")
    long = build_program("muscle", "intermediate", 2, 90, "none")
    assert sum(len(s.exercises) for s in short.sessions) < sum(len(s.exercises) for s in long.sessions)
    assert any("Fewer than 6 weekly sets" in n for n in short.notes)


def test_avoid_and_swaps():
    p = build_program("muscle", "intermediate", 4, 75, "gym", avoid={"bench_press"}, swaps={"upper:h_push": "push_up"})
    keys = {x.exercise.key for s in p.sessions for x in s.exercises}
    assert "bench_press" not in keys and "push_up" in keys


def test_rir_rule():
    assert autoregulate(60, 2, 2, 2.5) == 60
    assert autoregulate(60, 4, 2, 2.5) == 62.5  # 2 reps spare: +5%
    assert autoregulate(60, 0, 2, 2.5) == 57.5  # at failure: -5%


def test_epley_inverts():
    assert math.isclose(load_for(epley(80, 7), 5, 2), 80)


def test_tracker_follows_a_lifter_who_gets_stronger():
    start = date(2026, 1, 1)
    history = []
    for i in range(12):
        true_1rm = 80 * (1.01**i)
        history.append(SetLog(start + timedelta(days=3 * i), round(load_for(true_1rm, 5, 2), 1), 5, 2))
    states = track(history)
    assert len(states) == 12
    assert abs(states[-1].e1rm - 80 * 1.01**11) / (80 * 1.01**11) < 0.03
    assert states[-1].slope > 0  # it learnt the trend
    p = prescribe(history, start + timedelta(days=36), 5, 2, 2.5)
    assert p.e1rm_low < p.e1rm < p.e1rm_high


def _setup(client, headers, **changes):
    body = {
        "goal": "muscle",
        "experience": "intermediate",
        "days_per_week": 3,
        "session_minutes": 60,
        "equipment": "gym",
    } | changes
    r = client.put("/api/training/profile", headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_trainer_flow(client, onboarded):
    assert client.get("/api/training/program", headers=onboarded).status_code == 404
    _setup(client, onboarded)
    program = client.get("/api/training/program", headers=onboarded).json()
    assert len(program["sessions"]) == 3 and program["next_day"] == 1
    first = next(x for x in program["sessions"][0]["exercises"] if x["loaded"])
    assert first["prescription"]["basis"] == "first_time" and first["prescription"]["weight_kg"] is None

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    sets = [{"weight_kg": 60, "reps": 10, "rir": 4}, {"weight_kg": 60, "reps": 10, "rir": 3}]
    r = client.put(
        "/api/training/sets",
        headers=onboarded,
        json={"performed_on": yesterday, "exercise_key": first["key"], "sets": sets},
    )
    assert r.status_code == 200
    # Resending replaces rather than duplicates.
    client.put(
        "/api/training/sets",
        headers=onboarded,
        json={"performed_on": yesterday, "exercise_key": first["key"], "sets": sets},
    )
    program = client.get("/api/training/program", headers=onboarded).json()
    again = next(x for x in program["sessions"][0]["exercises"] if x["key"] == first["key"])
    assert len(again["last"]["sets"]) == 2
    increment = BY_KEY[first["key"]].increment_kg
    assert again["prescription"]["weight_kg"] == autoregulate(60, 4, 2, increment)  # 2 spare: heavier
    assert again["e1rm"]["e1rm"] == pytest.approx(epley(60, 14), rel=0.01)
    assert program["next_day"] == 2
    # The Train ring: yesterday counts this week unless today is Monday.
    assert program["week_sessions_planned"] == 3
    assert program["week_sessions_done"] == (1 if date.today().weekday() > 0 else 0)

    hist = client.get(f"/api/training/history?exercise={first['key']}", headers=onboarded).json()
    assert len(hist["sessions"]) == 1 and len(hist["trend"]) == 1
    export = client.get("/api/me/export", headers=onboarded).json()
    assert export["training_profile"]["goal"] == "muscle" and len(export["workout_sets"]) == 2


def test_loaded_exercises_need_weights_and_swaps_must_fit(client, onboarded):
    _setup(client, onboarded)
    r = client.put(
        "/api/training/sets",
        headers=onboarded,
        json={"performed_on": date.today().isoformat(), "exercise_key": "bench_press", "sets": [{"reps": 5, "rir": 2}]},
    )
    assert r.status_code == 422
    assert (
        client.put(
            "/api/training/swap", headers=onboarded, json={"slot": "full_a:squat", "exercise_key": "bench_press"}
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/api/training/swap", headers=onboarded, json={"slot": "full_a:squat", "exercise_key": "goblet_squat"}
        ).status_code
        == 200
    )
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["sessions"][0]["exercises"][0]["key"] == "goblet_squat"


def test_diet_link(client, onboarded):
    program_before = _setup(client, onboarded, goal="muscle")
    assert program_before["goal"] == "muscle"
    diet = client.get("/api/training/program", headers=onboarded).json()["diet"]
    assert diet["suggested"] == "gain" and diet["matches"] is False  # the fixture is losing weight
    _setup(client, onboarded, goal="muscle", sync_diet=True)
    me = client.get("/api/me", headers=onboarded).json()
    assert me["goal_kind"] == "gain" and me["goal_rate_kg_per_week"] == 0.25
    assert client.get("/api/training/program", headers=onboarded).json()["diet"]["matches"] is True


def test_delete_training(client, onboarded):
    _setup(client, onboarded)
    assert client.delete("/api/training/profile", headers=onboarded).status_code == 204
    assert client.get("/api/training/profile", headers=onboarded).status_code == 404


def test_beginner_prescriptions_use_the_planned_reserve(client, onboarded):
    _setup(client, onboarded, experience="beginner")
    first = client.get("/api/training/program", headers=onboarded).json()["sessions"][0]["exercises"][0]
    assert first["rir"] == 3 and first["prescription"]["rir"] == 3


def test_exercise_feedback_and_pain_safety(client, onboarded):
    _setup(client, onboarded)
    today = date.today().isoformat()
    # Idempotent per (user, exercise, day)
    r1 = client.post(
        "/api/training/feedback",
        headers=onboarded,
        json={"exercise_key": "goblet_squat", "slot": "full_a:squat", "rated_on": today, "rating": "good"},
    )
    assert r1.status_code == 200 and r1.json()["avoided"] is False
    r2 = client.post(
        "/api/training/feedback",
        headers=onboarded,
        json={"exercise_key": "goblet_squat", "slot": "full_a:squat", "rated_on": today, "rating": "pain"},
    )
    assert r2.status_code == 200 and r2.json()["avoided"] is True
    assert "professional" in r2.json()["message"]

    # Pain adds to training_profiles.avoid immediately
    prof = client.get("/api/training/profile", headers=onboarded).json()
    assert "goblet_squat" in prof["avoid"]

    # Export includes exercise_feedback
    export = client.get("/api/me/export", headers=onboarded).json()
    assert len(export["exercise_feedback"]) == 1
    assert export["exercise_feedback"][0]["rating"] == "pain"


def test_rir_calibration():
    from app.training.strength import estimate_rir_bias, track_calibrated

    # Lifter reports 0 RIR on set 1 yet completes the same reps on set 2 -> negative bias detected
    d1 = date(2026, 1, 1)
    logs = [SetLog(d1, 60.0, 8, 0), SetLog(d1, 60.0, 8, 0)]
    assert estimate_rir_bias(logs) == -1.0
    states = track_calibrated(logs)
    assert len(states) == 1


def test_performance_forecast_appears_after_five_sessions(client, onboarded):
    _setup(client, onboarded)
    program = client.get("/api/training/program", headers=onboarded).json()
    first = next(x for x in program["sessions"][0]["exercises"] if x["loaded"])
    assert first["forecast"] is None
    for i in range(5):
        day = (date.today() - timedelta(days=12 - 2 * i)).isoformat()
        sets = [{"weight_kg": 60 + 2.5 * i, "reps": 10, "rir": 2}, {"weight_kg": 60 + 2.5 * i, "reps": 9, "rir": 1}]
        r = client.put(
            "/api/training/sets",
            headers=onboarded,
            json={"performed_on": day, "exercise_key": first["key"], "sets": sets},
        )
        assert r.status_code == 200
        program = client.get("/api/training/program", headers=onboarded).json()
        x = next(e for e in program["sessions"][0]["exercises"] if e["key"] == first["key"])
        assert (x["forecast"] is None) == (i < 4)
    f = x["forecast"]
    assert f["low"] < f["e1rm"] < f["high"]
    assert f["e1rm"] == pytest.approx(epley(70, 12), rel=0.1)


def test_light_day_eases_today_and_stays_out_of_progression(client, onboarded):
    _setup(client, onboarded)
    program = client.get("/api/training/program", headers=onboarded).json()
    first = next(x for x in program["sessions"][0]["exercises"] if x["loaded"])
    increment = BY_KEY[first["key"]].increment_kg
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    sets = [{"weight_kg": 60, "reps": 10, "rir": 2}, {"weight_kg": 60, "reps": 10, "rir": 2}]
    client.put(
        "/api/training/sets",
        headers=onboarded,
        json={"performed_on": yesterday, "exercise_key": first["key"], "sets": sets},
    )
    normal = next(
        x
        for x in client.get("/api/training/program", headers=onboarded).json()["sessions"][0]["exercises"]
        if x["key"] == first["key"]
    )
    assert normal["prescription"]["weight_kg"] == 60

    assert client.put("/api/training/light-day", headers=onboarded).json()["light"] is True
    client.put("/api/training/light-day", headers=onboarded)  # marking twice is harmless
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["light_today"] is True
    eased = next(x for x in program["sessions"][0]["exercises"] if x["key"] == first["key"])
    assert eased["sets"] == max(1, normal["sets"] - 1)
    assert eased["rir"] == min(normal["rir"] + 2, 5)
    assert eased["prescription"]["basis"] == "light_day"
    assert eased["prescription"]["weight_kg"] == pytest.approx(round_to(54, increment))
    assert "won't change your next loads" in eased["prescription"]["reason"]

    # Today's easy sets (lots in reserve) would normally push the next load up; on a light day they don't count.
    today = date.today().isoformat()
    easy = [{"weight_kg": 54, "reps": 10, "rir": 5}]
    client.put(
        "/api/training/sets",
        headers=onboarded,
        json={"performed_on": today, "exercise_key": first["key"], "sets": easy},
    )
    hist = client.get(f"/api/training/history?exercise={first['key']}", headers=onboarded).json()
    assert len(hist["sessions"]) == 2 and len(hist["trend"]) == 1
    export = client.get("/api/me/export", headers=onboarded).json()
    assert export["light_days"] == [today]

    assert client.delete("/api/training/light-day", headers=onboarded).json()["light"] is False
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["light_today"] is False
    back = next(x for x in program["sessions"][0]["exercises"] if x["key"] == first["key"])
    assert back["prescription"]["basis"] == "rir_rule" and back["sets"] == normal["sets"]
    hist = client.get(f"/api/training/history?exercise={first['key']}", headers=onboarded).json()
    assert len(hist["trend"]) == 2


def test_light_day_needs_a_training_setup(client, onboarded):
    assert client.put("/api/training/light-day", headers=onboarded).status_code == 404


def test_after_birth_eases_and_restarts_from_70_percent(client, onboarded):
    _setup(client, onboarded)
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["after_birth"] is None
    first = next(x for x in program["sessions"][0]["exercises"] if x["loaded"])
    increment = BY_KEY[first["key"]].increment_kg
    today = date.today()
    before_birth = (today - timedelta(days=40)).isoformat()
    sets = [{"weight_kg": 60, "reps": 10, "rir": first["rir"]}]
    r = client.put(
        "/api/training/sets",
        headers=onboarded,
        json={"performed_on": before_birth, "exercise_key": first["key"], "sets": sets},
    )
    assert r.status_code in (200, 201), r.text
    normal = next(
        x
        for x in client.get("/api/training/program", headers=onboarded).json()["sessions"][0]["exercises"]
        if x["key"] == first["key"]
    )
    birth = (today - timedelta(days=30)).isoformat()
    client.put("/api/her/life-stage", headers=onboarded, json={"stage": "postpartum", "on": birth})
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["after_birth"]["phase"] == "recovery" and program["after_birth"]["running_ok"] is False
    eased = next(x for x in program["sessions"][0]["exercises"] if x["key"] == first["key"])
    assert eased["sets"] == max(1, normal["sets"] - 1)
    assert eased["rir"] == min(normal["rir"] + 2, 5)
    assert eased["prescription"]["basis"] == "after_birth"
    assert "before your baby was born" in eased["prescription"]["reason"]
    assert eased["prescription"]["weight_kg"] <= round_to(60 * 0.7, increment) + 1e-9

    # A session after the birth: the load rule works from it, with no further 70% cut.
    after = (today - timedelta(days=1)).isoformat()
    client.put(
        "/api/training/sets",
        headers=onboarded,
        json={"performed_on": after, "exercise_key": first["key"], "sets": [{"weight_kg": 40, "reps": 10, "rir": 4}]},
    )
    client.put("/api/her/life-stage/cleared", headers=onboarded, json={"on": today.isoformat()})
    program = client.get("/api/training/program", headers=onboarded).json()
    assert (program["after_birth"]["phase"], program["after_birth"]["week"]) == ("rebuild", 1)
    item = next(x for x in program["sessions"][0]["exercises"] if x["key"] == first["key"])
    assert "before your baby was born" not in item["prescription"]["reason"]
    assert "week 1 of 6" in item["prescription"]["reason"]
    assert item["prescription"]["weight_kg"] >= 40 - increment
