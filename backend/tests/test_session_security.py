"""What a copied sign-in token can no longer do (docs/TOKEN_STORAGE.md, H1 to H3).

H1: deleting the account, setting a first password on a Google-only account and "sign out everywhere" need a recent
sign-in. H2: signing out ends the session on the server. H3: tokens last 3 days, are renewed while in use, and a
session never lasts more than 7 days after the sign-in. Also the demo flag in request logs and SQL parameters kept
out of database errors.
"""

import logging
import secrets
from datetime import UTC, date, datetime, timedelta

import jwt
import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError

import app.main as main
import app.routers.jobs as jobs
from app import auth
from app.config import get_settings
from app.db import SessionLocal, engine
from app.models import RevokedToken, User
from tests.conftest import _register

PASSWORD = "correct horse"
DAY = 24 * 60 * 60


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _claims(headers: dict[str, str]) -> dict:
    token = headers["Authorization"].removeprefix("Bearer ")
    return jwt.decode(token, get_settings().jwt_secret, algorithms=[auth.ALGORITHM])


def _account(client, email: str, *, password: bool = True) -> int:
    """An account made a month ago (so its sessions can have signed in days ago), optionally Google-only."""
    _register(client, email)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        user.created_at = datetime.now(UTC) - timedelta(days=30)
        if not password:
            user.password_hash, user.google_sub = None, f"g-{email}"
        db.commit()
        return user.id


def _token(user_id: int, *, signed_in_ago: int = 0, **claims) -> dict[str, str]:
    """A token as the server makes them, for a sign-in ``signed_in_ago`` seconds ago; ``claims`` override or, set
    to None, drop a claim."""
    now = int(datetime.now(UTC).timestamp())
    auth_time = now - signed_in_ago
    payload = {"sub": str(user_id), "iat": now, "exp": now + DAY, "sid": secrets.token_hex(16), "auth_time": auth_time}
    payload.update(claims)
    payload = {k: v for k, v in payload.items() if v is not None}
    return _headers(jwt.encode(payload, get_settings().jwt_secret, algorithm=auth.ALGORITHM))


STALE = 11 * 60  # just past the 10-minute window
FRESH = 60


def _assert_reauth(r):
    assert r.status_code == 403, r.text
    detail = r.json()["detail"]
    assert detail["code"] == auth.REAUTH_REQUIRED == "reauth_required"
    assert "sign in again" in detail["message"]


# ── H1: a recent sign-in for dangerous actions ───────────────────────────────


def test_the_fresh_sign_in_window_is_ten_minutes(client):
    user_id = _account(client, "h1-window@example.com")
    _assert_reauth(client.post("/api/me/sessions/revoke", headers=_token(user_id, signed_in_ago=10 * 60 + 30)))
    assert client.post("/api/me/sessions/revoke", headers=_token(user_id, signed_in_ago=9 * 60 + 30)).status_code == 200


def test_a_stale_session_cannot_sign_out_everywhere_or_get_a_new_token(client):
    user_id = _account(client, "h1-revoke@example.com")
    stale, owner = _token(user_id, signed_in_ago=STALE), _token(user_id, signed_in_ago=2 * DAY)
    _assert_reauth(client.post("/api/me/sessions/revoke", headers=stale))
    # Nothing changed: the owner's other device is still signed in, and so is the stale one.
    assert client.get("/api/me", headers=owner).status_code == 200
    assert client.get("/api/me", headers=stale).status_code == 200

    r = client.post("/api/me/sessions/revoke", headers=_token(user_id, signed_in_ago=FRESH))
    assert r.status_code == 200, r.text
    assert client.get("/api/me", headers=_headers(r.json()["access_token"])).status_code == 200
    assert client.get("/api/me", headers=stale).status_code == 401
    assert client.get("/api/me", headers=owner).status_code == 401


def test_a_stale_session_cannot_set_a_first_password_on_a_google_only_account(client):
    email = "h1-google-only@example.com"
    user_id = _account(client, email, password=False)
    body = {"new_password": "thief password"}
    _assert_reauth(client.put("/api/me/password", headers=_token(user_id, signed_in_ago=STALE), json=body))
    assert client.post("/api/auth/login", json={"email": email, "password": "thief password"}).status_code == 401
    assert client.get("/api/me", headers=_token(user_id)).json()["has_password"] is False

    # Signed in with Google a minute ago: setting a password works, as before.
    r = client.put("/api/me/password", headers=_token(user_id, signed_in_ago=FRESH), json={"new_password": "mine 1234"})
    assert r.status_code == 200, r.text
    assert client.post("/api/auth/login", json={"email": email, "password": "mine 1234"}).status_code == 200


def test_changing_an_existing_password_needs_the_current_one_not_a_recent_sign_in(client):
    email = "h1-has-password@example.com"
    user_id = _account(client, email)
    stale = _token(user_id, signed_in_ago=STALE)
    wrong = client.put("/api/me/password", headers=stale, json={"current_password": "nope", "new_password": "x" * 9})
    assert wrong.status_code == 403 and wrong.json()["detail"] == "Your current password is wrong"
    body = {"current_password": PASSWORD, "new_password": "battery staple"}
    r = client.put("/api/me/password", headers=stale, json=body)
    assert r.status_code == 200, r.text
    # The new token is a new sign-in: the password just proved who is asking.
    assert client.post("/api/me/sessions/revoke", headers=_headers(r.json()["access_token"])).status_code == 200


