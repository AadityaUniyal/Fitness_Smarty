"""Request and response models for the HTTP API."""

import base64
import binascii
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer, field_validator, model_validator

from app.training.program import CUSTOM_MAX_EXERCISES, CUSTOM_NAME_MAX, SPLIT_LABELS, split_days

Sex = Literal["male", "female"]
LifeStageKind = Literal["pregnant", "breastfeeding", "postpartum", "perimenopause", "postmenopause"]
Activity = Literal["sedentary", "light", "moderate", "active", "very_active"]
GoalKind = Literal["lose", "maintain", "gain"]
Meal = Literal["breakfast", "lunch", "dinner", "snack"]
PASSWORD_MAX_BYTES = 72


# ── Auth ───────────────────────────────────────────────────────────────────
class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _fits_bcrypt(cls, password: str) -> str:
        if len(password.encode()) > PASSWORD_MAX_BYTES:
            raise ValueError(f"Password must be at most {PASSWORD_MAX_BYTES} bytes")
        return password


class AuthFeaturesOut(BaseModel):
    password_reset: bool
    meal_photo: bool = False
    google_client_id: str | None = None


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=20, max_length=1000, pattern=r"^https://")
    keys: PushKeys


class ReminderPrefs(BaseModel):
    weigh_in: bool = True
    meals: bool = True
    workout: bool = True


class PushConfigOut(BaseModel):
    public_key: str | None
    devices: int
    prefs: ReminderPrefs


class GoogleSignInIn(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)  # the ID token from Google Identity Services


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=100)

    @field_validator("password")
    @classmethod
    def _fits_bcrypt(cls, password: str) -> str:
        # bcrypt only reads 72 bytes (and the installed version raises on more); emoji are 4 bytes each.
        if len(password.encode()) > PASSWORD_MAX_BYTES:
            raise ValueError(f"Password is too long (at most {PASSWORD_MAX_BYTES} bytes)")
        return password


class PasswordChangeIn(BaseModel):
    # Empty for an account that has no password yet (signed up with Google).
    current_password: str = Field(default="", max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _fits_bcrypt(cls, password: str) -> str:
        if len(password.encode()) > PASSWORD_MAX_BYTES:
            raise ValueError(f"Password is too long (at most {PASSWORD_MAX_BYTES} bytes)")
        return password


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ── Profile ────────────────────────────────────────────────────────────────
class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    sex: Sex
    birth_year: int = Field(ge=1920, description="Adults only; the profile route checks it against today's date")
    height_cm: float = Field(ge=120, le=230)
    weight_kg: float = Field(ge=30, le=300, description="Current weight; saved as today's weigh-in")
    activity: Activity
    # Leave both out to keep the current goal. While a roadmap is active its weekly pace is used and these are
    # ignored; the 1 kg cap is for a pace picked by hand (a roadmap caps loss at 1% of body weight a week).
    goal_kind: GoalKind | None = None
    goal_rate_kg_per_week: float | None = Field(default=None, ge=0, le=1.0)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    is_demo: bool
    has_password: bool = True
    onboarded: bool
    sex: Sex | None
    birth_year: int | None
    height_cm: float | None
    activity: Activity | None
    goal_kind: GoalKind | None
    goal_rate_kg_per_week: float | None
    life_stage: LifeStageKind | None = None
    life_stage_date: date | None = None
    life_stage_cleared_on: date | None = None


# ── Foods ──────────────────────────────────────────────────────────────────
class FoodOut(BaseModel):
    code: str
    name: str
    kcal_100g: float
    protein_100g: float
    carbs_100g: float
    fat_100g: float
    serving_unit: str | None
    serving_g: float | None
    source: str
    quality_flags: list[str]
    quality_notes: list[str]


class Nutrients(BaseModel):
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float


class ParsedItemOut(BaseModel):
    text: str
    quantity: float
    unit: str | None
    food: FoodOut | None
    grams: float
    nutrients: Nutrients
    confidence: Literal["high", "medium", "low", "none"]
    notes: list[str]
    alternatives: list[FoodOut]


class ParseIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class ParseOut(BaseModel):
    items: list[ParsedItemOut]
    totals: Nutrients
    # Whether this server can offer "Ask AI" for foods the parser couldn't find, and reading a meal photo.
    ai_available: bool = False
    photo_available: bool = False


class PhotoIn(BaseModel):
    """A meal photo, base64-encoded. The app shrinks photos to about 1024 px before sending, so 1.5 MB is plenty."""

    image: str = Field(min_length=100, max_length=2_100_000)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]


