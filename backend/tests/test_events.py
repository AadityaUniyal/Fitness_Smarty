"""Product events for the sign-up funnel: each fires once, demo accounts record nothing, the return windows'
edges, export and delete, and the funnel behind the job token."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import OperationalError

from app import events
from app.config import get_settings
from app.db import SessionLocal
from app.models import ProductEvent, User

PROFILE = {
    "name": "Asha",
    "sex": "female",
    "birth_year": 1998,
    "height_cm": 160,
    "weight_kg": 62,
    "activity": "light",
    "goal_kind": "lose",
    "goal_rate_kg_per_week": 0.4,
}
TOKEN = "funnel-secret-for-tests"


def _user_id(client, headers) -> int:
    return client.get("/api/me", headers=headers).json()["id"]


def _events(user_id: int) -> list[tuple[str, date]]:
    with SessionLocal() as db:
        rows = db.execute(
            select(ProductEvent.event, ProductEvent.day)
            .where(ProductEvent.user_id == user_id)
            .order_by(ProductEvent.id)
        )
        return [tuple(r) for r in rows]


def _last_seen(user_id: int) -> date | None:
    with SessionLocal() as db:
        return db.get(User, user_id).last_seen_on


def _signed_up_days_ago(user_id: int, days: int, last_seen: date | None = None) -> None:
    """Move the signup back by whole days (no DST in IST, so the day count is exact) and forget the last visit."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        user.created_at = datetime.now(UTC) - timedelta(days=days)
        user.last_seen_on = last_seen
        db.execute(delete(ProductEvent).where(ProductEvent.user_id == user_id))
        db.commit()


def _log(client, headers, client_id: str | None = None):
    body = {
        "eaten_on": date.today().isoformat(),
        "meal": "lunch",
        "items": [{"grams": 200, "custom_name": "Thali", "custom_kcal": 650}],
    }
    if client_id:
        body["client_id"] = client_id
    return client.post("/api/log", headers=headers, json=body)


def test_setup_finished_and_first_log_each_fire_once(client, auth):
    user_id = _user_id(client, auth)
    assert _events(user_id) == []  # signing up and opening the app on day 0 is not an event
    assert _last_seen(user_id) == events.today()

    assert client.put("/api/me/profile", headers=auth, json=PROFILE).status_code == 200
    assert _events(user_id) == [("setup_finished", events.today())]
    # Editing the profile later is not finishing setup again.
    assert client.put("/api/me/profile", headers=auth, json={**PROFILE, "height_cm": 161}).status_code == 200

    assert _log(client, auth).status_code == 201
    retry_id = str(uuid4())
    assert _log(client, auth, retry_id).status_code == 201
    assert _log(client, auth, retry_id).status_code == 200  # an offline retry of the same meal
    assert _events(user_id) == [("setup_finished", events.today()), ("first_log", events.today())]


def test_first_log_means_the_first_entry_ever(client, onboarded):
    user_id = _user_id(client, onboarded)
    assert _log(client, onboarded).status_code == 201
    with SessionLocal() as db:  # as if this person had logged before events existed
        db.execute(delete(ProductEvent).where(ProductEvent.user_id == user_id, ProductEvent.event == "first_log"))
        db.commit()
    assert _log(client, onboarded).status_code == 201
    assert [e for e, _ in _events(user_id)] == ["setup_finished"]


def test_recording_an_event_twice_keeps_one_row(client, auth):
    user_id = _user_id(client, auth)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        events.record(db, user, "first_log")
        events.record(db, user, "first_log", events.today() + timedelta(days=1))  # a racing second request
        db.commit()
        with pytest.raises(ValueError):
            events.record(db, user, "opened_settings")
    assert _events(user_id) == [("first_log", events.today())]


def test_demo_accounts_record_nothing(client, auth):
    user_id = _user_id(client, auth)
    with SessionLocal() as db:
        db.get(User, user_id).is_demo = True
        db.commit()
    _signed_up_days_ago(user_id, 8)  # inside the week-1 window
    assert client.put("/api/me/profile", headers=auth, json=PROFILE).status_code == 200
    assert _log(client, auth).status_code == 201
    assert _events(user_id) == []
    assert _last_seen(user_id) is None  # not even the daily visit is written


def test_return_window_edges(client, auth):
    user_id = _user_id(client, auth)
    edges = {6: None, 7: "week1_return", 13: "week1_return", 14: None}
    edges |= {27: None, 28: "week4_return", 34: "week4_return", 35: None}
    for days, expected in edges.items():
        _signed_up_days_ago(user_id, days)
        assert client.get("/api/me", headers=auth).status_code == 200
        assert _events(user_id) == ([(expected, events.today())] if expected else []), f"day {days}"
        assert _last_seen(user_id) == events.today()


def test_a_return_is_written_once_and_visits_at_most_once_a_day(client, auth, monkeypatch):
    user_id = _user_id(client, auth)
    _signed_up_days_ago(user_id, 9, last_seen=events.today() - timedelta(days=2))  # last seen on day 7

    # Seen on day 7 means the week-1 return was already recorded with it, so day 9 doesn't try again.
    recorded = []
    original = events.record
    monkeypatch.setattr(events, "record", lambda *a, **k: (recorded.append(a[2]), original(*a, **k)))
    assert client.get("/api/me", headers=auth).status_code == 200
    assert recorded == [] and _last_seen(user_id) == events.today()

    # Last seen before the window: the first visit inside it records the return, once.
    _signed_up_days_ago(user_id, 9, last_seen=events.today() - timedelta(days=3))
    client.get("/api/me", headers=auth)
    assert recorded == ["week1_return"] and _events(user_id) == [("week1_return", events.today())]

    # Later requests the same day never get past the date check in get_current_user.
    def must_not_run(*_args, **_kwargs):
        raise AssertionError("a second visit write on the same day")

    monkeypatch.setattr(events, "note_visit", must_not_run)
    for _ in range(3):
        assert client.get("/api/me", headers=auth).status_code == 200


