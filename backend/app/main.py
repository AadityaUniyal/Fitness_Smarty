"""Smarty: Indian-food logging and an adaptive calorie coach.

Run locally (from backend/):  uvicorn app.main:app --reload
"""

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import SessionLocal
from app.migrate import upgrade_database
from app.nutrition.catalog import get_catalog
from app.ratelimit import remove_idle_buckets
from app.routers import activity, auth, coach, foods, her, labels, log, me, planner, training, weights
from app.services.demo_service import remove_expired_demo_users
from app.telemetry import telemetry

logger = logging.getLogger("smarty")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.check_production_safety()
    upgrade_database()
    # The privacy page promises demo accounts go after 24 hours; without this they waited for the next demo.
    with SessionLocal() as db:
        remove_expired_demo_users(db)
        remove_idle_buckets(db)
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


def security_headers(path: str, deployed: bool) -> dict[str, str]:
    """Headers for every API response. It only returns JSON, so nothing it sends may run, be framed or be sniffed."""
    headers = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"}
    if path.startswith("/api"):
        # Responses carry personal data: no browser or proxy may keep a copy (the app caches reads itself).
        headers["Cache-Control"] = "no-store"
    if deployed:
        # Local /docs loads Swagger UI from a CDN, so the policy and HSTS apply only when deployed.
        headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return headers


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in security_headers(request.url.path, settings.is_deployed).items():
        response.headers.setdefault(name, value)
    return response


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
    # Render sets RENDER_GIT_COMMIT on every deploy, and the Lambda image is built with GIT_COMMIT; comparing
    # it with `main` shows a stale backend.
    commit = (os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or "")[:7] or "local"
    return {"status": "ok", "foods": len(get_catalog().foods), "commit": commit}


@app.get("/debug/forwarded", include_in_schema=False)
def debug_forwarded(request: Request):
    """Off unless DEBUG_FORWARDED=1: shows the caller only their own forwarding headers, to check which client IP
    source a new host can't have forged (see Settings.client_ip_source)."""
    if os.environ.get("DEBUG_FORWARDED") != "1":
        raise HTTPException(404, "Not Found")
    names = ("x-forwarded-for", "cf-connecting-ip", "x-amzn-request-context", "forwarded")
    client = request.client.host if request.client else None
    return {"headers": {n: request.headers.get(n) for n in names}, "client_host": client}


@app.get("/metrics")
def metrics():
    catalog = get_catalog()
    return {
        "foods": len(catalog.foods),
        "food_scorer": catalog.scorer,
        **telemetry.snapshot(),
    }
