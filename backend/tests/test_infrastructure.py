"""Migrations, idempotent logging and rate limiting."""

from datetime import date

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app import models  # noqa: F401
from app.config import get_settings
from app.db import Base, engine
from app.ratelimit import TokenBucket


def test_migrations_match_the_models(client):
    # The client fixture started the app, which ran every migration on the test database.
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == [], f"Models and migrations differ; add a migration: {diff}"


def _meal(client_id: str | None = None) -> dict:
    body = {
        "eaten_on": date.today().isoformat(),
        "meal": "lunch",
        "items": [{"grams": 200, "custom_name": "Thali", "custom_kcal": 650}],
    }
    if client_id:
        body["client_id"] = client_id
    return body


def test_retried_meal_is_logged_once(client, onboarded):
    first = client.post("/api/log", headers=onboarded, json=_meal("3f1c9a2e-0d4b-4c8e-9f1a-2b7d6e5c4a31"))
    retry = client.post("/api/log", headers=onboarded, json=_meal("3f1c9a2e-0d4b-4c8e-9f1a-2b7d6e5c4a31"))
    assert first.status_code == 201 and retry.status_code == 200
    assert [e["id"] for e in retry.json()] == [e["id"] for e in first.json()]
    day = client.get(f"/api/log/day?date={date.today().isoformat()}", headers=onboarded).json()
    assert len(day["entries"]) == 1


def test_client_ids_are_scoped_per_user(client, onboarded):
    from tests.conftest import _register

    other = _register(client, "second-user@example.com")
    shared = "11111111-2222-3333-4444-555555555555"
    assert client.post("/api/log", headers=onboarded, json=_meal(shared)).status_code == 201
    assert client.post("/api/log", headers=other, json=_meal(shared)).status_code == 201


def test_meals_without_client_id_are_not_deduplicated(client, onboarded):
    assert client.post("/api/log", headers=onboarded, json=_meal()).status_code == 201
    assert client.post("/api/log", headers=onboarded, json=_meal()).status_code == 201


def test_token_bucket_allows_a_burst_then_refills():
    now = [0.0]
    bucket = TokenBucket(capacity=3, per_seconds=60, clock=lambda: now[0])
    assert [bucket.take("ip") for _ in range(3)] == [0, 0, 0]
    assert bucket.take("ip") == 20  # one token every 20 s
    assert bucket.take("other-ip") == 0
    now[0] = 20.0
    assert bucket.take("ip") == 0


def test_demo_endpoint_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    codes = [client.post("/api/auth/demo").status_code for _ in range(4)]
    assert codes[:3] == [201, 201, 201]
    assert codes[3] == 429
