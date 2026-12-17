"""Workout history (days, weekly muscle sets, streak) and the user's own split."""

from datetime import date, timedelta

from app.training.program import build_custom
from app.training.service import set_kcal, week_streak
from tests.test_training import _setup

PUSH = {"name": "Push", "exercises": ["bench_press", "arnold_press", "cable_fly"]}
PULL = {"name": "Pull", "exercises": ["chin_up", "chest_supported_db_row", "hammer_curl"]}
LEGS = {"name": "Legs", "exercises": ["back_squat", "hip_thrust", "seated_calf_raise"]}


def _log(client, headers, day: date, key: str, sets):
    r = client.put(
        "/api/training/sets",
        headers=headers,
        json={"performed_on": day.isoformat(), "exercise_key": key, "sets": sets},
    )
    assert r.status_code == 200, r.text


# ── Streak ───────────────────────────────────────────────────────────────────


def test_week_streak_counts_full_weeks_and_spares_an_unfinished_one():
    today = date(2026, 12, 17)  # a Thursday
    monday = today - timedelta(days=today.weekday())
    last_week = {monday - timedelta(days=7), monday - timedelta(days=5), monday - timedelta(days=3)}
    two_ago = {d - timedelta(days=7) for d in last_week}
    assert week_streak(last_week | two_ago, 3, today) == 2
    # This week has one of three so far: still 2, not broken.
    assert week_streak(last_week | two_ago | {monday}, 3, today) == 2
    # This week reaches the plan: 3.
    this_week = {monday, monday + timedelta(days=1), monday + timedelta(days=2)}
    assert week_streak(last_week | two_ago | this_week, 3, today) == 3
    # A short week in between ends it.
    assert week_streak(last_week | {next(iter(two_ago))}, 3, today) == 1
    assert week_streak(set(), 3, today) == 0


# ── History API ──────────────────────────────────────────────────────────────


def test_log_needs_a_training_setup(client, onboarded):
    assert client.get("/api/training/log", headers=onboarded).status_code == 404


def test_log_lists_days_weeks_volume_and_muscles(client, onboarded):
    _setup(client, onboarded)
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    day = monday - timedelta(days=7)
    _log(client, onboarded, day, "bench_press", [{"weight_kg": 60, "reps": 8, "rir": 2}] * 3)
    _log(client, onboarded, day, "chin_up", [{"reps": 6, "rir": 2}, {"reps": 0, "rir": 0}])
    r = client.put("/api/weights", headers=onboarded, json={"weight_kg": 70, "measured_on": day.isoformat()})
    assert r.status_code in (200, 201), r.text

    r = client.get("/api/training/log?weeks=4", headers=onboarded)
    assert r.status_code == 200, r.text
    log = r.json()
    assert len(log["weeks"]) == 4
    assert log["weeks"][-1]["start"] == monday.isoformat()
    assert log["total_sessions"] == 1 and log["planned_per_week"] == 3

    [entry] = log["days"]
    assert entry["date"] == day.isoformat()
    assert entry["sets"] == 4, "a set with no reps doesn't count"
    assert entry["volume_kg"] == 3 * 60 * 8
    assert entry["kcal"] == round(4 * set_kcal(70, 90)), "4 sets at 70 kg with the muscle goal's 90 s rest"
    bench = next(x for x in entry["exercises"] if x["key"] == "bench_press")
    assert bench["sets"] == 3 and bench["best"] == {"weight_kg": 60, "reps": 8}

    week = next(w for w in log["weeks"] if w["start"] == day.isoformat())
    assert week["sessions"] == 1 and week["sets"] == 4
    assert week["muscles"]["chest"] == 3
    assert week["muscles"]["back"] == 1


def test_log_window_leaves_out_older_days(client, onboarded):
    _setup(client, onboarded)
    old = date.today() - timedelta(weeks=10)
    _log(client, onboarded, old, "bench_press", [{"weight_kg": 50, "reps": 8, "rir": 2}])
    log = client.get("/api/training/log?weeks=4", headers=onboarded).json()
    assert log["days"] == [] and log["total_sessions"] == 1
    assert client.get("/api/training/log?weeks=0", headers=onboarded).status_code == 422


# ── Custom split ─────────────────────────────────────────────────────────────


