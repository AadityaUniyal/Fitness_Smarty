"""Writes from two devices, or late from an offline queue: the newest recorded write wins."""

from datetime import UTC, date, datetime, timedelta

from app.versions import is_stale, recorded


def _at(minutes_ago: float) -> str:
    return (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat()


def _put_sets(client, headers, sets, recorded_at=None, day=None):
    body = {"performed_on": (day or date.today()).isoformat(), "exercise_key": "push_up", "sets": sets}
    if recorded_at:
        body["recorded_at"] = recorded_at
    return client.put("/api/training/sets", headers=headers, json=body)


def test_future_device_times_count_as_now():
    ahead = datetime.now(UTC) + timedelta(days=1)
    assert recorded(ahead) <= datetime.now(UTC)
    assert not is_stale(recorded(None), None)
    assert is_stale(datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 2))  # naive stored times are UTC


def test_older_set_save_arriving_late_is_refused(client, onboarded):
    newer = [{"weight_kg": None, "reps": 15, "rir": 2}]
    older = [{"weight_kg": None, "reps": 8, "rir": 2}]
    assert _put_sets(client, onboarded, newer, _at(1)).status_code == 200
    late = _put_sets(client, onboarded, older, _at(30))  # recorded earlier, e.g. on a phone that was offline
    assert late.status_code == 409
    assert late.json()["detail"]["sets"] == newer
    # Resending the same save is still fine (idempotent), and a newer one replaces it.
    assert _put_sets(client, onboarded, newer, _at(1)).status_code == 200
    assert _put_sets(client, onboarded, older, _at(0)).status_code == 200


def test_clearing_sets_is_a_version_too(client, onboarded):
    yesterday = date.today() - timedelta(days=1)
    assert _put_sets(client, onboarded, [], _at(1), yesterday).status_code == 200
    assert (
        _put_sets(client, onboarded, [{"weight_kg": None, "reps": 9, "rir": 1}], _at(5), yesterday).status_code == 409
    )


def test_saves_without_a_time_still_work(client, onboarded):
    assert _put_sets(client, onboarded, [{"weight_kg": None, "reps": 10, "rir": 2}]).status_code == 200
    assert _put_sets(client, onboarded, [{"weight_kg": None, "reps": 11, "rir": 2}]).status_code == 200


def test_entry_edits_newest_wins_and_deletes_win(client, onboarded):
    today = date.today().isoformat()
    item = {"grams": 100, "custom_name": "Upma", "custom_kcal": 200}
    entry = client.post("/api/log", headers=onboarded, json={"eaten_on": today, "meal": "breakfast", "items": [item]})
    entry_id = entry.json()[0]["id"]

    first = client.patch(f"/api/log/{entry_id}", headers=onboarded, json={"grams": 150, "recorded_at": _at(1)})
    assert first.status_code == 200
    stale = client.patch(f"/api/log/{entry_id}", headers=onboarded, json={"grams": 50, "recorded_at": _at(20)})
    assert stale.status_code == 409
    assert stale.json()["detail"]["entry"]["grams"] == 150
    assert client.patch(f"/api/log/{entry_id}", headers=onboarded, json={"grams": 120}).status_code == 200

    assert client.delete(f"/api/log/{entry_id}", headers=onboarded).status_code == 204
    after = client.patch(f"/api/log/{entry_id}", headers=onboarded, json={"grams": 90, "recorded_at": _at(0)})
    assert after.status_code == 404
