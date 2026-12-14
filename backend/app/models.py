"""Database tables. Deliberately small: users, foods, food logs, weigh-ins, weekly targets."""

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    # Profile — null until onboarding is finished.
    sex: Mapped[str | None] = mapped_column(String(10))
    birth_year: Mapped[int | None] = mapped_column(Integer)
    height_cm: Mapped[float | None] = mapped_column(Float)
    activity: Mapped[str | None] = mapped_column(String(20))
    goal_kind: Mapped[str | None] = mapped_column(String(10))
    goal_rate_kg_per_week: Mapped[float | None] = mapped_column(Float)

    entries: Mapped[list["LogEntry"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    weights: Mapped[list["WeightEntry"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    targets: Mapped[list["WeeklyTarget"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    @property
    def onboarded(self) -> bool:
        return None not in (self.sex, self.birth_year, self.height_cm, self.activity, self.goal_kind)


class Food(Base):
    """One dish or food from the Indian Nutrient Databank (values per 100 g)."""

    __tablename__ = "foods"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    kcal_100g: Mapped[float] = mapped_column(Float)
    protein_100g: Mapped[float] = mapped_column(Float)
    carbs_100g: Mapped[float] = mapped_column(Float)
    fat_100g: Mapped[float] = mapped_column(Float)
    fibre_100g: Mapped[float] = mapped_column(Float, default=0.0)
    serving_unit: Mapped[str | None] = mapped_column(String(50))
    serving_g: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(50))
    quality_flags: Mapped[list[str]] = mapped_column(JSON, default=list)


class LogEntry(Base):
    __tablename__ = "log_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    eaten_on: Mapped[date] = mapped_column(Date, index=True)
    meal: Mapped[str] = mapped_column(String(10))
    food_code: Mapped[str | None] = mapped_column(ForeignKey("foods.code"))
    name: Mapped[str] = mapped_column(String(255))
    portion_text: Mapped[str] = mapped_column(String(100))
    grams: Mapped[float] = mapped_column(Float)
    kcal: Mapped[float] = mapped_column(Float)
    protein_g: Mapped[float] = mapped_column(Float)
    carbs_g: Mapped[float] = mapped_column(Float)
    fat_g: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    user: Mapped[User] = relationship(back_populates="entries")


class WeightEntry(Base):
    __tablename__ = "weight_entries"
    __table_args__ = (UniqueConstraint("user_id", "measured_on"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    measured_on: Mapped[date] = mapped_column(Date)
    weight_kg: Mapped[float] = mapped_column(Float)

    user: Mapped[User] = relationship(back_populates="weights")


class WeeklyTarget(Base):
    """A calorie target the coach set for one week, with the reasoning behind it."""

    __tablename__ = "weekly_targets"
    __table_args__ = (UniqueConstraint("user_id", "week_start"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    calories: Mapped[int] = mapped_column(Integer)
    protein_g: Mapped[int] = mapped_column(Integer)
    carbs_g: Mapped[int] = mapped_column(Integer)
    fat_g: Mapped[int] = mapped_column(Integer)
    tdee: Mapped[float] = mapped_column(Float)
    tdee_sd: Mapped[float] = mapped_column(Float)
    confidence: Mapped[str] = mapped_column(String(10))
    explanation: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    user: Mapped[User] = relationship(back_populates="targets")