# ── Food log ───────────────────────────────────────────────────────────────
class FeedbackIn(BaseModel):
    """What the parser suggested for this item, sent along when the item came from a parsed meal."""

    said: str = Field(min_length=1, max_length=200)
    suggested_code: str | None = Field(default=None, max_length=20)
    candidates: list[str] = Field(default_factory=list, max_length=10)
    parsed_grams: float = Field(ge=0, le=5000)


class LogItemIn(BaseModel):
    """Either a catalog food (food_code + grams) or a custom food with its own nutrients."""

    food_code: str | None = None
    grams: float = Field(gt=0, le=5000)
    portion_text: str = Field(default="", max_length=100)
    custom_name: str | None = Field(default=None, max_length=255)
    custom_kcal: float | None = Field(default=None, ge=0, le=10000)
    custom_protein_g: float | None = Field(default=None, ge=0, le=1000)
    custom_carbs_g: float | None = Field(default=None, ge=0, le=1000)
    custom_fat_g: float | None = Field(default=None, ge=0, le=1000)
    feedback: FeedbackIn | None = None


class LogIn(BaseModel):
    eaten_on: date
    meal: Meal
    items: list[LogItemIn] = Field(min_length=1, max_length=30)
    # Client-generated id (a UUID) that makes retries of the same meal idempotent.
    client_id: str | None = Field(default=None, min_length=8, max_length=36, pattern=r"^[A-Za-z0-9-]+$")


class LogEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    eaten_on: date
    meal: Meal
    food_code: str | None
    name: str
    portion_text: str
    grams: float
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    kcal_sd: float  # one standard deviation of this entry's calories (an estimate; see nutrition/uncertainty.py)

    @field_serializer("kcal", "protein_g", "carbs_g", "fat_g")
    def _one_decimal(self, value: float) -> float:
        return round(value, 1)


class LogUpdateIn(BaseModel):
    grams: float = Field(gt=0, le=5000)
    portion_text: str | None = Field(default=None, max_length=100)
    recorded_at: datetime | None = Field(default=None, description="When the edit was made on the device")


class DayOut(BaseModel):
    date: date
    entries: list[LogEntryOut]
    totals: Nutrients
    kcal_sd: float  # entries' errors taken as independent, so this is likely an underestimate


class DailyTotal(BaseModel):
    date: date
    kcal: float
    protein_g: float
    entries: int


# ── Weights ────────────────────────────────────────────────────────────────
class WeightIn(BaseModel):
    measured_on: date
    weight_kg: float = Field(ge=30, le=300)


class WeightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    measured_on: date
    weight_kg: float


class TrendPoint(BaseModel):
    date: date
    weight_kg: float | None
    trend_kg: float


# ── Coach ──────────────────────────────────────────────────────────────────
class TargetOut(BaseModel):
    week_start: date
    calories: int
    protein_g: int
    carbs_g: int
    fat_g: int
    tdee: float
    tdee_sd: float
    confidence: Literal["low", "medium", "high"]
    explanation: list[str]


class ForecastPointOut(BaseModel):
    date: date
    mean_kg: float
    low80_kg: float
    high80_kg: float


class ForecastOut(BaseModel):
    as_of: date
    level_kg: float
    target_calories: int
    burn: float
    points: list[ForecastPointOut]
    explanation: list[str]


class PlateauOut(BaseModel):
    """Change-point test on the last 42 days of weigh-ins (app.coach.plateau)."""

    stalled: bool
    probability: float  # that the recent slope is above -0.1 kg a week
    since: date
    weeks: float
    slope_kg_per_week: float
    slope_sd: float
    before_kg_per_week: float
    checks: list[str]


