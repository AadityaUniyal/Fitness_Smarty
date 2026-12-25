from datetime import date, timedelta

from sqlalchemy import select


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_health_reports_the_deployed_commit(client, monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    assert client.get("/health").json()["commit"] == "local"
    monkeypatch.setenv("GIT_COMMIT", "67ee30f")  # the Docker image
    assert client.get("/health").json()["commit"] == "67ee30f"
    monkeypatch.setenv("RENDER_GIT_COMMIT", "8642ab96371369e12c7924c29fabc914af9bf652")
    assert client.get("/health").json()["commit"] == "8642ab9"


def test_api_responses_carry_security_headers(client):
    r = client.get("/api/me")  # an error response still carries them
    assert r.status_code == 401
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/health").headers
    # Local runs keep Swagger UI working: no policy or HSTS off the deployed server.
    assert "content-security-policy" not in r.headers


def test_deployed_api_adds_a_policy_and_hsts():
    from app.main import security_headers

    headers = security_headers("/api/log", deployed=True)
    assert headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert headers["Strict-Transport-Security"].startswith("max-age=31536000")


def test_register_login_and_duplicate(client):
    body = {"email": "Ravi@Example.com", "password": "long enough pw", "name": "Ravi"}
    assert client.post("/api/auth/register", json=body).status_code == 201
    assert client.post("/api/auth/register", json=body).status_code == 409
    assert (
        client.post("/api/auth/login", json={"email": "ravi@example.com", "password": "long enough pw"}).status_code
        == 200
    )
    assert client.post("/api/auth/login", json={"email": "ravi@example.com", "password": "wrong"}).status_code == 401


def test_short_password_rejected(client):
    r = client.post("/api/auth/register", json={"email": "x@example.com", "password": "short", "name": "X"})
    assert r.status_code == 422


def test_user_endpoints_require_a_valid_token(client):
    for path in ("/api/me", "/api/today", "/api/coach", "/api/weights", "/api/log/day?date=2026-01-01"):
        assert client.get(path).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_coach_needs_onboarding(client, auth):
    assert client.get("/api/me", headers=auth).json()["onboarded"] is False
    assert client.get("/api/today", headers=auth).status_code == 409


def test_onboarding_sets_profile_weight_and_target(client, onboarded):
    me = client.get("/api/me", headers=onboarded).json()
    assert me["onboarded"] is True
    today = client.get("/api/today", headers=onboarded).json()
    assert today["latest_weight"]["weight_kg"] == 62
    assert 1200 <= today["target"]["calories"] <= 2500
    assert today["target"]["confidence"] == "low"  # no history yet: formula only
    assert today["target"]["explanation"]


def test_log_flow_computes_nutrients_on_server(client, onboarded):
    parsed = client.post("/api/foods/parse", headers=onboarded, json={"text": "1 glass doodh aur 2 kele"}).json()
    names = [i["food"]["name"] for i in parsed["items"]]
    assert names == ["Milk (whole)", "Banana"]
    items = [{"food_code": i["food"]["code"], "grams": i["grams"], "portion_text": i["text"]} for i in parsed["items"]]
    today = date.today().isoformat()
    created = client.post("/api/log", headers=onboarded, json={"eaten_on": today, "meal": "breakfast", "items": items})
    assert created.status_code == 201
    day = client.get(f"/api/log/day?date={today}", headers=onboarded).json()
    assert round(day["totals"]["kcal"]) == round(parsed["totals"]["kcal"])

    entry_id = day["entries"][0]["id"]
    halved = client.patch(f"/api/log/{entry_id}", headers=onboarded, json={"grams": 122}).json()
    assert abs(halved["kcal"] - day["entries"][0]["kcal"] / 2) < 0.2
    assert client.delete(f"/api/log/{entry_id}", headers=onboarded).status_code == 204


def test_summary_totals_per_day_and_respects_window(client, onboarded):
    today = date.today()
    for day, kcal in [(today, 300), (today, 200), (today - timedelta(days=3), 500), (today - timedelta(days=40), 900)]:
        item = {"grams": 100, "custom_name": "Thali", "custom_kcal": kcal}
        client.post("/api/log", headers=onboarded, json={"eaten_on": day.isoformat(), "meal": "lunch", "items": [item]})
    rows = client.get("/api/log/summary?days=30", headers=onboarded).json()
    assert [(r["date"], r["kcal"], r["entries"]) for r in rows] == [
        ((today - timedelta(days=3)).isoformat(), 500, 1),
        (today.isoformat(), 500, 2),
    ]


def test_custom_food_requires_name_and_calories(client, onboarded):
    today = date.today().isoformat()
    bad = {"eaten_on": today, "meal": "snack", "items": [{"grams": 100}]}
    assert client.post("/api/log", headers=onboarded, json=bad).status_code == 422
    good = {"eaten_on": today, "meal": "snack", "items": [{"grams": 70, "custom_name": "Maggi", "custom_kcal": 310}]}
    assert client.post("/api/log", headers=onboarded, json=good).json()[0]["kcal"] == 310


def test_users_cannot_touch_each_others_data(client, onboarded):
    from tests.conftest import _register

    other = _register(client, "intruder@example.com")
    today = date.today().isoformat()
    entry = client.post(
        "/api/log",
        headers=onboarded,
        json={
            "eaten_on": today,
            "meal": "lunch",
            "items": [{"grams": 50, "custom_name": "Dal", "custom_kcal": 60}],
        },
    ).json()[0]
    assert client.patch(f"/api/log/{entry['id']}", headers=other, json={"grams": 1}).status_code == 404
    assert client.delete(f"/api/log/{entry['id']}", headers=other).status_code == 404
    assert client.get(f"/api/log/day?date={today}", headers=other).json()["entries"] == []


def test_weight_upsert_is_one_per_day(client, onboarded):
    day = (date.today() - timedelta(days=1)).isoformat()
    client.put("/api/weights", headers=onboarded, json={"measured_on": day, "weight_kg": 61.8})
    client.put("/api/weights", headers=onboarded, json={"measured_on": day, "weight_kg": 61.5})
    weights = [w for w in client.get("/api/weights", headers=onboarded).json() if w["measured_on"] == day]
    assert [w["weight_kg"] for w in weights] == [61.5]


def test_demo_account_has_history_and_adaptive_estimate(client):
    token = client.post("/api/auth/demo").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    coach = client.get("/api/coach", headers=headers).json()
    assert coach["logged_days"] >= 20 and coach["weigh_ins"] >= 20
    assert coach["data_tdee"] is not None
    assert len(coach["history"]) >= 7
    assert client.get("/api/me", headers=headers).json()["is_demo"] is True
    forecast = coach["forecast"]
    assert forecast is not None and len(forecast["points"]) == 8
    assert all(p["low80_kg"] < p["mean_kg"] < p["high80_kg"] for p in forecast["points"])
    widths = [p["high80_kg"] - p["low80_kg"] for p in forecast["points"]]
    assert widths == sorted(widths)  # less certain the further ahead
    assert len(forecast["explanation"]) == 3


def test_demo_account_has_no_password_to_sign_in_with(client):
    from app.db import SessionLocal
    from app.models import User

    token = client.post("/api/auth/demo").json()["access_token"]
    email = client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()["email"]
    with SessionLocal() as db:
        assert db.scalar(select(User.password_hash).where(User.email == email)) is None
    for password in ("", "x" * 12, "correct horse"):
        assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code in (401, 422)


def test_new_user_has_no_forecast(client, onboarded):
    assert client.get("/api/coach", headers=onboarded).json()["forecast"] is None


def test_export_and_delete_account(client):
    from tests.conftest import _register

    headers = _register(client, "leaver@example.com")
    assert client.get("/api/me/export", headers=headers).json()["profile"]["email"] == "leaver@example.com"
    assert client.delete("/api/me?confirm=nope", headers=headers).status_code == 422
    assert client.delete("/api/me?confirm=DELETE", headers=headers).status_code == 204
    assert client.get("/api/me", headers=headers).status_code == 401


def test_deleting_an_account_cascades_to_tables_without_an_orm_relationship(client):
    """SQLite enforces foreign keys here as Postgres does, so ON DELETE CASCADE clears goals and plan decisions."""
    from sqlalchemy import func, text

    from app.db import SessionLocal
    from app.models import Goal, PlanDecision

    token = client.post("/api/auth/demo").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    user_id = client.get("/api/me", headers=headers).json()["id"]
    with SessionLocal() as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert db.scalar(select(func.count()).select_from(Goal).where(Goal.user_id == user_id)) == 1
        assert db.scalar(select(func.count()).select_from(PlanDecision).where(PlanDecision.user_id == user_id)) > 0
    assert client.delete("/api/me?confirm=DELETE", headers=headers).status_code == 204
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Goal).where(Goal.user_id == user_id)) == 0
        assert db.scalar(select(func.count()).select_from(PlanDecision).where(PlanDecision.user_id == user_id)) == 0


