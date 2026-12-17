import hashlib
import secrets
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ai import meal_reader
from app.ai.region import gemini_allowed
from app.auth import create_access_token, hash_password, revoke_sessions, verify_password
from app.config import get_settings
from app.db import get_db
from app.mailer import send_email
from app.models import PasswordReset, User
from app.ratelimit import rate_limit
from app.routers.dates import client_today
from app.schemas import AuthFeaturesOut, ForgotPasswordIn, LoginIn, RegisterIn, ResetPasswordIn, TokenOut
from app.services.demo_service import create_demo_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Per client IP. Demo accounts are the most expensive (8 weeks of generated history), so the tightest.
register_limit = rate_limit("register", capacity=5, per_seconds=60)
login_limit = rate_limit("login", capacity=10, per_seconds=60)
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


@router.post("/demo", response_model=TokenOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(demo_limit)])
def demo(today: date = Depends(client_today), db: Session = Depends(get_db)):
    """A throwaway account pre-filled with 8 weeks of simulated logs, so visitors can see the coach work."""
    user = create_demo_user(db, today)
    return TokenOut(access_token=create_access_token(user.id))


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
    user.password_hash = hash_password(body.new_password)
    token = revoke_sessions(user)
    db.commit()
    return TokenOut(access_token=token)
