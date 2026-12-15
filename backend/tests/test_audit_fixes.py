"""Regression tests for bugs found in the December 2026 audit."""

from datetime import UTC, date, datetime, timedelta

import jwt
import pytest

from app.auth import ALGORITHM
from app.config import DEV_SECRET, Settings, get_settings
from tests.conftest import _register


def _token(sub: str, issued: datetime, **extra) -> dict[str, str]:
    payload = {"sub": sub, "iat": issued, "exp": issued + timedelta(days=1), **extra}
    return {"Authorization": f"Bearer {jwt.encode(payload, get_settings().jwt_secret, algorithm=ALGORITHM)}"}


def test_token_issued_before_the_account_existed_is_refused(client):
    """SQLite reuses a deleted user's id; an old token for that id must not open the new account."""
    headers = _register(client, "reused-id@example.com")
    user_id = str(client.get("/api/me", headers=headers).json()["id"])
    older = _token(user_id, datetime.now(UTC) - timedelta(hours=1))
    assert client.get("/api/me", headers=older).status_code == 401
    assert client.get("/api/me", headers=headers).status_code == 200


def test_token_without_issue_time_is_refused(client):
    headers = _register(client, "no-iat@example.com")
    user_id = client.get("/api/me", headers=headers).json()["id"]
    exp = datetime.now(UTC) + timedelta(days=1)
    token = jwt.encode({"sub": str(user_id), "exp": exp}, get_settings().jwt_secret, algorithm=ALGORITHM)
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.mark.parametrize("password", ["a" * 73, "💪" * 20])  # 73 bytes; 20 characters but 80 bytes
def test_password_longer_than_bcrypt_reads_is_a_validation_error(client, password):
    r = client.post("/api/auth/register", json={"email": "long@example.com", "password": password, "name": "A"})
    assert r.status_code == 422  # was a 500 from bcrypt


def test_password_of_exactly_72_bytes_is_accepted(client):
    r = client.post("/api/auth/register", json={"email": "max@example.com", "password": "a" * 72, "name": "A"})
    assert r.status_code == 201


def test_editing_grams_and_back_restores_nutrients(client, onboarded):
    today = date.today().isoformat()
    [parsed] = client.post("/api/foods/parse", headers=onboarded, json={"text": "1 glass doodh"}).json()["items"]
    item = {"food_code": parsed["food"]["code"], "grams": 2000}
    [entry] = client.post(
        "/api/log", headers=onboarded, json={"eaten_on": today, "meal": "snack", "items": [item]}
    ).json()
    tiny = client.patch(f"/api/log/{entry['id']}", headers=onboarded, json={"grams": 0.01}).json()
    back = client.patch(f"/api/log/{entry['id']}", headers=onboarded, json={"grams": 2000}).json()
    assert tiny["kcal"] < 1
    assert back["kcal"] == entry["kcal"] > 0  # stayed at 0 before: rounded values were rescaled


def test_editing_a_custom_food_round_trips(client, onboarded):
    today = date.today().isoformat()
    item = {"custom_name": "Home laddoo", "custom_kcal": 180, "custom_protein_g": 3, "grams": 40}
    [entry] = client.post(
        "/api/log", headers=onboarded, json={"eaten_on": today, "meal": "snack", "items": [item]}
    ).json()
    client.patch(f"/api/log/{entry['id']}", headers=onboarded, json={"grams": 0.01})
    back = client.patch(f"/api/log/{entry['id']}", headers=onboarded, json={"grams": 40}).json()
    assert (back["kcal"], back["protein_g"]) == (180, 3)


def test_dev_secret_is_refused_on_a_real_database_even_without_environment():
    url = "postgresql://u:p@db.example/smarty"
    settings = Settings(database_url=url, environment="development", jwt_secret=DEV_SECRET)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        settings.check_production_safety()


def test_local_sqlite_keeps_the_dev_defaults():
    settings = Settings(database_url="sqlite:///local.db", environment="development", jwt_secret=DEV_SECRET)
    settings.check_production_safety()
