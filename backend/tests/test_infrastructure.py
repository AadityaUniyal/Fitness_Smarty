"""Migrations, idempotent logging and rate limiting."""

from datetime import date

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import select

from app import models  # noqa: F401
from app.config import get_settings
from app.db import Base, engine
from app.ratelimit import TokenBucket, client_ip, remove_idle_buckets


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


def test_rate_limit_buckets_are_shared_between_server_instances(client):
    now = [1_000.0]
    first, second = (TokenBucket(capacity=2, per_seconds=60, clock=lambda: now[0]) for _ in range(2))
    assert first.take("login:198.51.100.200") == 0
    assert second.take("login:198.51.100.200") == 0  # another instance sees the token already spent
    assert first.take("login:198.51.100.200") == 30


def test_idle_rate_limit_buckets_are_removed(client):
    from app.db import SessionLocal
    from app.models import RateLimitBucket

    TokenBucket(capacity=2, per_seconds=60, clock=lambda: 5.0).take("login:198.51.100.201")  # long ago
    TokenBucket(capacity=2, per_seconds=60).take("login:198.51.100.202")  # now
    with SessionLocal() as db:
        remove_idle_buckets(db)
        keys = {k for k in db.scalars(select(RateLimitBucket.key)) if k.startswith("login:198.51.100.20")}
    assert "login:198.51.100.201" not in keys
    assert "login:198.51.100.202" in keys


def test_demo_endpoint_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    codes = [client.post("/api/auth/demo").status_code for _ in range(4)]
    assert codes[:3] == [201, 201, 201]
    assert codes[3] == 429


def _request(headers: dict[str, str], peer: str = "10.0.0.1"):
    from starlette.requests import Request

    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (peer, 1234)})


def test_client_ip_never_trusts_what_the_client_wrote(monkeypatch):
    settings = get_settings()
    forged = {"X-Forwarded-For": "203.0.113.9, 198.51.100.4, 172.68.0.1, 10.1.2.3"}

    monkeypatch.setattr(settings, "client_ip_source", "cf-connecting-ip")
    assert client_ip(_request({**forged, "CF-Connecting-IP": "198.51.100.4"})) == "198.51.100.4"
    assert client_ip(_request(forged)) == "10.0.0.1"  # header missing: the connection, not the forged entry

    monkeypatch.setattr(settings, "client_ip_source", "xff-last")
    assert client_ip(_request({"X-Forwarded-For": "203.0.113.9, 198.51.100.4"})) == "198.51.100.4"
    assert client_ip(_request({})) == "10.0.0.1"

    monkeypatch.setattr(settings, "client_ip_source", "peer")
    assert client_ip(_request(forged)) == "10.0.0.1"


def test_client_ip_source_follows_the_platform(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "client_ip_source", "")
    for name in ("RENDER", "RENDER_SERVICE_ID", "AWS_LAMBDA_FUNCTION_NAME"):
        monkeypatch.delenv(name, raising=False)
    assert settings.client_ip_mode == "peer"
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "smarty-api")
    assert settings.client_ip_mode == "xff-last"
    monkeypatch.setenv("RENDER", "true")
    assert settings.client_ip_mode == "cf-connecting-ip"


def test_forging_x_forwarded_for_does_not_skip_the_sign_in_limit(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "client_ip_source", "cf-connecting-ip")
    body = {"email": "nobody-forged-xff@example.com", "password": "not the password"}
    codes = [
        client.post(
            "/api/auth/login",
            json=body,
            headers={"CF-Connecting-IP": "198.51.100.77", "X-Forwarded-For": f"203.0.113.{i}"},
        ).status_code
        for i in range(11)
    ]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429
    other = client.post("/api/auth/login", json=body, headers={"CF-Connecting-IP": "198.51.100.78"})
    assert other.status_code == 401  # a different caller still has their own allowance


def test_telemetry_and_metrics_endpoint(client, onboarded):
    r = client.get("/api/foods/search?q=rice", headers=onboarded)
    assert r.status_code == 200
    assert "X-Response-Time-Ms" in r.headers
    m = client.get("/metrics")
    assert m.status_code == 200
    data = m.json()
    assert "food_search" in data["models"]
    assert data["models"]["food_search"]["count"] >= 1


def test_idempotency_key_header_deduplicates_cardio(client, onboarded):
    today = date.today().isoformat()
    hdrs = {**onboarded, "Idempotency-Key": "hdr-cardio-001"}
    r1 = client.post("/api/activity/cardio", headers=hdrs, json={"day": today, "kind": "walk", "minutes": 20})
    r2 = client.post("/api/activity/cardio", headers=hdrs, json={"day": today, "kind": "walk", "minutes": 20})
    assert r1.status_code == 201 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]


def test_opt_in_luteal_phase_flag(client, onboarded):
    today = date.today().isoformat()
    r = client.put(
        f"/api/coach/phase-flag?today={today}",
        headers=onboarded,
        json={"share_luteal_flag": True, "late_luteal": True},
    )
    assert r.status_code == 200
    assert r.json() == {"share_luteal_flag": True, "late_luteal": True}
    g = client.get(f"/api/coach/phase-flag?today={today}", headers=onboarded)
    assert g.status_code == 200 and g.json()["late_luteal"] is True
