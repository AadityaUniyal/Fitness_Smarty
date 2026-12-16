"""Smarty: Indian-food logging and an adaptive calorie coach.

Run locally (from backend/):  uvicorn app.main:app --reload
"""

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.migrate import upgrade_database
from app.nutrition.catalog import get_catalog
from app.routers import activity, auth, coach, foods, her, labels, log, me, planner, training, weights
from app.telemetry import telemetry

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
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


@app.middleware("http")
async def record_latency(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    ms = (time.perf_counter() - t0) * 1000.0
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    telemetry.record_request(request.method, path, response.status_code, ms)
    response.headers["X-Response-Time-Ms"] = f"{ms:.2f}"
    return response


for module in (auth, me, foods, log, weights, coach, labels, her, training, activity, planner):
    app.include_router(module.router)


@app.get("/health")
def health():
    # Render sets RENDER_GIT_COMMIT on every deploy; comparing it with `main` shows a stale backend.
    commit = os.environ.get("RENDER_GIT_COMMIT", "")[:7] or "local"
    return {"status": "ok", "foods": len(get_catalog().foods), "commit": commit}


@app.get("/metrics")
def metrics():
    catalog = get_catalog()
    return {
        "foods": len(catalog.foods),
        "food_scorer": catalog.scorer,
        **telemetry.snapshot(),
    }