class CoachOut(BaseModel):
    target: TargetOut
    formula_tdee: float
    data_tdee: float | None
    weight_slope_kg_per_week: float | None
    avg_logged_intake: float | None
    logged_days: int
    weigh_ins: int
    window_days: int
    history: list[TargetOut]
    forecast: ForecastOut | None = None
    plateau: PlateauOut | None = None


class HerLifeStageOut(BaseModel):
    kind: LifeStageKind
    on: date | None
    active: bool
    label: str
    energy_kcal: int
    protein_g: float
    note: str | None
    week: int | None = None
    trimester: int | None = None
    months: int | None = None
    cleared_on: date | None = None  # after birth: the day exercise was cleared


class HerLifeStageIn(BaseModel):
    stage: LifeStageKind | None
    on: date | None = Field(
        None, description="Due date when pregnant; the baby's birth date after birth; not used around menopause"
    )


class HerClearedIn(BaseModel):
    on: date | None = Field(None, description="The day a doctor or midwife cleared exercise after birth; null clears")


class HerMealOut(BaseModel):
    meal: Meal
    kcal: float
    protein_g: float
    fibre_g: float
    carbs_g: float


class HerMealDayOut(BaseModel):
    date: date
    meals: list[HerMealOut]


class HerMealPatternsOut(BaseModel):
    days: int
    logged_days: int
    fibre_coverage: float | None
    days_with: dict[str, int]
    avg_fibre_g: float | None
    avg_protein_per_main_meal_g: float | None
    by_day: list[HerMealDayOut]


class HerStatusOut(BaseModel):
    eligible: bool
    reason: str | None
    life_stage: HerLifeStageOut | None = None


class HerNutrientOut(BaseModel):
    key: str
    label: str
    unit: str
    ear: float
    rda: float
    average: float | None
    days_at_ear: int


class HerDayOut(BaseModel):
    date: date
    iron_mg: float
    calcium_mg: float
    folate_ug: float
    kcal: float


class HerNutrientsOut(BaseModel):
    days: int
    logged_days: int
    coverage: float | None
    source: str
    nutrients: list[HerNutrientOut]
    daily: list[HerDayOut]


class HerGapOut(BaseModel):
    key: str
    label: str
    unit: str
    average: float
    ear: float
    gap: float
    added: float | None = None
    closed: bool | None = None


class HerSuggestionItemOut(BaseModel):
    code: str
    name: str
    portion: str
    portions: int
    grams: float
    kcal: float
    familiar: bool
    iron_mg: float
    calcium_mg: float
    folate_ug: float


class HerSuggestionsOut(BaseModel):
    status: Literal["not_enough_logs", "no_gap", "closed", "partial", "none_fit", "life_stage"]
    days: int
    logged_days: int
    budget_kcal: float
    method: str
    gaps: list[HerGapOut]
    items: list[HerSuggestionItemOut]
    added_kcal: float


VAULT_SCHEME = "pbkdf2-sha256+aes-256-gcm/v1"
VAULT_PAD_BYTES = 1024  # the browser pads the plaintext to a multiple of this, so sizes leak little
VAULT_MAX_PLAINTEXT = 64 * 1024
GCM_TAG_BYTES = 16


