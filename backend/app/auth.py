"""Password hashing, JWT access tokens, the signed-in session dependency, and the checks around a session.

A token is an HS256 JWT with five claims, all required on decode:

* ``sub``: the user id. ``iat`` and ``exp``: when this token was issued and when it stops working.
* ``sid``: the sign-in session, a random id made at sign-in and kept when the token is renewed. Signing out
  (``POST /api/auth/logout``) stores it in ``revoked_tokens``, which ends that token and every renewal of it.
* ``auth_time``: when the person last proved who they are (password, Google, a reset link, a new account). A
  renewal keeps it. It decides whether the session is recent enough for a dangerous action
  (``require_recent_sign_in``), how long the session can be renewed (``session_max_minutes``), and whether
  "sign out everywhere" or a password change ended the session (``users.sessions_valid_from``).

Tokens made before sessions existed have no ``sid`` and are refused: everyone signs in once after this change,
so every token the server accepts can be ended on its own (docs/TOKEN_STORAGE.md, H2).
"""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import events
from app.config import get_settings
from app.db import get_db
from app.models import RevokedToken, User

ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)
CLAIMS = ("sub", "iat", "exp", "sid", "auth_time")

# How recent a sign-in must be to delete the account, set a first password on a Google-only account, or sign out
# every device. Ten minutes covers signing in again, opening Me and typing DELETE or a new password, even when the
# free server needs a minute to wake. A token copied off a device (script on the page, a shared computer) is fresh
# only in the first 10 minutes of a session that lasts up to 7 days, so a thief almost always gets a stale one,
# and none of those actions renews freshness: only proving who you are again does.
FRESH_SIGN_IN = timedelta(minutes=10)
# The 403 detail's code when a session is too old for the action; the app then asks the person to sign in again.
REAUTH_REQUIRED = "reauth_required"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:  # Google-only account
        return False
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


@dataclass(frozen=True)
class SignedIn:
    """The user behind a valid token, and that token's session claims (times are Unix seconds)."""

    user: User
    sid: str
    issued_at: int
    auth_time: int
    expires_at: int


def _now() -> int:
    return int(datetime.now(UTC).timestamp())


def create_access_token(user_id: int, renewing: SignedIn | None = None) -> str:
    """A token for a new sign-in, or with ``renewing`` a later token for the same session (same ``sid`` and
    ``auth_time``). Either way it never outlives ``session_max_minutes`` after the sign-in."""
    settings = get_settings()
    now = _now()
    sid = renewing.sid if renewing else secrets.token_hex(16)
    auth_time = renewing.auth_time if renewing else now
    exp = min(now + settings.access_token_minutes * 60, auth_time + settings.session_max_minutes * 60)
    payload = {"sub": str(user_id), "iat": now, "exp": exp, "sid": sid, "auth_time": auth_time}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def _unauthorized(detail: str = "Not signed in") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def current_session(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> SignedIn:
    """Check the bearer token and return its user and session. ``get_current_user`` wraps this; FastAPI runs it
    once per request even when a route asks for both.

    One query per request, the same as before sessions could be revoked: the revocation check is an EXISTS on the
    primary key of ``revoked_tokens`` inside the query that loads the user."""
    if creds is None:
        raise _unauthorized()
    settings = get_settings()
    try:
        payload = jwt.decode(
            creds.credentials, settings.jwt_secret, algorithms=[ALGORITHM], options={"require": list(CLAIMS)}
        )
        user_id, issued_at, expires_at = int(payload["sub"]), int(payload["iat"]), int(payload["exp"])
        sid, auth_time = payload["sid"], int(payload["auth_time"])
        if not isinstance(sid, str) or not sid:
            raise ValueError("bad sid")
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        raise _unauthorized("Session expired, please sign in again") from None
    # The absolute cap also applies to tokens issued while the setting was longer.
    if _now() - auth_time > settings.session_max_minutes * 60:
        raise _unauthorized("Session expired, please sign in again")
    revoked = select(RevokedToken.sid).where(RevokedToken.sid == sid).exists()
    row = db.execute(select(User, revoked).where(User.id == user_id)).one_or_none()
    if row is None:
        raise _unauthorized()
    user, is_revoked = row
    # A session older than this account belongs to an earlier, deleted account that had the same id (SQLite reuses
    # the highest id after a delete), so it must not open this one.
    if auth_time < int(_as_utc(user.created_at).timestamp()):
        raise _unauthorized()
    # Compared with the sign-in time, not the issue time, so a token renewed after "sign out everywhere" (or in the
    # same second) still belongs to a session that was ended.
    if user.sessions_valid_from is not None and auth_time < int(_as_utc(user.sessions_valid_from).timestamp()):
        raise _unauthorized("You were signed out, please sign in again")
    if is_revoked:
        raise _unauthorized("You signed out of this session, please sign in again")
    # The request log line says whether the account is a demo (app/main.py); it never names the user.
    request.state.is_demo = user.is_demo
    # The return events need one write a day per person, not one per request: only a new day goes further.
    today = events.today()
    if user.last_seen_on != today and not user.is_demo:
        events.note_visit(db, user, today)
    return SignedIn(user=user, sid=sid, issued_at=issued_at, auth_time=auth_time, expires_at=expires_at)


def get_current_user(session: SignedIn = Depends(current_session)) -> User:
    """Every user-data endpoint depends on this: the user id always comes from the token, never the URL."""
    return session.user


def signed_in_recently(session: SignedIn) -> bool:
    return _now() - session.auth_time <= FRESH_SIGN_IN.total_seconds()


def require_recent_sign_in(session: SignedIn) -> None:
    """A 403 (not a 401: the session itself is fine) unless the person signed in within ``FRESH_SIGN_IN``."""
    if not signed_in_recently(session):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            {"code": REAUTH_REQUIRED, "message": "For your safety, sign in again to do this."},
        )


def revoke_sessions(user: User) -> str:
    """End every session so far and return a token for a new session on the device that asked.

    Token times are whole seconds, so the cut-off is the current second rounded down: the new session (signed in
    in the same second) stays valid, and so would another sign-in in that same second, which is accepted.
    """
    now = datetime.now(UTC).replace(microsecond=0)
    user.sessions_valid_from = now
    return create_access_token(user.id)


def revoke_session(db: Session, session: SignedIn) -> None:
    """End one session (sign out on one device). Kept until no token of the session could still be accepted."""
    expires = datetime.fromtimestamp(session.auth_time + get_settings().session_max_minutes * 60, UTC)
    db.add(RevokedToken(sid=session.sid, expires_at=expires))
    try:
        db.commit()
    except IntegrityError:  # signed out twice at once: the first one already did it
        db.rollback()


def remove_expired_revoked_tokens(db: Session) -> int:
    """For the nightly cleanup job; the caller commits."""
    return db.execute(delete(RevokedToken).where(RevokedToken.expires_at < datetime.now(UTC))).rowcount


def _as_utc(moment: datetime) -> datetime:
    """SQLite drops the timezone on read; every stored time is UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
