"""Database tables: users, food-log batches and entries, weigh-ins, weekly targets, and the two sources of
real matching data: corrections captured while logging (match_feedback) and blind labels (labelled_meals).

The food catalog is not a table: it is read-only reference data loaded into memory (see app.nutrition).
"""

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    # Null for accounts that only sign in with Google.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Google's stable account id ("sub" claim), set once the account is linked to Google sign-in.
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    # When the email was proven to belong to the account holder (Google sign-in or a password-reset link).
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    name: Mapped[str] = mapped_column(String(100))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Tokens issued before this moment are refused: set by a password change or "sign out everywhere".
    sessions_valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Profile — null until onboarding is finished.
    sex: Mapped[str | None] = mapped_column(String(10))
    birth_year: Mapped[int | None] = mapped_column(Integer)
    height_cm: Mapped[float | None] = mapped_column(Float)
    activity: Mapped[str | None] = mapped_column(String(20))
    goal_kind: Mapped[str | None] = mapped_column(String(10))
    goal_rate_kg_per_week: Mapped[float | None] = mapped_column(Float)
    # Sakhi: "pregnant" (life_stage_date = due date), "breastfeeding" or "postpartum" (= baby's birth date),
    # "perimenopause" or "postmenopause" (no date); see app.her.life_stage.
    life_stage: Mapped[str | None] = mapped_column(String(15))
    life_stage_date: Mapped[date | None] = mapped_column(Date)
    # After birth: the day a doctor or midwife cleared her for exercise (eases training for 6 weeks after).
    life_stage_cleared_on: Mapped[date | None] = mapped_column(Date)
    # Opt-in coarse weekly flag for water retention; never stores period dates.
    share_luteal_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    # Which push reminders to send (app.services.reminders); each is only sent for a habit the person already has.
    remind_weigh_in: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    remind_meals: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    remind_workout: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    late_luteal_week: Mapped[date | None] = mapped_column(Date)
    # The last day (IST) of any signed-in use; set at most once a day, for the return events (app/events.py).
    last_seen_on: Mapped[date | None] = mapped_column(Date)

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None

    batches: Mapped[list["LogBatch"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    entries: Mapped[list["LogEntry"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    weights: Mapped[list["WeightEntry"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    targets: Mapped[list["WeeklyTarget"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    feedback: Mapped[list["MatchFeedback"]] = relationship(cascade="all, delete-orphan")
    labels: Mapped[list["LabelledMeal"]] = relationship(cascade="all, delete-orphan")
    her_vault: Mapped["HerVault | None"] = relationship(cascade="all, delete-orphan")
    training: Mapped["TrainingProfile | None"] = relationship(cascade="all, delete-orphan")
    workout_sets: Mapped[list["WorkoutSet"]] = relationship(cascade="all, delete-orphan")
    exercise_feedback: Mapped[list["ExerciseFeedback"]] = relationship(cascade="all, delete-orphan")
    daily_metrics: Mapped[list["DailyMetric"]] = relationship(cascade="all, delete-orphan")
    cardio_sessions: Mapped[list["CardioSession"]] = relationship(cascade="all, delete-orphan")
    meal_plans: Mapped[list["MealPlan"]] = relationship(cascade="all, delete-orphan")
    password_resets: Mapped[list["PasswordReset"]] = relationship(cascade="all, delete-orphan")
    set_versions: Mapped[list["WorkoutSetVersion"]] = relationship(cascade="all, delete-orphan")
    push_subscriptions: Mapped[list["PushSubscription"]] = relationship(cascade="all, delete-orphan")
    push_log: Mapped[list["PushLog"]] = relationship(cascade="all, delete-orphan")
    food_preferences: Mapped[list["FoodPreference"]] = relationship(cascade="all, delete-orphan")
    product_events: Mapped[list["ProductEvent"]] = relationship(cascade="all, delete-orphan")

    @property
    def onboarded(self) -> bool:
        return None not in (self.sex, self.birth_year, self.height_cm, self.activity, self.goal_kind)


class LogBatch(Base):
    """One meal as the client submitted it. Its client-generated id makes POST /api/log idempotent,
    so the offline sync queue can retry a request without logging the meal twice."""

    __tablename__ = "log_batches"
    __table_args__ = (UniqueConstraint("user_id", "client_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    user: Mapped[User] = relationship(back_populates="batches")


class LogEntry(Base):
    __tablename__ = "log_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    eaten_on: Mapped[date] = mapped_column(Date, index=True)
    meal: Mapped[str] = mapped_column(String(10))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("log_batches.id", ondelete="CASCADE"), index=True)
    food_code: Mapped[str | None] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(255))
    portion_text: Mapped[str] = mapped_column(String(100))
    grams: Mapped[float] = mapped_column(Float)
    kcal: Mapped[float] = mapped_column(Float)
    protein_g: Mapped[float] = mapped_column(Float)
    carbs_g: Mapped[float] = mapped_column(Float)
    fat_g: Mapped[float] = mapped_column(Float)
    # How the food was picked: chosen | parsed | custom (see app/nutrition/uncertainty.py). Null on old rows.
    source: Mapped[str | None] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="entries")

    @property
    def kcal_sd(self) -> float:
        from app.nutrition.uncertainty import kcal_sd

        return kcal_sd(self.kcal, self.portion_text, self.source, self.food_code)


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


class MatchFeedback(Base):
    """What the parser suggested for one typed item and what the user saved instead (implicit feedback).

    `candidates` keeps the order the foods were shown in, because users mostly accept the first one:
    an unchanged suggestion is weak evidence that it was right (position bias), a correction is strong
    evidence that it was wrong. The analysis in eval/export_feedback.py treats the two differently."""

    __tablename__ = "match_feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    entry_id: Mapped[int | None] = mapped_column(ForeignKey("log_entries.id", ondelete="SET NULL"))
    said: Mapped[str] = mapped_column(String(200))
    suggested_code: Mapped[str | None] = mapped_column(String(20))
    candidates: Mapped[list[str]] = mapped_column(JSON, default=list)
    chosen_code: Mapped[str | None] = mapped_column(String(20))
    parsed_grams: Mapped[float] = mapped_column(Float)
    final_grams: Mapped[float] = mapped_column(Float)
    scorer: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    entry: Mapped[LogEntry | None] = relationship()


class LabelledMeal(Base):
    """A meal description written by a contributor (`author`, a pseudonymous code) and labelled blind by
    `labeller_id`: the labeller picks the foods without seeing the parser's answer, so the test set is not
    biased towards it. `items` follows the eval/parser_eval.jsonl item format."""

    __tablename__ = "labelled_meals"
    __table_args__ = (UniqueConstraint("labeller_id", "author", "text"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    labeller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    author: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(10), default="todo")
    items: Mapped[list[dict] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    labelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HerVault(Base):
    """Sakhi's cycle data, encrypted in the browser. The server only ever holds ciphertext.

    The browser derives an AES-GCM key from a passphrase with PBKDF2 (`salt`, `kdf_iterations`) and encrypts
    the whole vault with a fresh `iv` on every save. The passphrase and key never reach the server, so it can't
    read the data and a forgotten passphrase can't be recovered. `version` makes saves compare-and-swap: a save
    from a stale copy is refused instead of overwriting a newer one from another device."""

    __tablename__ = "her_vaults"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    scheme: Mapped[str] = mapped_column(String(40))
    salt: Mapped[str] = mapped_column(String(32))  # base64
    kdf_iterations: Mapped[int] = mapped_column(Integer)
    iv: Mapped[str] = mapped_column(String(24))  # base64
    ciphertext: Mapped[str] = mapped_column(Text)  # base64, includes the GCM tag
    version: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class TrainingProfile(Base):
    """What the trainer builds a program from (see app.training.program)."""

    __tablename__ = "training_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    goal: Mapped[str] = mapped_column(String(10))
    experience: Mapped[str] = mapped_column(String(12))
    days_per_week: Mapped[int] = mapped_column(Integer)
    session_minutes: Mapped[int] = mapped_column(Integer)
    equipment: Mapped[str] = mapped_column(String(10))
    avoid: Mapped[list[str]] = mapped_column(JSON, default=list)  # exercise keys to leave out
    swaps: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)  # "template:pattern" -> exercise key
    split: Mapped[str] = mapped_column(String(12), default="auto", server_default="auto")  # program.SPLIT_STYLES
    weekdays: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)  # 0 = Monday; None = default spread
    # split == "custom": [{"name": str, "exercises": [exercise keys]}], one per training day, in order
    custom_days: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    # More carbohydrate on training days and less on rest days, same weekly total (app.coach.day_split).
    day_carbs: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class WorkoutSet(Base):
    """One logged set. `weight_kg` is null for bodyweight exercises; `rir` is reps in reserve (0 = failure)."""

    __tablename__ = "workout_sets"
    __table_args__ = (
        Index("ix_workout_sets_user_exercise_day", "user_id", "exercise_key", "performed_on"),
        UniqueConstraint(
            "user_id", "exercise_key", "performed_on", "set_index", name="uq_workout_sets_user_ex_day_idx"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    performed_on: Mapped[date] = mapped_column(Date, index=True)
    exercise_key: Mapped[str] = mapped_column(String(40))
    set_index: Mapped[int] = mapped_column(Integer)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    reps: Mapped[int] = mapped_column(Integer)
    rir: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LightDay(Base):
    """A day the user chose to train lighter. Its sets still count as training, but progression, strength trends and
    forecasts leave them out, so an easy day never reads as lost strength or as room to add weight. Only the date is
    stored, never the reason."""

    __tablename__ = "light_days"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class WorkoutSetVersion(Base):
    """When the stored sets for one exercise on one day were recorded on the device that sent them. A queued save
    recorded earlier than this is stale and is refused, whatever order the saves arrive in (docs/RUNBOOK.md)."""

    __tablename__ = "workout_set_versions"
    __table_args__ = (UniqueConstraint("user_id", "exercise_key", "performed_on", name="uq_set_versions_user_ex_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    exercise_key: Mapped[str] = mapped_column(String(40))
    performed_on: Mapped[date] = mapped_column(Date)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExerciseFeedback(Base):
    """Per-day exercise rating in a program slot, kept for future recommendations; 'pain' adds the exercise to avoid."""

    __tablename__ = "exercise_feedback"
    __table_args__ = (UniqueConstraint("user_id", "exercise_key", "rated_on", name="uq_exercise_feedback_user_ex_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    exercise_key: Mapped[str] = mapped_column(String(40))
    slot: Mapped[str] = mapped_column(String(40))
    rated_on: Mapped[date] = mapped_column(Date)
    rating: Mapped[str] = mapped_column(String(12))


class DailyMetric(Base):
    """Per-day activity & recovery metrics (steps, sleep, water). Never added to coach calories."""

    __tablename__ = "daily_metrics"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    steps: Mapped[int | None] = mapped_column(Integer)
    sleep_min: Mapped[int | None] = mapped_column(Integer)
    water_ml: Mapped[int | None] = mapped_column(Integer)


class CardioSession(Base):
    """Logged cardio session; `client_id` makes offline outbox retries idempotent."""

    __tablename__ = "cardio_sessions"
    __table_args__ = (UniqueConstraint("user_id", "client_id", name="uq_cardio_sessions_user_client"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(16))
    minutes: Mapped[int] = mapped_column(Integer)
    distance_km: Mapped[float | None] = mapped_column(Float)
    rpe: Mapped[int | None] = mapped_column(Integer)
    client_id: Mapped[str | None] = mapped_column(String(36))


class MealPlan(Base):
    """A day of meals the planner proposed; kept so adherence (planned vs logged) can be measured."""

    __tablename__ = "meal_plans"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_meal_plans_user_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    veg: Mapped[bool] = mapped_column(Boolean, default=False)
    method: Mapped[str] = mapped_column(String(20))
    targets: Mapped[dict] = mapped_column(JSON)  # kcal, protein, carbs, fat the plan aimed for
    items: Mapped[list] = mapped_column(JSON)  # one dict per food: meal, code, name, portion, level, grams, macros
    menu: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # mess mode: meal -> dish codes served
    # Set once this past day's unswapped dishes have been counted as kept (app/planner/prefs.py).
    learned: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class FoodPreference(Base):
    """How often a planned food was kept or swapped out, for learning which foods to plan (app/planner/prefs.py)."""

    __tablename__ = "food_preferences"
    __table_args__ = (UniqueConstraint("user_id", "code", name="uq_food_preferences_user_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    kept: Mapped[int] = mapped_column(Integer, default=0)
    swapped: Mapped[int] = mapped_column(Integer, default=0)


class PasswordReset(Base):
    """A one-time password-reset link. Only the SHA-256 of the token is stored, so a database leak can't be used
    to reset anyone's password; the token itself exists only in the email."""

    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RateLimitBucket(Base):
    """One token bucket per (rule, client IP), shared by every server instance (see app.ratelimit)."""

    __tablename__ = "rate_limit_buckets"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)  # "login:203.0.113.7"
    tokens: Mapped[float] = mapped_column(Float)
    updated: Mapped[float] = mapped_column(Float)  # Unix time in seconds of the last request


class Goal(Base):
    """The look a person is working towards (app/coach/roadmap.py). One active goal per user; old ones are kept."""

    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    look: Mapped[str] = mapped_column(String(12))
    start_date: Mapped[date] = mapped_column(Date)
    start_weight: Mapped[float] = mapped_column(Float)
    start_body_fat: Mapped[float | None] = mapped_column(Float)  # 0-1, from tape or body type; None = from BMI
    body_type: Mapped[str | None] = mapped_column(String(10))  # lean | average | soft
    deadline: Mapped[date | None] = mapped_column(Date)  # None = whenever is realistic
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BodyMeasurement(Base):
    """Optional tape measurements; waist and neck (and hip for women) give a Navy-formula body-fat reading."""

    __tablename__ = "body_measurements"
    __table_args__ = (UniqueConstraint("user_id", "measured_on"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    measured_on: Mapped[date] = mapped_column(Date)
    waist_cm: Mapped[float] = mapped_column(Float)
    neck_cm: Mapped[float] = mapped_column(Float)
    hip_cm: Mapped[float | None] = mapped_column(Float)


class PlanDecision(Base):
    """What the roadmap decided for one week and why, with enough inputs to replay it (docs/ROADMAP_DESIGN.md 6.4)."""

    __tablename__ = "plan_decisions"
    __table_args__ = (UniqueConstraint("user_id", "week_start"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    model_version: Mapped[str] = mapped_column(String(20))
    inputs: Mapped[dict] = mapped_column(JSON)
    outputs: Mapped[dict] = mapped_column(JSON)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class JobRun(Base):
    """One run of a scheduled job for one period; the unique key makes re-running a finished period a no-op."""

    __tablename__ = "job_runs"
    __table_args__ = (UniqueConstraint("job", "period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(40))
    period: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10))  # running | done | failed
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    processed: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PushSubscription(Base):
    """A browser's Web Push endpoint for one user (several devices = several rows)."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PushLog(Base):
    """One reminder sent: at most one per (user, day, slot), and at most two a day."""

    __tablename__ = "push_log"
    __table_args__ = (UniqueConstraint("user_id", "day", "slot", name="uq_push_log_user_day_slot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    slot: Mapped[str] = mapped_column(String(10))
    kind: Mapped[str] = mapped_column(String(10))
    sent: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ProductEvent(Base):
    """One step of the sign-up funnel a person reached, and the day (IST) they reached it (app/events.py).

    Only the user id, the event name and the date: no time of day, IP address, device or anything that was logged.
    The unique key keeps it to one row per person and event; it also serves lookups by user."""

    __tablename__ = "product_events"
    __table_args__ = (UniqueConstraint("user_id", "event", name="uq_product_events_user_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    event: Mapped[str] = mapped_column(String(20))
    day: Mapped[date] = mapped_column(Date)


class RevokedToken(Base):
    """A signed-out session (POST /api/auth/logout). Every token of that session, renewals included, is refused
    until ``expires_at``, after which none of them could work anyway and the nightly cleanup job removes the row.

    Only the random session id (the token's ``sid`` claim) and that time: no user id, IP address or device."""

    __tablename__ = "revoked_tokens"

    sid: Mapped[str] = mapped_column(String(32), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
