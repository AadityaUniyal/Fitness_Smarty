import hashlib
import secrets
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ai import meal_reader
from app.ai.region import gemini_allowed
from app.auth import (
    SignedIn,
    create_access_token,
    current_session,
    hash_password,
    revoke_session,
    revoke_sessions,
    verify_password,
)
from app.config import get_settings
from app.db import get_db
from app.google_auth import InvalidGoogleToken, verify_google_token
from app.mailer import send_email
from app.models import PasswordReset, User
from app.ratelimit import rate_limit
from app.routers.dates import client_today
from app.schemas import (
    AuthFeaturesOut,
    ForgotPasswordIn,
    GoogleSignInIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
)
from app.services.demo_service import create_demo_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Per client IP. Demo accounts are the most expensive (8 weeks of generated history), so the tightest.
register_limit = rate_limit("register", capacity=5, per_seconds=60)
login_limit = rate_limit("login", capacity=10, per_seconds=60)
google_limit = rate_limit("google", capacity=10, per_seconds=60)
demo_limit = rate_limit("demo", capacity=3, per_seconds=60)
forgot_limit = rate_limit("forgot", capacity=3, per_seconds=300)
reset_limit = rate_limit("reset", capacity=10, per_seconds=300)

RESET_MINUTES = 30
RESETS_PER_HOUR = 3  # per account, so nobody can flood someone's inbox from many addresses


@router.post(
    "/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(register_limit)]
)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, password_hash=hash_password(body.password), name=body.name.strip())
    db.add(user)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/login", response_model=TokenOut, dependencies=[Depends(login_limit)])
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or user.is_demo or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/google", response_model=TokenOut, dependencies=[Depends(google_limit)])
def google_sign_in(body: GoogleSignInIn, response: Response, db: Session = Depends(get_db)):
    """Sign in, or sign up, with a Google ID token.

    Linking by email is where account takeover hides. Smarty never checked the email on a password sign-up, so
    anyone could have registered someone else's address first. When Google proves the address and the account was
    never verified, the password is removed and every session signed out, so a squatter loses access; the real
    owner keeps everything else and can set a password again from Me. Demo accounts never link.
    """
    client_id = get_settings().google_client_id
    if not client_id:
        raise HTTPException(404, "Google sign-in isn't set up")
    try:
        who = verify_google_token(body.credential, client_id)
    except InvalidGoogleToken:
        raise HTTPException(401, "Google sign-in failed. Please try again.") from None
    if not who.email_verified:
        raise HTTPException(401, "Your Google account's email isn't verified")
    now = datetime.now(UTC)
    email = who.email.lower()

    user = db.scalar(select(User).where(User.google_sub == who.sub))
    if user is not None:
        return TokenOut(access_token=create_access_token(user.id))

    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, password_hash=None, name=who.name or "Friend", google_sub=who.sub)
        user.email_verified_at = now
        db.add(user)
        db.commit()
        response.status_code = status.HTTP_201_CREATED
        return TokenOut(access_token=create_access_token(user.id))
    if user.is_demo:
        raise HTTPException(409, "This email belongs to a demo account")
    if user.google_sub is not None:  # linked to a different Google account
        raise HTTPException(409, "This email is linked to another Google account")
    user.google_sub = who.sub
    token = create_access_token(user.id)
    if user.email_verified_at is None:
        user.password_hash = None
        user.email_verified_at = now
        token = revoke_sessions(user)
    db.commit()
    return TokenOut(access_token=token)


@router.post("/demo", response_model=TokenOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(demo_limit)])
def demo(today: date = Depends(client_today), db: Session = Depends(get_db)):
    """A throwaway account pre-filled with 8 weeks of simulated logs, so visitors can see the coach work."""
    user = create_demo_user(db, today)
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(session: SignedIn = Depends(current_session), db: Session = Depends(get_db)):
    """Sign out on this device: the server refuses this session's tokens from now on, not just the app forgetting
    its copy. Other devices stay signed in. Asking again with the same token is a 401, which the app ignores."""
    revoke_session(db, session)


@router.post("/renew", response_model=TokenOut)
def renew(session: SignedIn = Depends(current_session)):
    """A new token for the same session, so a person who uses the app every few days stays signed in. It keeps the
    session id and sign-in time, so it can't outlive ``session_max_minutes`` after the sign-in, doesn't count as
    a recent sign-in, and still ends with a sign-out, "sign out everywhere" or a password change. The old token
    keeps working until it expires, so two tabs renewing at once never sign each other out."""
    return TokenOut(access_token=create_access_token(session.user.id, renewing=session))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _as_utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)  # SQLite drops the timezone on read


@router.get("/features", response_model=AuthFeaturesOut)
def features(request: Request):
    """What the app can offer: password reset needs an email server; meal photos need a Gemini key and a region
    where Gemini's free tier may be used."""
    return AuthFeaturesOut(
        password_reset=get_settings().password_reset_enabled,
        meal_photo=meal_reader.photo_configured(gemini_allowed(request)),
        google_client_id=get_settings().google_client_id or None,
    )


@router.post("/forgot", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(forgot_limit)])
def forgot_password(body: ForgotPasswordIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Email a one-time reset link. The answer is the same whether or not the address has an account, and the
    email goes out after the response, so neither the reply nor its timing tells anyone who has signed up."""
    settings = get_settings()
    if not settings.password_reset_enabled:
        raise HTTPException(503, "Password reset isn't available yet. Please contact the developer.")
    reply = {"detail": "If that email has an account, a reset link is on its way. It works for 30 minutes."}
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or user.is_demo:
        return reply
    now = datetime.now(UTC)
    recent = db.scalar(
        select(func.count())
        .select_from(PasswordReset)
        .where(PasswordReset.user_id == user.id, PasswordReset.created_at >= now - timedelta(hours=1))
    )
    if recent >= RESETS_PER_HOUR:
        return reply
    # Only the newest link works.
    db.execute(
        update(PasswordReset)
        .where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))
        .values(used_at=now)
    )
    token = secrets.token_urlsafe(32)
    expires = now + timedelta(minutes=RESET_MINUTES)
    db.add(PasswordReset(user_id=user.id, token_hash=_hash_token(token), expires_at=expires))
    db.commit()
    # The token goes in the URL fragment, which browsers never send to a server or in a Referer header.
    link = f"{settings.public_app_url.rstrip('/')}/reset-password#token={token}"
    text = (
        f"Hi {user.name},\n\nSomeone asked to reset the password for your Smarty account. If it was you, open this "
        f"link within {RESET_MINUTES} minutes to choose a new password:\n\n{link}\n\nIf it wasn't you, ignore this "
        "email: your password stays the same.\n\nSmarty"
    )
    background.add_task(send_email, user.email, "Reset your Smarty password", text)
    return reply


@router.post("/reset", response_model=TokenOut, dependencies=[Depends(reset_limit)])
def reset_password(body: ResetPasswordIn, db: Session = Depends(get_db)):
    """Set a new password from a reset link. Signs out every device, then signs this one in."""
    row = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == _hash_token(body.token)))
    now = datetime.now(UTC)
    if row is None or row.used_at is not None or _as_utc(row.expires_at) < now:
        raise HTTPException(400, "This reset link is invalid or has expired. Ask for a new one.")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(400, "This reset link is invalid or has expired. Ask for a new one.")
    row.used_at = now
    user.email_verified_at = user.email_verified_at or now  # the link proved the address
    user.password_hash = hash_password(body.new_password)
    token = revoke_sessions(user)
    db.commit()
    return TokenOut(access_token=token)
