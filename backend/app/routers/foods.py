import base64
import binascii
import math
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.ai import meal_reader
from app.ai.region import gemini_allowed
from app.auth import get_current_user
from app.config import get_settings
from app.models import User
from app.nutrition.catalog import FoodRecord, flag_descriptions, get_catalog
from app.nutrition.parser import ParsedItem, parse_meal
from app.ratelimit import TokenBucket
from app.schemas import FoodOut, ParsedItemOut, ParseIn, ParseOut, PhotoIn
from app.telemetry import telemetry

router = APIRouter(prefix="/api/foods", tags=["foods"])


def food_out(food: FoodRecord) -> FoodOut:
    notes = flag_descriptions()
    return FoodOut(
        code=food.code,
        name=food.name,
        kcal_100g=food.kcal_100g,
        protein_100g=food.protein_100g,
        carbs_100g=food.carbs_100g,
        fat_100g=food.fat_100g,
        serving_unit=food.serving_unit,
        serving_g=food.serving_g,
        source=food.source,
        quality_flags=list(food.quality_flags),
        quality_notes=[notes.get(f, f) for f in food.quality_flags],
    )


@router.get("/search", response_model=list[FoodOut])
def search(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(20, ge=1, le=50),
    _: User = Depends(get_current_user),
):
    t0 = time.perf_counter()
    catalog = get_catalog()
    res = [food_out(m.food) for m in catalog.search(q, limit=limit)]
    telemetry.record_inference("food_search", catalog.scorer, (time.perf_counter() - t0) * 1000.0)
    return res


@router.get("/{code}", response_model=FoodOut)
def get_food(code: str, _: User = Depends(get_current_user)):
    food = get_catalog().get(code)
    if food is None:
        raise HTTPException(404, "Food not found")
    return food_out(food)


def parse_out(items: list[ParsedItem], allow_gemini: bool = True) -> ParseOut:
    out = [
        ParsedItemOut(
            text=i.text,
            quantity=i.quantity,
            unit=i.unit,
            food=food_out(i.food) if i.food else None,
            grams=i.grams,
            nutrients=i.nutrients,
            confidence=i.confidence,
            notes=i.notes,
            alternatives=[food_out(m.food) for m in i.alternatives],
        )
        for i in items
    ]
    totals = {k: round(sum(i.nutrients[k] for i in items), 1) for k in ("kcal", "protein_g", "carbs_g", "fat_g")}
    return ParseOut(
        items=out,
        totals=totals,
        ai_available=meal_reader.is_configured(allow_gemini),
        photo_available=meal_reader.photo_configured(allow_gemini),
    )


@router.post("/parse", response_model=ParseOut)
def parse(body: ParseIn, request: Request, _: User = Depends(get_current_user)):
    """Preview what a typed meal ("2 roti, 1 katori dal") would log. Nothing is saved."""
    t0 = time.perf_counter()
    catalog = get_catalog()
    items = parse_meal(body.text, catalog)
    telemetry.record_inference("food_parse", f"parser_v2:{catalog.scorer}", (time.perf_counter() - t0) * 1000.0)
    return parse_out(items, gemini_allowed(request))


_buckets: dict[str, TokenBucket] = {}


def _bucket(name: str, per_day: int) -> TokenBucket:
    if name not in _buckets or _buckets[name].capacity != per_day:
        _buckets[name] = TokenBucket(per_day, 86_400)
    return _buckets[name]


def _spend(caps: tuple[tuple[str, str, int, str], ...]) -> None:
    for name, key, per_day, message in caps:
        wait = _bucket(name, per_day).take(key)
        if wait > 0:
            raise HTTPException(
                429,
                f"{message} Try again later, or search the database.",
                headers={"Retry-After": str(math.ceil(wait))},
            )


def _spend_ai_read(user: User) -> None:
    """Daily caps per user and for the whole server, so the free tier is never exceeded."""
    settings = get_settings()
    _spend(
        (
            ("ai-user", f"ai-read:user:{user.id}", settings.ai_reads_per_user_per_day, "You've used today's AI reads."),
            ("ai-all", "ai-read:all", settings.ai_reads_per_day, "AI reading has reached today's limit for everyone."),
        )
    )


def _spend_photo_read(user: User) -> None:
    settings = get_settings()
    _spend(
        (
            ("photo-user", f"photo:user:{user.id}", settings.ai_photos_per_user_per_day, "You've used today's photos."),
            ("photo-all", "photo:all", settings.ai_photos_per_day, "Photo reading has reached today's limit."),
        )
    )


MAX_PHOTO_BYTES = 1_500_000
_MAGIC = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "image/webp": (b"RIFF",)}


def _decode_photo(body: PhotoIn) -> bytes:
    """The image bytes, if they are what the request says they are."""
    data = body.image.split(",", 1)[1] if body.image.startswith("data:") else body.image
    try:
        image = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "That photo couldn't be read. Try another one.") from None
    if len(image) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "That photo is too large. Try a smaller one.")
    if not image.startswith(_MAGIC[body.mime_type]) or (body.mime_type == "image/webp" and image[8:12] != b"WEBP"):
        raise HTTPException(422, "That file isn't a JPEG, PNG or WebP photo.")
    return image


@router.post("/parse/ai", response_model=ParseOut)
def parse_with_ai(body: ParseIn, request: Request, user: User = Depends(get_current_user)):
    """Only when the user asks: send the meal text (nothing else) to the AI reader. Nothing is saved."""
    allow_gemini = gemini_allowed(request)
    if not meal_reader.is_configured(allow_gemini):
        raise HTTPException(503, "AI reading isn't available here.")
    _spend_ai_read(user)
    t0 = time.perf_counter()
    try:
        items = meal_reader.read_meal(body.text, get_catalog(), allow_gemini)
    except meal_reader.AIUnavailable as err:
        raise HTTPException(502, str(err)) from None
    settings = get_settings()
    model = settings.groq_model if settings.groq_api_key else settings.gemini_model
    telemetry.record_inference("food_parse_ai", model, (time.perf_counter() - t0) * 1000.0)
    return parse_out(items, allow_gemini)


@router.post("/parse/photo", response_model=ParseOut)
def parse_photo(body: PhotoIn, request: Request, user: User = Depends(get_current_user)):
    """Only when the user picks a photo: send the image (nothing else) to Gemini, which names the foods; Smarty's
    catalog gives the nutrients. The photo isn't stored, and nothing is logged until the user saves."""
    if not meal_reader.photo_configured():
        raise HTTPException(503, "Photo reading isn't set up on this server.")
    if not gemini_allowed(request):
        raise HTTPException(403, "Photo reading isn't available in your region yet.")
    image = _decode_photo(body)
    _spend_photo_read(user)
    t0 = time.perf_counter()
    try:
        items = meal_reader.read_photo(image, body.mime_type, get_catalog())
    except meal_reader.AIUnavailable as err:
        raise HTTPException(502, str(err)) from None
    telemetry.record_inference("food_parse_photo", get_settings().gemini_model, (time.perf_counter() - t0) * 1000.0)
    return parse_out(items, allow_gemini=True)
