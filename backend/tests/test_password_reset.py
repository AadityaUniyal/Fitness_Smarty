"""Password reset by email: one-time, short-lived, hashed links that reveal nothing about who has an account."""

import re
import time
from datetime import UTC, datetime, timedelta

import pytest

import app.routers.auth as auth_router
from app.config import get_settings
from app.db import SessionLocal
from app.models import PasswordReset


@pytest.fixture
def outbox(monkeypatch):
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(auth_router, "send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def _token(body: str) -> str:
    return re.search(r"/reset-password#token=([\w-]+)", body).group(1)


def _register(client, email):
    r = client.post("/api/auth/register", json={"email": email, "password": "old password", "name": "Ravi"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_features_say_reset_is_available_locally(client):
    assert client.get("/api/auth/features").json() == {"password_reset": True}


def test_reset_flow_changes_password_and_signs_out_other_devices(client, outbox):
    old = _register(client, "reset-flow@example.com")
    time.sleep(1.1)  # token times are whole seconds; the reset happens a second after that sign-in
    r = client.post("/api/auth/forgot", json={"email": "Reset-Flow@example.com"})
    assert r.status_code == 202
    assert len(outbox) == 1 and outbox[0][0] == "reset-flow@example.com"
    token = _token(outbox[0][2])
    with SessionLocal() as db:  # only the hash is stored
        assert db.query(PasswordReset).filter(PasswordReset.token_hash == token).count() == 0

    r = client.post("/api/auth/reset", json={"token": token, "new_password": "new password 1"})
    assert r.status_code == 200, r.text
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/me", headers=fresh).status_code == 200
    assert client.get("/api/me", headers=old).status_code == 401  # other devices signed out
    login = lambda pw: client.post("/api/auth/login", json={"email": "reset-flow@example.com", "password": pw})  # noqa: E731
    assert login("new password 1").status_code == 200
    assert login("old password").status_code == 401
    again = client.post("/api/auth/reset", json={"token": token, "new_password": "another one 2"})
    assert again.status_code == 400  # single use


def test_unknown_email_gets_the_same_answer_and_no_mail(client, outbox):
    known = _register(client, "known@example.com")
    assert known
    a = client.post("/api/auth/forgot", json={"email": "nobody-here@example.com"})
    b = client.post("/api/auth/forgot", json={"email": "known@example.com"})
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    assert [to for to, _, _ in outbox] == ["known@example.com"]


def test_only_the_newest_link_works_and_links_expire(client, outbox):
    _register(client, "two-links@example.com")
    client.post("/api/auth/forgot", json={"email": "two-links@example.com"})
    client.post("/api/auth/forgot", json={"email": "two-links@example.com"})
    first, second = _token(outbox[0][2]), _token(outbox[1][2])
    assert client.post("/api/auth/reset", json={"token": first, "new_password": "whatever 123"}).status_code == 400
    with SessionLocal() as db:
        for row in db.query(PasswordReset).all():
            row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert client.post("/api/auth/reset", json={"token": second, "new_password": "whatever 123"}).status_code == 400


def test_at_most_three_emails_an_hour_per_account(client, outbox):
    _register(client, "flood@example.com")
    for _ in range(5):
        assert client.post("/api/auth/forgot", json={"email": "flood@example.com"}).status_code == 202
    assert len(outbox) == 3


def test_bad_tokens_and_short_passwords_are_refused(client):
    assert client.post("/api/auth/reset", json={"token": "x" * 43, "new_password": "long enough"}).status_code == 400
    assert client.post("/api/auth/reset", json={"token": "x" * 43, "new_password": "short"}).status_code == 422


def test_deployed_server_without_smtp_turns_reset_off(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "smtp_host", "")
    assert client.get("/api/auth/features").json() == {"password_reset": False}
    assert client.post("/api/auth/forgot", json={"email": "a@example.com"}).status_code == 503
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "mail_from", "Smarty <no-reply@example.com>")
    assert client.get("/api/auth/features").json() == {"password_reset": True}


def test_deleting_the_account_deletes_its_reset_links(client, outbox):
    headers = _register(client, "delete-me@example.com")
    user_id = client.get("/api/me", headers=headers).json()["id"]
    client.post("/api/auth/forgot", json={"email": "delete-me@example.com"})
    with SessionLocal() as db:
        assert db.query(PasswordReset).filter_by(user_id=user_id).count() == 1
    assert client.delete("/api/me?confirm=DELETE", headers=headers).status_code == 204
    with SessionLocal() as db:
        assert db.query(PasswordReset).filter_by(user_id=user_id).count() == 0
