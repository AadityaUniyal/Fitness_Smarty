"""Smarty: Indian-food logging and an adaptive calorie coach.

Run locally (from backend/):  uvicorn app.main:app --reload
"""

import logging
import os
import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai import meal_reader
from app.config import get_settings
from app.db import SessionLocal
from app.logs import SLOW_REQUEST_MS, request_event, request_line
from app.migrate import upgrade_database
from app.nutrition.catalog import get_catalog
from app.ratelimit import remove_idle_buckets
from app.routers import (
    activity,
    auth,
    client_errors,
    coach,
    foods,
    goal,
    her,
    jobs,
    labels,
    log,
    me,
    planner,
    push,
    training,
    weights,
)
from app.services.demo_service import remove_expired_demo_users
from app.telemetry import telemetry

logger = logging.getLogger("smarty")
if not logger.handlers:
    # One line per event on stdout, which Render keeps as the service's logs.
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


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


@app.middleware("http")
async def request_id_and_errors(request: Request, call_next):
    """Tag every response with a request id, log crashes, server errors and slow requests with it (one logfmt line
    each, app/logs.py), and turn an unhandled exception into a JSON 500 that quotes the id, so a user's report can
    be matched to the log line. Added before CORS, so the 500 still carries CORS headers and the app can show its
    message."""
    rid = uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    exc_info = None
    try:
        response = await call_next(request)
    except Exception:
        exc_info = sys.exc_info()
        response = JSONResponse({"detail": f"Something went wrong on our side. Reference: {rid}"}, status_code=500)
    ms = (time.perf_counter() - t0) * 1000.0
    event = request_event(response.status_code, ms, crashed=exc_info is not None, slow_ms=SLOW_REQUEST_MS)
    if event:
        # url.path has no query string. is_demo is set only if a dependency marked the request (None otherwise).
        demo = getattr(request.state, "is_demo", None)
        line = request_line(event, rid, request.method, request.url.path, response.status_code, ms, demo)
        # A crash is logged at ERROR with its traceback on the following lines.
        logger.log(logging.ERROR if exc_info else logging.WARNING, "%s", line, exc_info=exc_info)
    response.headers["X-Request-ID"] = rid
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Time-Zone"],
    expose_headers=["X-Request-ID"],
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


for module in (
    auth,
    me,
    foods,
    log,
    weights,
    coach,
    goal,
    labels,
    her,
    training,
    activity,
    planner,
    jobs,
    push,
    client_errors,
):
    app.include_router(module.router)


@app.get("/health")
def health():
    # Render sets RENDER_GIT_COMMIT on every deploy, and the Docker image is built with GIT_COMMIT; comparing
    # it with `main` shows a stale backend.
    commit = (os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or "")[:7] or "local"
    # Whether each AI feature has a key, as true/false only: never the keys themselves.
    ai = {"meal_text": meal_reader.is_configured(), "meal_photo": meal_reader.photo_configured()}
    return {"status": "ok", "foods": len(get_catalog().foods), "commit": commit, "ai": ai}


@app.get("/metrics")
def metrics():
    catalog = get_catalog()
    return {
        "foods": len(catalog.foods),
        "food_scorer": catalog.scorer,
        **telemetry.snapshot(),
    }