def _b64(value: str, field: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError(f"{field} must be base64") from None


class HerVaultIn(BaseModel):
    scheme: Literal["pbkdf2-sha256+aes-256-gcm/v1"]
    salt: str = Field(max_length=32)
    kdf_iterations: int = Field(ge=100_000, le=10_000_000)
    iv: str = Field(max_length=24)
    ciphertext: str = Field(max_length=4 * (VAULT_MAX_PLAINTEXT + GCM_TAG_BYTES + 2) // 3 + 4)
    base_version: int | None = Field(
        None, description="The version this save replaces; null when creating the vault. A mismatch is a 409."
    )

    @field_validator("salt")
    @classmethod
    def _salt(cls, value: str) -> str:
        if len(_b64(value, "salt")) != 16:
            raise ValueError("salt must be 16 bytes")
        return value

    @field_validator("iv")
    @classmethod
    def _iv(cls, value: str) -> str:
        if len(_b64(value, "iv")) != 12:
            raise ValueError("iv must be 12 bytes")
        return value

    @field_validator("ciphertext")
    @classmethod
    def _ciphertext(cls, value: str) -> str:
        body = len(_b64(value, "ciphertext")) - GCM_TAG_BYTES
        if body <= 0 or body % VAULT_PAD_BYTES or body > VAULT_MAX_PLAINTEXT:
            raise ValueError(f"ciphertext must hold a padded plaintext of 1 to {VAULT_MAX_PLAINTEXT // 1024} KiB")
        return value


class HerVaultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scheme: str
    salt: str
    kdf_iterations: int
    iv: str
    ciphertext: str
    version: int
    updated_at: datetime


class DayTargetOut(BaseModel):
    """Today's share of the weekly target: more carbs on a training day, fewer on a rest day."""

    kind: Literal["training", "rest", "even"]
    calories: int
    protein_g: int
    carbs_g: int
    fat_g: int
    delta_kcal: int
    note: str | None = None


class TodayOut(BaseModel):
    date: date
    target: TargetOut
    day_target: DayTargetOut | None = None
    day: DayOut
    latest_weight: WeightOut | None
    trend_kg: float | None
    # About how many calories today's logged lifting burned. Shown, never added to the target: the target's
    # burn estimate already includes the user's usual training.
    training_kcal: int | None = None


# ── Labelling (blind labels for the held-out test set) ──────────────────────
# The parser's unit names (parser.UNIT_WORDS values); a bare count ("2 roti") has no unit.
LabelUnit = Literal[
    "g",
    "kg",
    "ml",
    "l",
    "katori",
    "bowl",
    "plate",
    "glass",
    "cup",
    "piece",
    "slice",
    "tbsp",
    "tsp",
    "handful",
    "serving",
]


class LabelItemIn(BaseModel):
    """One food in a meal, in eval/parser_eval.jsonl form. `codes` lists every acceptable catalog food;
    an empty list means the food is not in the database."""

    said: str = Field(default="", max_length=200)
    codes: list[str] = Field(default_factory=list, max_length=8)
    qty: float = Field(gt=0, le=100)
    unit: LabelUnit | None = None


class LabelIn(BaseModel):
    items: list[LabelItemIn] = Field(min_length=1, max_length=15)


class LabelImportIn(BaseModel):
    # A contributor code (C01, C02, ...), never a name; its number fixes the dev/test split (eval/stats.py).
    author: str = Field(pattern=r"^C\d{2,3}$")
    texts: list[str] = Field(min_length=1, max_length=500)


class LabelImportOut(BaseModel):
    added: int
    skipped: int


class LabelledMealOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    author: str
    text: str
    status: str
    items: list[dict] | None


# ── Trainer ────────────────────────────────────────────────────────────────
TrainingGoal = Literal["muscle", "strength", "fat_loss", "fitness"]


class CustomDayIn(BaseModel):
    name: str = Field("", max_length=CUSTOM_NAME_MAX)
    exercises: list[str] = Field(min_length=1, max_length=CUSTOM_MAX_EXERCISES)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("exercises")
    @classmethod
    def _distinct(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("Each exercise appears once in a day")
        return v


class TrainingProfileIn(BaseModel):
    goal: TrainingGoal
    experience: Literal["beginner", "intermediate", "advanced"]
    days_per_week: int = Field(ge=2, le=6)
    session_minutes: int = Field(ge=20, le=120)
    equipment: Literal["none", "dumbbells", "gym"]
    avoid: list[str] = Field(default_factory=list, max_length=40)
    split: Literal["auto", "full_body", "upper_lower", "ppl", "bro", "custom"] = "auto"
    weekdays: list[int] | None = Field(None, description="Training weekdays, 0 = Monday; one per day a week")
    custom_days: list[CustomDayIn] | None = Field(None, max_length=6, description="Only for split = custom")
    day_carbs: bool = Field(True, description="More carbs on training days, less on rest days, same weekly total")
    sync_diet: bool = Field(False, description="Also set the eating goal that suits this training goal")

    @field_validator("weekdays")
    @classmethod
    def _weekdays(cls, v: list[int] | None) -> list[int] | None:
        if v is None:
            return None
        if any(d < 0 or d > 6 for d in v) or len(set(v)) != len(v):
            raise ValueError("weekdays are distinct numbers from 0 (Monday) to 6 (Sunday)")
        return sorted(v)

    @model_validator(mode="after")
    def _fits(self):
        if self.weekdays is not None and len(self.weekdays) != self.days_per_week:
            raise ValueError(f"Pick {self.days_per_week} training days")
        if self.days_per_week not in split_days(self.split):
            days = [str(d) for d in split_days(self.split)]
            allowed = days[0] if len(days) == 1 else f"{', '.join(days[:-1])} or {days[-1]}"
            raise ValueError(f"The {SPLIT_LABELS[self.split]} split works with {allowed} days a week")
        if self.split == "bro" and self.equipment == "none":
            raise ValueError("A body-part split needs dumbbells or a gym")
        if self.split == "custom":
            if not self.custom_days or len(self.custom_days) != self.days_per_week:
                raise ValueError(f"Your own split needs {self.days_per_week} days, each with at least one exercise")
        else:
            self.custom_days = None
        return self


class TrainingProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    goal: TrainingGoal
    experience: str
    days_per_week: int
    session_minutes: int
    equipment: str
    avoid: list[str]
    swaps: dict[str, str]
    split: str = "auto"
    weekdays: list[int] | None = None
    custom_days: list[dict] | None = None
    day_carbs: bool = True


class SetIn(BaseModel):
    weight_kg: float | None = Field(None, gt=0, le=500)
    reps: int = Field(ge=0, le=100)
    rir: int = Field(ge=0, le=10)


class SessionSetsIn(BaseModel):
    performed_on: date
    exercise_key: str = Field(max_length=40)
    sets: list[SetIn] = Field(max_length=12, description="Replaces this exercise's sets for that day; empty clears")
    recorded_at: datetime | None = Field(default=None, description="When the sets were recorded on the device")


class SwapIn(BaseModel):
    slot: str = Field(max_length=40)
    exercise_key: str | None = Field(None, max_length=40, description="null restores the default")


class ExerciseFeedbackIn(BaseModel):
    exercise_key: str = Field(max_length=40)
    slot: str = Field(max_length=40)
    rated_on: date
    rating: Literal["good", "disliked", "skipped", "pain"]


class DailyMetricIn(BaseModel):
    day: date
    steps: int | None = Field(None, ge=0, le=100_000)
    sleep_min: int | None = Field(None, ge=0, le=1_440)
    water_ml: int | None = Field(None, ge=0, le=15_000)


class DailyMetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day: date
    steps: int | None
    sleep_min: int | None
    water_ml: int | None


CardioKind = Literal["walk", "run", "cycle", "swim", "sport", "other"]


class CardioSessionIn(BaseModel):
    day: date
    kind: CardioKind
    minutes: int = Field(ge=1, le=600)
    distance_km: float | None = Field(None, ge=0, le=500)
    rpe: int | None = Field(None, ge=1, le=10)
    client_id: str | None = Field(None, max_length=36)


class CardioSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    day: date
    kind: str
    minutes: int
    distance_km: float | None
    rpe: int | None


class PhaseFlagIn(BaseModel):
    share_luteal_flag: bool
    late_luteal: bool = False


# ── Meal planner ───────────────────────────────────────────────────────────
class MealPlanIn(BaseModel):
    veg: bool = False
    # Mess mode: the dishes served at each meal (food codes). A meal left out uses the everyday food list.
    menu: dict[Meal, list[Annotated[str, Field(min_length=1, max_length=40)]]] | None = None

    @field_validator("menu")
    @classmethod
    def _menu_size(cls, v):
        if v is None:
            return v
        if any(len(codes) > 12 for codes in v.values()):
            raise ValueError("At most 12 dishes per meal")
        if "snack" in v:
            raise ValueError("Mess mode plans the snack from add-ons; list breakfast, lunch or dinner")
        v = {m: list(dict.fromkeys(codes)) for m, codes in v.items() if codes}
        return v or None


class WeekPlanIn(BaseModel):
    veg: bool = False
    budget: int | None = Field(default=None, ge=100, le=50_000, description="Rupees for the whole week")
    # Mess mode: a menu per weekday (0 = Monday), as remembered on the device; days without one plan freely.
    menus: dict[Annotated[int, Field(ge=0, le=6)], MealPlanIn] | None = None


class PlanSwapIn(BaseModel):
    meal: Meal
    code: str = Field(min_length=1, max_length=40)


class PlanItemOut(BaseModel):
    meal: Meal
    code: str
    name: str
    portion: str
    level: float
    grams: int
    kcal: int
    protein_g: float
    carbs_g: float
    fat_g: float
    familiar: bool
    addon: bool = False
    price: float = 0.0  # rupees, from the developer's price estimates (app/planner/prices.py)


class PlanTargetsOut(BaseModel):
    kcal: float
    protein: float
    carbs: float
    fat: float


class MealPlanOut(BaseModel):
    day: date
    veg: bool
    menu: dict[Meal, list[str]] | None = None
    method: str
    targets: PlanTargetsOut
    totals: PlanTargetsOut
    items: list[PlanItemOut]
    meets_target: bool
    notes: list[str]
    cost: float = 0.0


class WeekPlanOut(BaseModel):
    start: date
    method: str
    days: list[MealPlanOut]
    cost: float
    budget: int | None = None
    distinct_foods: int


class AdherenceDayOut(BaseModel):
    day: date
    adherence: float


class AdherenceOut(BaseModel):
    window_days: int
    planned_days: int
    mean: float | None
    days: list[AdherenceDayOut]


# ── Goal and roadmap (Smarty v3) ───────────────────────────────────────────
Look = Literal["muscular", "fit", "slim", "strong", "healthy"]
BodyType = Literal["lean", "average", "soft"]


class TapeIn(BaseModel):
    waist_cm: float = Field(ge=40, le=200)
    neck_cm: float = Field(ge=20, le=70)
    hip_cm: float | None = Field(default=None, ge=50, le=220)


class GoalIn(BaseModel):
    look: Look
    deadline: date | None = Field(default=None, description="None means whenever is realistic")
    body_type: BodyType | None = None
    tape: TapeIn | None = None


class GoalPreviewIn(GoalIn):
    pass


class MeasurementIn(TapeIn):
    measured_on: date


class MeasurementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    measured_on: date
    waist_cm: float
    neck_cm: float
    hip_cm: float | None
    body_fat: float | None = None


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    look: Look
    start_date: date
    start_weight: float
    deadline: date | None
    body_type: str | None


class RoadmapOut(BaseModel):
    goal: GoalOut | None
    roadmap: dict | None = None
    reasons: list[str] = []
    week_start: date | None = None


# ── Sign-up funnel (product events) ────────────────────────────────────────
class FunnelReturnOut(BaseModel):
    """One return window for one cohort. ``count`` is null while the window is not yet due for anyone in it."""

    status: Literal["not_yet_due", "open", "final"]
    count: int | None
    reached: int  # people in the cohort the window has opened for


class FunnelCohortOut(BaseModel):
    week_start: date  # Monday (IST) of the signup week
    signed_up: int
    setup_finished: int
    first_log: int
    week1_return: FunnelReturnOut
    week4_return: FunnelReturnOut


class FunnelOut(BaseModel):
    as_of: date
    timezone: str
    windows: dict[str, list[int]]  # event -> [first day, last day] after the signup day
    cohorts: list[FunnelCohortOut]
