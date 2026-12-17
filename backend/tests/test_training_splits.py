"""Split choice, weekday schedule and the calorie estimate for lifting."""

from datetime import date

import pytest

from app.training.exercises import BY_KEY
from app.training.program import SPLIT_STYLES, build_program, weekdays_for
from app.training.service import RESISTANCE_MET, set_kcal
from tests.test_training import _setup


@pytest.mark.parametrize("split", sorted(SPLIT_STYLES))
def test_every_split_builds_for_every_day_count_it_allows(split):
    for days in SPLIT_STYLES[split]:
        for kit in ("none", "dumbbells", "gym"):
            if split == "bro" and kit == "none":
                with pytest.raises(ValueError):
                    build_program("muscle", "intermediate", days, 60, kit, split=split)
                continue
            program = build_program("muscle", "intermediate", days, 60, kit, split=split)
            assert len(program.sessions) == days
            for s in program.sessions:
                assert s.exercises, (split, days, kit, s.name)
                keys = [p.exercise.key for p in s.exercises]
                assert len(keys) == len(set(keys)), "an exercise repeats inside one session"
                assert len(s.slots) == len(s.exercises) == len(set(s.slots))
                for slot, p in zip(s.slots, s.exercises, strict=True):
                    assert slot.split(":")[-1] == p.exercise.pattern


def test_bro_split_gives_each_body_part_its_day_with_variety():
    program = build_program("muscle", "intermediate", 5, 75, "gym", split="bro")
    assert [s.name for s in program.sessions] == ["Chest", "Back", "Legs", "Shoulders", "Arms"]
    arms = program.sessions[4]
    assert {p.exercise.primary for p in arms.exercises} == {"biceps", "triceps"}
    assert len(arms.exercises) >= 5
    assert any("once a week" in n for n in program.notes)


def test_split_must_support_the_days():
    with pytest.raises(ValueError):
        build_program("muscle", "intermediate", 3, 60, "gym", split="bro")


def test_weekdays_default_and_chosen():
    assert weekdays_for(3, None) == [0, 2, 4]
    assert weekdays_for(3, [5, 1, 3]) == [1, 3, 5]
    assert weekdays_for(3, [0, 1]) == [0, 2, 4]  # doesn't fit: back to the default


def test_set_kcal_is_net_of_rest():
    # 70 kg, 90 s rest: (3.5 - 1) MET x 70 kg x 135 s.
    assert set_kcal(70, 90) == pytest.approx((RESISTANCE_MET - 1) * 70 * 135 / 3600)


def test_api_split_and_weekdays(client, onboarded):
    profile = _setup(client, onboarded, days_per_week=5, split="bro", weekdays=[0, 1, 2, 3, 5])
    assert profile["split"] == "bro" and profile["weekdays"] == [0, 1, 2, 3, 5]
    program = client.get("/api/training/program", headers=onboarded).json()
    assert program["split_label"] == "Body part (bro split)"
    assert [s["weekday"] for s in program["sessions"]] == [0, 1, 2, 3, 5]
    assert [s["name"] for s in program["sessions"]][0] == "Chest"
    planned = {s["weekday"]: s["day"] for s in program["sessions"]}
    assert program["today_day"] == planned.get(date.today().weekday())
    # A pattern's second exercise in a session has its own slot, and can be swapped on its own.
    chest = program["sessions"][0]["exercises"]
    second = next(x for x in chest if x["slot"] == "chest:2:h_push")
    other = next(a["key"] for a in second["alternatives"] if a["key"] not in {x["key"] for x in chest})
    r = client.put("/api/training/swap", headers=onboarded, json={"slot": "chest:2:h_push", "exercise_key": other})
    assert r.status_code == 200, r.text
    chest = client.get("/api/training/program", headers=onboarded).json()["sessions"][0]["exercises"]
    assert next(x for x in chest if x["slot"] == "chest:2:h_push")["key"] == other


REFUSED = [
    {"split": "bro", "days_per_week": 3},
    {"split": "bro", "days_per_week": 5, "equipment": "none"},
    {"split": "ppl", "days_per_week": 4},
    {"days_per_week": 3, "weekdays": [0, 1]},
    {"days_per_week": 3, "weekdays": [0, 0, 1]},
    {"days_per_week": 3, "weekdays": [0, 1, 7]},
]


def test_api_refuses_splits_and_weekdays_that_dont_fit(client, onboarded):
    body = {"goal": "muscle", "experience": "intermediate", "days_per_week": 3, "session_minutes": 60}
    for changes in REFUSED:
        r = client.put("/api/training/profile", headers=onboarded, json=body | {"equipment": "gym"} | changes)
        assert r.status_code == 422, (changes, r.text)


def test_calories_for_planned_and_logged_lifting(client, onboarded):
    _setup(client, onboarded)  # the onboarding weigh-in is 62 kg
    program = client.get("/api/training/program", headers=onboarded).json()
    session = program["sessions"][0]
    first = session["exercises"][0]
    assert first["kcal_per_set"] == pytest.approx(round(set_kcal(62, first["rest_s"]), 1))
    assert session["kcal"] > 0
    assert program["kcal_today"] is None
    before = client.get("/api/today", headers=onboarded).json()
    assert before["training_kcal"] is None

    sets = [{"weight_kg": 40 if BY_KEY[first["key"]].loaded else None, "reps": 10, "rir": 2}] * 3
    body = {"performed_on": date.today().isoformat(), "exercise_key": first["key"], "sets": sets}
    assert client.put("/api/training/sets", headers=onboarded, json=body).status_code == 200
    expected = round(3 * set_kcal(62, first["rest_s"]))
    assert client.get("/api/training/program", headers=onboarded).json()["kcal_today"] == expected
    today = client.get("/api/today", headers=onboarded).json()
    assert today["training_kcal"] == expected
    assert today["target"]["calories"] == before["target"]["calories"]  # shown, never added to the target
