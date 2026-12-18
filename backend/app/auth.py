"""Password hashing, JWT access tokens and the current-user dependency."""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app import events
from app.config import get_settings
from app.db import get_db
from app.models import User

ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:  # Google-only account
        return False
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_access_token(user_id: int) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def _unauthorized(detail: str = "Not signed in") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Every user-data endpoint depends on this: the user id always comes from the token, never the URL."""
    if creds is None:
        raise _unauthorized()
    try:
        payload = jwt.decode(
            creds.credentials,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        user_id, issued_at = int(payload["sub"]), int(payload["iat"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        raise _unauthorized("Session expired, please sign in again") from None
    user = db.get(User, user_id)
    # A token issued before this account existed belongs to an earlier, deleted account that had the same id
    # (SQLite reuses the highest id after a delete), so it must not open this one.
    if user is None or issued_at < int(_as_utc(user.created_at).timestamp()):
        raise _unauthorized()
    if user.sessions_valid_from is not None and issued_at < int(_as_utc(user.sessions_valid_from).timestamp()):
        raise _unauthorized("You were signed out, please sign in again")
    # The return events need one write a day per person, not one per request: only a new day goes further.
    today = events.today()
    if user.last_seen_on != today and not user.is_demo:
        events.note_visit(db, user, today)
    return user


def revoke_sessions(user: User) -> str:
    """Refuse every token issued so far and return a fresh one for the device that asked.

    Token times are whole seconds, so the cut-off is the current second rounded down: the new token (issued in
    the same second) stays valid, and so would another token issued in that same second, which is accepted.
    """
    now = datetime.now(UTC).replace(microsecond=0)
    user.sessions_valid_from = now
    return create_access_token(user.id)


def _as_utc(moment: datetime) -> datetime:
    """SQLite drops the timezone on read; every stored time is UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