def test_every_new_sqlite_connection_enforces_foreign_keys():
    """A fresh engine, so no pooled connection that migrations already touched can make this pass."""
    import os

    from sqlalchemy import text

    from app.db import _make_engine

    engine = _make_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
    finally:
        engine.dispose()


def test_expired_demo_accounts_are_removed(client):
    from datetime import UTC, datetime

    from app.db import SessionLocal
    from app.models import User
    from app.services.demo_service import DEMO_TTL, remove_expired_demo_users

    with SessionLocal() as db:
        old = User(email="old-demo@demo.local", password_hash="x", name="Demo", is_demo=True)
        fresh = User(email="fresh-demo@demo.local", password_hash="x", name="Demo", is_demo=True)
        old.created_at = datetime.now(UTC) - DEMO_TTL - timedelta(minutes=1)
        db.add_all([old, fresh])
        db.commit()
        remove_expired_demo_users(db)
        emails = set(db.scalars(select(User.email).where(User.email.like("%-demo@demo.local"))))
    assert emails == {"fresh-demo@demo.local"}


def test_expired_demo_cleanup_takes_the_accounts_data_and_spares_real_accounts(client, auth):
    from datetime import UTC, datetime

    from sqlalchemy import func, update

    from app.db import SessionLocal
    from app.models import Goal, LogEntry, User, WorkoutSet
    from app.services.demo_service import DEMO_TTL, remove_expired_demo_users

    token = client.post("/api/auth/demo").json()["access_token"]
    demo_id = client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()["id"]
    real_id = client.get("/api/me", headers=auth).json()["id"]
    old = datetime.now(UTC) - DEMO_TTL - timedelta(minutes=1)
    with SessionLocal() as db:
        db.execute(update(User).where(User.id.in_([demo_id, real_id])).values(created_at=old))
        db.commit()
        assert db.scalar(select(func.count()).select_from(LogEntry).where(LogEntry.user_id == demo_id)) > 0
        remove_expired_demo_users(db)
        assert db.get(User, demo_id) is None
        assert db.get(User, real_id) is not None
        for model in (LogEntry, WorkoutSet, Goal):
            assert db.scalar(select(func.count()).select_from(model).where(model.user_id == demo_id)) == 0