def test_a_stale_session_cannot_delete_the_account(client):
    user_id = _account(client, "h1-delete@example.com")
    _assert_reauth(client.delete("/api/me?confirm=DELETE", headers=_token(user_id, signed_in_ago=STALE)))
    assert client.get("/api/me", headers=_token(user_id)).status_code == 200  # still there
    # A wrong confirmation is still a 422 first, fresh or not.
    assert client.delete("/api/me?confirm=yes", headers=_token(user_id, signed_in_ago=STALE)).status_code == 422

    assert client.delete("/api/me?confirm=DELETE", headers=_token(user_id, signed_in_ago=FRESH)).status_code == 204
    with SessionLocal() as db:
        assert db.get(User, user_id) is None


def test_demo_accounts_can_still_delete_themselves(client):
    """A demo account can't sign in again, and goes after 24 hours anyway."""
    demo = _headers(client.post("/api/auth/demo").json()["access_token"])
    user_id = client.get("/api/me", headers=demo).json()["id"]
    with SessionLocal() as db:
        db.get(User, user_id).created_at = datetime.now(UTC) - timedelta(hours=2)
        db.commit()
    assert client.delete("/api/me?confirm=DELETE", headers=_token(user_id, signed_in_ago=STALE)).status_code == 204


def test_the_window_counts_from_the_sign_in_not_the_last_renewal(client):
    user_id = _account(client, "h1-renew@example.com")
    renewed = client.post("/api/auth/renew", headers=_token(user_id, signed_in_ago=STALE))
    assert renewed.status_code == 200, renewed.text
    _assert_reauth(client.post("/api/me/sessions/revoke", headers=_headers(renewed.json()["access_token"])))


# ── H2: signing out ends the session on the server ───────────────────────────


def test_logout_ends_this_session_and_no_other(client):
    email = "h2-logout@example.com"
    phone = _register(client, email)
    laptop = _headers(
        client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    )
    assert _claims(phone)["sid"] != _claims(laptop)["sid"]

    assert client.post("/api/auth/logout", headers=phone).status_code == 204
    r = client.get("/api/me", headers=phone)
    assert r.status_code == 401 and "signed out" in r.json()["detail"]
    assert client.get("/api/me", headers=laptop).status_code == 200
    assert client.post("/api/auth/logout", headers=phone).status_code == 401  # already over; the app ignores this
    assert client.post("/api/auth/logout").status_code == 401


def test_logout_also_ends_every_renewal_of_the_session(client):
    first = _register(client, "h2-renewals@example.com")
    renewed = _headers(client.post("/api/auth/renew", headers=first).json()["access_token"])
    assert client.post("/api/auth/logout", headers=renewed).status_code == 204
    assert client.get("/api/me", headers=first).status_code == 401
    assert client.get("/api/me", headers=renewed).status_code == 401
    assert client.post("/api/auth/renew", headers=first).status_code == 401


def test_the_revoked_row_lasts_as_long_as_the_session_could(client):
    headers = _register(client, "h2-row@example.com")
    claims = _claims(headers)
    client.post("/api/auth/logout", headers=headers)
    with SessionLocal() as db:
        row = db.get(RevokedToken, claims["sid"])
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
    assert int(expires.timestamp()) == claims["auth_time"] + get_settings().session_max_minutes * 60


def test_tokens_from_before_sessions_existed_are_refused(client):
    """No sid or no auth_time: made before this change, so it couldn't be signed out on its own. Everyone signs in
    once after the deploy."""
    user_id = _account(client, "h2-old-token@example.com")
    assert client.get("/api/me", headers=_token(user_id)).status_code == 200
    assert client.get("/api/me", headers=_token(user_id, sid=None)).status_code == 401
    assert client.get("/api/me", headers=_token(user_id, auth_time=None)).status_code == 401
    assert client.get("/api/me", headers=_token(user_id, sid="")).status_code == 401


