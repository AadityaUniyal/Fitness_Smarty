from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import create_access_token, hash_password, verify_password
from app.db import get_db
from app.models import User
from app.ratelimit import rate_limit
from app.routers.dates import client_today
from app.schemas import LoginIn, RegisterIn, TokenOut
from app.services.demo_service import create_demo_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Per client IP. Demo accounts are the most expensive (8 weeks of generated history), so the tightest.
register_limit = rate_limit("register", capacity=5, per_seconds=60)
login_limit = rate_limit("login", capacity=10, per_seconds=60)
demo_limit = rate_limit("demo", capacity=3, per_seconds=60)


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