def test_custom_split_builds_the_users_days_with_the_goals_scheme():
    program = build_custom("strength", "intermediate", [PUSH, PULL, LEGS], 60, "gym")
    assert [s.name for s in program.sessions] == ["Push", "Pull", "Legs"]
    assert [p.exercise.key for p in program.sessions[0].exercises] == PUSH["exercises"]
    bench = program.sessions[0].exercises[0]
    assert (bench.reps_low, bench.reps_high, bench.sets) == (4, 6, 3)
    fly = program.sessions[0].exercises[2]
    assert fly.sets == 2, "accessories get a set fewer"
    for s in program.sessions:
        for slot, p in zip(s.slots, s.exercises, strict=True):
            assert slot.split(":")[-1] == p.exercise.pattern


def test_custom_split_leaves_out_painful_or_impossible_exercises_with_a_note():
    program = build_custom("muscle", "beginner", [PUSH, LEGS], 60, "dumbbells", avoid={"arnold_press"})
    push = [p.exercise.key for p in program.sessions[0].exercises]
    assert "arnold_press" not in push and "bench_press" not in push
    assert any("Left out" in n and "Arnold press" in n for n in program.notes)


def test_custom_split_notes_a_long_day_and_names_unnamed_days():
    many = {
        "name": "",
        "exercises": [
            "back_squat",
            "front_squat",
            "hip_thrust",
            "romanian_deadlift",
            "walking_lunge_db",
            "seated_leg_curl",
            "seated_calf_raise",
            "side_plank",
        ],
    }
    program = build_custom("strength", "advanced", [many, PUSH], 45, "gym")
    assert program.sessions[0].name == "Day 1"
    assert any("Longer than your 45 min" in n for n in program.notes)


def test_custom_split_api_round_trip_and_program(client, onboarded):
    saved = _setup(client, onboarded, split="custom", custom_days=[PUSH, PULL, LEGS], weekdays=[0, 2, 4])
    assert saved["split"] == "custom" and saved["custom_days"][1]["name"] == "Pull"
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["split_label"] == "Your own split"
    assert [s["name"] for s in program["sessions"]] == ["Push", "Pull", "Legs"]
    assert [s["weekday"] for s in program["sessions"]] == [0, 2, 4]
    assert program["sessions"][2]["exercises"][0]["key"] == "back_squat"

    # Swapping inside a custom day works like any other slot, and editing the split clears those swaps.
    slot = program["sessions"][0]["exercises"][0]["slot"]
    assert (
        client.put(
            "/api/training/swap", headers=onboarded, json={"slot": slot, "exercise_key": "db_bench_press"}
        ).status_code
        == 200
    )
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["sessions"][0]["exercises"][0]["key"] == "db_bench_press"
    saved = _setup(client, onboarded, split="custom", custom_days=[PUSH, PULL, LEGS], weekdays=[0, 2, 4])
    assert not any(k.startswith("custom") for k in saved["swaps"])

    # Moving back to a preset split drops the custom days.
    saved = _setup(client, onboarded, split="ppl")
    assert saved["custom_days"] is None


def test_custom_split_refusals(client, onboarded):
    base = {"goal": "muscle", "experience": "intermediate", "session_minutes": 60, "equipment": "gym"}
    refused = [
        {"days_per_week": 3, "split": "custom"},  # no days
        {"days_per_week": 3, "split": "custom", "custom_days": [PUSH, PULL]},  # 2 days for 3
        {"days_per_week": 2, "split": "custom", "custom_days": [PUSH, {"name": "x", "exercises": []}]},
        {"days_per_week": 2, "split": "custom", "custom_days": [PUSH, {"name": "x", "exercises": ["chin_up"] * 2}]},
        {"days_per_week": 2, "split": "custom", "custom_days": [PUSH, {"name": "x", "exercises": ["nope"]}]},
        {"days_per_week": 2, "split": "custom", "custom_days": [PUSH, {"name": "x" * 31, "exercises": ["chin_up"]}]},
        {**base, "equipment": "none", "days_per_week": 2, "split": "custom", "custom_days": [PUSH, PULL]},
    ]
    for body in refused:
        r = client.put("/api/training/profile", headers=onboarded, json=base | body)
        assert r.status_code == 422, (body, r.text)
    r = client.put(
        "/api/training/profile",
        headers=onboarded,
        json=base | {"equipment": "none", "days_per_week": 2, "split": "custom", "custom_days": [PUSH, PULL]},
    )
    assert "kit can't do" in r.json()["detail"]