def test_a_failed_event_write_never_fails_the_request(client, auth, monkeypatch):
    user_id = _user_id(client, auth)
    _signed_up_days_ago(user_id, 10)

    def broken(*_args, **_kwargs):
        raise OperationalError("INSERT", {}, Exception("database is busy"))

    monkeypatch.setattr(events, "record", broken)
    assert client.get("/api/me", headers=auth).status_code == 200
    assert _events(user_id) == [] and _last_seen(user_id) is None  # rolled back together; tried again next time
    monkeypatch.undo()
    client.get("/api/me", headers=auth)
    assert _events(user_id) == [("week1_return", events.today())]


def test_export_includes_events_and_delete_removes_them(client, onboarded):
    assert _log(client, onboarded).status_code == 201
    user_id = _user_id(client, onboarded)
    export = client.get("/api/me/export", headers=onboarded).json()
    today = events.today().isoformat()
    assert export["product_events"] == [
        {"event": "setup_finished", "day": today},
        {"event": "first_log", "day": today},
    ]
    assert export["last_seen_on"] == today

    # Deleting the account takes the events with it, on SQLite too (no foreign-key cascade there).
    assert client.delete("/api/me?confirm=DELETE", headers=onboarded).status_code == 204
    assert _events(user_id) == []


def test_funnel_needs_the_job_token(client):
    settings = get_settings()
    assert client.get("/api/jobs/funnel").status_code == 404  # off until the owner sets JOB_TOKEN
    settings.job_token = TOKEN
    try:
        assert client.get("/api/jobs/funnel").status_code == 401
        assert client.get("/api/jobs/funnel", headers={"X-Job-Token": "wrong"}).status_code == 401
        ok = client.get("/api/jobs/funnel", headers={"X-Job-Token": TOKEN})
        assert ok.status_code == 200, ok.text
        assert ok.json()["windows"] == {"week1_return": [7, 13], "week4_return": [28, 34]}
    finally:
        settings.job_token = ""


def _seed_user(db, email: str, signup: date, done: dict[str, date], demo: bool = False) -> None:
    """A user who signed up at noon IST on ``signup`` and reached each event in ``done`` on its day."""
    user = User(
        email=email,
        name="Funnel",
        is_demo=demo,
        created_at=datetime(signup.year, signup.month, signup.day, 6, 30, tzinfo=UTC),
    )
    db.add(user)
    db.flush()
    db.add_all([ProductEvent(user_id=user.id, event=event, day=day) for event, day in done.items()])


def test_funnel_counts_cohorts_and_marks_windows_not_yet_due(client):
    # Early 2025, so nobody else in the test database falls in these signup weeks.
    with SessionLocal() as db:
        _seed_user(
            db,
            "funnel-mon@example.com",
            date(2025, 1, 6),  # Monday
            {"setup_finished": date(2025, 1, 6), "first_log": date(2025, 1, 7), "week1_return": date(2025, 1, 13)},
        )
        _seed_user(db, "funnel-sun@example.com", date(2025, 1, 12), {"setup_finished": date(2025, 1, 12)})  # Sunday
        _seed_user(
            db,
            "funnel-demo@example.com",
            date(2025, 1, 7),
            {"setup_finished": date(2025, 1, 7), "first_log": date(2025, 1, 7)},
            demo=True,
        )
        _seed_user(db, "funnel-later@example.com", date(2025, 2, 5), {})
        db.commit()

    settings = get_settings()
    settings.job_token = TOKEN

    def cohorts(as_of: str, weeks: int = 12) -> list[dict]:
        r = client.get(f"/api/jobs/funnel?today={as_of}&weeks={weeks}", headers={"X-Job-Token": TOKEN})
        assert r.status_code == 200, r.text
        return r.json()["cohorts"]

    not_due = {"status": "not_yet_due", "count": None, "reached": 0}
    try:
        # End of the signup week: nobody has reached day 7, so week 1 is not due (null, not 0), and the return
        # recorded later doesn't count yet. The demo account is left out.
        [week] = cohorts("2025-01-12")
        assert week == {
            "week_start": "2025-01-06",
            "signed_up": 2,
            "setup_finished": 2,
            "first_log": 1,
            "week1_return": not_due,
            "week4_return": not_due,
        }
        # Day 8 for Monday's signup, day 2 for Sunday's: the window is open for one of them.
        [week] = cohorts("2025-01-14")
        assert week["week1_return"] == {"status": "open", "count": 1, "reached": 1}
        # Day 13 for Sunday's signup is still inside its window; day 14 closes it for everyone.
        assert cohorts("2025-01-25")[0]["week1_return"] == {"status": "open", "count": 1, "reached": 2}
        assert cohorts("2025-01-26")[0]["week1_return"] == {"status": "final", "count": 1, "reached": 2}
        assert cohorts("2025-01-26")[0]["week4_return"] == not_due

        # Monday's signup reaches day 28 without coming back: a real 0, not "not yet due".
        early, later = cohorts("2025-02-05")
        assert early["week4_return"] == {"status": "open", "count": 0, "reached": 1}
        assert later == {
            "week_start": "2025-02-03",
            "signed_up": 1,
            "setup_finished": 0,
            "first_log": 0,
            "week1_return": not_due,
            "week4_return": not_due,
        }
        assert [c["week_start"] for c in cohorts("2025-02-05", weeks=1)] == ["2025-02-03"]
        assert [c["week_start"] for c in cohorts("2025-02-05", weeks=5)] == ["2025-01-06", "2025-02-03"]
    finally:
        settings.job_token = ""
