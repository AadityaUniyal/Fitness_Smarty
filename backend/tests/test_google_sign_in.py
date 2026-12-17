"""Sign in with Google: new accounts, returning users, and linking by email without account takeover."""

import time

import pytest

import app.routers.auth as auth_router
from app.config import get_settings
from app.google_auth import GoogleIdentity, InvalidGoogleToken

CLIENT_ID = "test-client.apps.googleusercontent.com"
TOKEN = "header.payload.signature-long-enough"


@pytest.fixture
def google(monkeypatch):
    """Stand-in for Google: maps a credential string to an identity, so no network call is made."""
    identities: dict[str, GoogleIdentity] = {}

    def verify(credential, client_id):
        assert client_id == CLIENT_ID
        if credential not in identities:
            raise InvalidGoogleToken("bad")
        return identities[credential]

    monkeypatch.setattr(get_settings(), "google_client_id", CLIENT_ID)
    monkeypatch.setattr(auth_router, "verify_google_token", verify)
    return identities


def _who(sub, email, verified=True, name="Meera"):
    return GoogleIdentity(sub=sub, email=email, email_verified=verified, name=name)


def _bearer(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_hidden_without_client_id(client):
    assert client.get("/api/auth/features").json()["google_client_id"] is None
    assert client.post("/api/auth/google", json={"credential": TOKEN}).status_code == 404


def test_features_share_client_id(client, google):
    assert client.get("/api/auth/features").json()["google_client_id"] == CLIENT_ID


def test_new_user_is_created_without_password(client, google):
    google[TOKEN] = _who("g-new", "New.Person@gmail.com")
    r = client.post("/api/auth/google", json={"credential": TOKEN})
    assert r.status_code == 201
    me = client.get("/api/me", headers=_bearer(r)).json()
    assert me["email"] == "new.person@gmail.com" and me["has_password"] is False and me["onboarded"] is False
    # Same Google account again signs in to the same user.
    again = client.post("/api/auth/google", json={"credential": TOKEN})
    assert again.status_code == 200
    assert client.get("/api/me", headers=_bearer(again)).json()["id"] == me["id"]
    # No password means password sign-in can never open it.
    login = client.post("/api/auth/login", json={"email": "new.person@gmail.com", "password": ""})
    assert login.status_code in (401, 422)


def test_bad_or_unverified_token_is_refused(client, google):
    assert client.post("/api/auth/google", json={"credential": "x" * 30}).status_code == 401
    google[TOKEN] = _who("g-unverified", "unverified@gmail.com", verified=False)
    assert client.post("/api/auth/google", json={"credential": TOKEN}).status_code == 401


def test_linking_unverified_account_removes_password_and_sessions(client, google):
    squatter = client.post(
        "/api/auth/register", json={"email": "victim@gmail.com", "password": "squatter pass", "name": "X"}
    )
    old = _bearer(squatter)
    time.sleep(1.1)  # token times are whole seconds
    google[TOKEN] = _who("g-victim", "victim@gmail.com")
    r = client.post("/api/auth/google", json={"credential": TOKEN})
    assert r.status_code == 200
    assert client.get("/api/me", headers=old).status_code == 401  # squatter's session is gone
    assert (
        client.post("/api/auth/login", json={"email": "victim@gmail.com", "password": "squatter pass"}).status_code
        == 401
    )
    me = client.get("/api/me", headers=_bearer(r)).json()
    assert me["has_password"] is False
    # The owner can set a password without knowing the squatter's.
    set_pw = client.put("/api/me/password", headers=_bearer(r), json={"new_password": "owner password"})
    assert set_pw.status_code == 200
    assert (
        client.post("/api/auth/login", json={"email": "victim@gmail.com", "password": "owner password"}).status_code
        == 200
    )


def test_verified_account_keeps_password_when_linked(client, google):
    from app.db import SessionLocal
    from app.models import User

    r = client.post(
        "/api/auth/register", json={"email": "verified@gmail.com", "password": "keep this one", "name": "V"}
    )
    old = _bearer(r)
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="verified@gmail.com").one()
        from datetime import UTC, datetime

        user.email_verified_at = datetime.now(UTC)
        db.commit()
    google[TOKEN] = _who("g-verified", "verified@gmail.com")
    assert client.post("/api/auth/google", json={"credential": TOKEN}).status_code == 200
    assert client.get("/api/me", headers=old).status_code == 200
    assert (
        client.post("/api/auth/login", json={"email": "verified@gmail.com", "password": "keep this one"}).status_code
        == 200
    )


def test_email_linked_to_other_google_account_conflicts(client, google):
    google["a" * 30] = _who("g-one", "shared@gmail.com")
    google["b" * 30] = _who("g-two", "shared@gmail.com")
    assert client.post("/api/auth/google", json={"credential": "a" * 30}).status_code == 201
    assert client.post("/api/auth/google", json={"credential": "b" * 30}).status_code == 409


def test_password_change_still_needs_current_password_when_one_exists(client, auth):
    r = client.put("/api/me/password", headers=auth, json={"new_password": "brand new pass"})
    assert r.status_code == 403
