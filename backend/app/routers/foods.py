import time

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import get_current_user
from app.models import User
from app.nutrition.catalog import FoodRecord, flag_descriptions, get_catalog
from app.nutrition.parser import parse_meal
from app.schemas import FoodOut, ParsedItemOut, ParseIn, ParseOut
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


@router.post("/parse", response_model=ParseOut)
def parse(body: ParseIn, _: User = Depends(get_current_user)):
    """Preview what a typed meal ("2 roti, 1 katori dal") would log. Nothing is saved."""
    t0 = time.perf_counter()
    catalog = get_catalog()
    items = parse_meal(body.text, catalog)
    telemetry.record_inference("food_parse", f"parser_v2:{catalog.scorer}", (time.perf_counter() - t0) * 1000.0)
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
    return ParseOut(items=out, totals=totals)
