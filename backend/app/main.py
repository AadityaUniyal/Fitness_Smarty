"""Smarty: Indian-food logging and an adaptive calorie coach.

Run locally (from backend/):  uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.migrate import upgrade_database
from app.nutrition.catalog import get_catalog
from app.routers import activity, auth, coach, foods, her, labels, log, me, training, weights

logger = logging.getLogger("smarty")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.check_production_safety()
    upgrade_database()
    catalog = get_catalog()
    if not settings.foods_path.exists():
        logger.warning(
            "INDB food table missing; only USDA staples are loaded. Run: python -m nutrition_data.build_food_db"
        )
    logger.info("Food catalog ready: %d foods", len(catalog.foods))
    yield


settings = get_settings()
app = FastAPI(
    title="Smarty API",
    version="2.0.0",
    lifespan=lifespan,
    docs_url=None if settings.is_deployed else "/docs",
    redoc_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
for module in (auth, me, foods, log, weights, coach, labels, her, training, activity):
    app.include_router(module.router)


@app.get("/health")
def health():
    return {"status": "ok", "foods": len(get_catalog().foods)}
