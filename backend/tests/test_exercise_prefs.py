"""Ordering a slot's options by what the user keeps (app.training.prefs, eval/EXERCISE_PREF_PROTOCOL.md)."""

from datetime import date, timedelta

from app.training.exercises import candidates
from app.training.program import build_program


def _setup(client, headers):
    body = {"goal": "muscle", "experience": "intermediate", "days_per_week": 3, "session_minutes": 60}
    r = client.put("/api/training/profile", headers=headers, json=body | {"equipment": "gym"})
    assert r.status_code == 200, r.text


def _first(client, headers):
    return client.get("/api/training/program", headers=headers).json()["sessions"][0]["exercises"][0]


def _rate(client, headers, key, slot, rating, day=None):
    day = (day or date.today() - timedelta(days=1)).isoformat()
    body = {"exercise_key": key, "slot": slot, "rated_on": day, "rating": rating}
    assert client.post("/api/training/feedback", headers=headers, json=body).status_code == 200


def _log(client, headers, key, day):
    sets = [{"weight_kg": 40, "reps": 10, "rir": 2}]
    body = {"performed_on": day.isoformat(), "exercise_key": key, "sets": sets}
    assert client.put("/api/training/sets", headers=headers, json=body).status_code == 200


def test_candidates_follow_the_preference_and_keep_library_order_on_ties():
    fixed = [e.key for e in candidates("squat", "gym", 3, set())]
    assert [e.key for e in candidates("squat", "gym", 3, set(), {})] == fixed
    liked = fixed[-1]
    assert [e.key for e in candidates("squat", "gym", 3, set(), {liked: 0.8})] == [liked, *fixed[:-1]]
    disliked = fixed[0]
    assert [e.key for e in candidates("squat", "gym", 3, set(), {disliked: 0.3})] == [*fixed[1:], disliked]


def test_a_swap_still_wins_over_the_preference():
    fixed = [e.key for e in candidates("squat", "gym", 2, set())]
    program = build_program(
        "muscle", "intermediate", 3, 60, "gym", swaps={"full_a:squat": fixed[0]}, pref={fixed[0]: 0.1}
    )
    assert program.sessions[0].exercises[0].exercise.key == fixed[0]


def test_a_disliked_exercise_gives_way_and_the_card_says_why(client, onboarded):
    _setup(client, onboarded)
    first = _first(client, onboarded)
    assert first["from_ratings"] is False
    _rate(client, onboarded, first["key"], first["slot"], "disliked")
    after = _first(client, onboarded)
    assert after["slot"] == first["slot"] and after["key"] != first["key"]
    assert after["from_ratings"] is True
    # Choosing the old exercise back by hand is a swap: the user's choice stands and is not labelled.
    r = client.put("/api/training/swap", headers=onboarded, json={"slot": first["slot"], "exercise_key": first["key"]})
    assert r.status_code == 200
    swapped = _first(client, onboarded)
    assert swapped["key"] == first["key"] and swapped["from_ratings"] is False


def test_todays_rating_changes_the_plan_from_tomorrow(client, onboarded):
    _setup(client, onboarded)
    first = _first(client, onboarded)
    _rate(client, onboarded, first["key"], first["slot"], "disliked", date.today())
    assert _first(client, onboarded)["key"] == first["key"]


def test_logging_keeps_an_exercise_and_a_turn_down_that_day_does_not_count_as_kept(client, onboarded):
    _setup(client, onboarded)
    first = _first(client, onboarded)
    today = date.today() - timedelta(days=1)  # "today" here is yesterday: only days before today count
    # Two logged days outweigh one later "skipped": (1 + 2) / (2 + 2 + 1) = 0.6 stays above an untried 0.5.
    for back in (3, 2):
        _log(client, onboarded, first["key"], today - timedelta(days=back))
    _rate(client, onboarded, first["key"], first["slot"], "skipped", today - timedelta(days=1))
    assert _first(client, onboarded)["key"] == first["key"]
    # Logged but rated "disliked" on the same day: turned down, not kept. (1 + 2) / (2 + 2 + 2) = 0.5, a tie, which
    # keeps the library order, and a third turn-down moves it.
    _log(client, onboarded, first["key"], today)
    _rate(client, onboarded, first["key"], first["slot"], "disliked", today)
    assert _first(client, onboarded)["key"] == first["key"]
    _rate(client, onboarded, first["key"], first["slot"], "skipped", today - timedelta(days=4))
    assert _first(client, onboarded)["key"] != first["key"]