def test_the_revocation_check_adds_no_query(client):
    headers = _register(client, "h2-queries@example.com")
    assert client.get("/api/me", headers=headers).status_code == 200  # the day's first visit writes; later ones don't
    statements: list[str] = []

    def count(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    try:
        assert client.get("/api/me", headers=headers).status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(statements) == 1, statements
    assert "revoked_tokens" in statements[0] and "FROM users" in statements[0]


def test_cleanup_removes_expired_revoked_rows(client, monkeypatch):
    now = datetime.now(UTC)
    with SessionLocal() as db:
        db.add(RevokedToken(sid="e" * 32, expires_at=now - timedelta(minutes=1)))
        db.add(RevokedToken(sid="k" * 32, expires_at=now + timedelta(days=2)))
        db.commit()
    settings = get_settings()
    monkeypatch.setattr(settings, "job_token", "job-secret-for-tests")
    monkeypatch.setattr(jobs, "job_today", lambda: date(2001, 1, 1))  # a period no other test has used
    r = client.post("/api/jobs/cleanup", headers={"X-Job-Token": "job-secret-for-tests"})
    assert r.status_code == 200 and r.json()["status"] == "done", r.text
    with SessionLocal() as db:
        assert db.get(RevokedToken, "e" * 32) is None
        assert db.get(RevokedToken, "k" * 32) is not None


def test_sign_out_everywhere_also_ends_tokens_renewed_after_it(client):
    """Revocation compares the sign-in time, so renewing a session in the same second as (or after) "sign out
    everywhere" doesn't keep it alive."""
    user_id = _account(client, "h2-race@example.com")
    thief = _token(user_id, signed_in_ago=2 * DAY)
    assert client.post("/api/me/sessions/revoke", headers=_token(user_id, signed_in_ago=FRESH)).status_code == 200
    claims = _claims(thief)
    renewed_now = _token(user_id, sid=claims["sid"], auth_time=claims["auth_time"])  # issued this very second
    assert client.get("/api/me", headers=renewed_now).status_code == 401
    assert client.post("/api/auth/renew", headers=thief).status_code == 401


# ── H3: 3-day tokens, renewed while in use, never past 7 days after the sign-in ──


def test_default_lifetimes():
    settings = get_settings()
    assert settings.access_token_minutes == 3 * 24 * 60
    assert settings.session_max_minutes == 7 * 24 * 60


def test_a_new_token_lasts_three_days(client):
    claims = _claims(_register(client, "h3-new@example.com"))
    assert claims["exp"] - claims["iat"] == 3 * DAY
    assert claims["auth_time"] == claims["iat"] and len(claims["sid"]) == 32


def test_renewal_keeps_the_session_and_stops_at_seven_days(client):
    user_id = _account(client, "h3-renew@example.com")
    old = _token(user_id, signed_in_ago=6 * DAY)
    r = client.post("/api/auth/renew", headers=old)
    assert r.status_code == 200, r.text
    before, after = _claims(old), _claims(_headers(r.json()["access_token"]))
    assert (after["sid"], after["auth_time"]) == (before["sid"], before["auth_time"])
    assert after["exp"] == before["auth_time"] + 7 * DAY  # a day left, not three
    assert client.get("/api/me", headers=old).status_code == 200  # the old one runs out on its own

    young = _token(user_id, signed_in_ago=DAY)
    after = _claims(_headers(client.post("/api/auth/renew", headers=young).json()["access_token"]))
    assert after["exp"] - after["iat"] == 3 * DAY


def test_a_session_older_than_seven_days_is_refused_even_with_a_later_expiry(client):
    user_id = _account(client, "h3-cap@example.com")
    over = _token(user_id, signed_in_ago=7 * DAY + 60)  # e.g. issued while the setting was longer
    assert client.get("/api/me", headers=over).status_code == 401
    assert client.post("/api/auth/renew", headers=over).status_code == 401


# ── The demo flag in request logs ────────────────────────────────────────────


@pytest.fixture
def smarty_log(caplog):
    logger = logging.getLogger("smarty")
    logger.addHandler(caplog.handler)
    caplog.handler.setLevel(logging.WARNING)
    yield caplog
    logger.removeHandler(caplog.handler)


def _demo_field(caplog, path: str) -> str | None:
    lines = [
        r.getMessage()
        for r in caplog.records
        if r.getMessage().startswith("event=") and f"path={path}" in r.getMessage()
    ]
    assert len(lines) == 1, lines
    fields = dict(part.split("=", 1) for part in lines[0].split(" "))
    return fields.get("demo")


def test_slow_lines_say_whether_the_account_is_a_demo(client, smarty_log, monkeypatch):
    monkeypatch.setattr(main, "SLOW_REQUEST_MS", -1)  # every request counts as slow
    real = _register(client, "log-demo-flag@example.com")
    demo = _headers(client.post("/api/auth/demo").json()["access_token"])
    smarty_log.clear()
    client.get("/api/me", headers=real)
    assert _demo_field(smarty_log, "/api/me") == "0"
    smarty_log.clear()
    client.get("/api/me", headers=demo)
    assert _demo_field(smarty_log, "/api/me") == "1"
    smarty_log.clear()
    client.get("/api/me")  # refused before anyone is known: no flag
    assert _demo_field(smarty_log, "/api/me") is None


# ── SQL parameters stay out of database errors (and so out of crash logs) ────


def test_database_errors_hide_their_parameters(client):
    email = "hidden-params@example.com"
    _register(client, email)
    assert engine.hide_parameters is True
    with SessionLocal() as db, pytest.raises(IntegrityError) as caught:
        db.add(User(email=email, password_hash="secret-hash-value", name="Copy"))
        db.commit()
    message = str(caught.value)
    assert "INSERT INTO users" in message
    assert email not in message and "secret-hash-value" not in message
    assert "hidden" in message
